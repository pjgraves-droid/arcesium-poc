"""Trade lifecycle (IBOR), corporate actions, cash reconciliation, settlements/SSI, OTC derivative lifecycle."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

from fastapi import HTTPException

from . import accounting as A
from .core import AS_OF, USERS, add_bdays, audit, next_id, now_iso, q, q1, require, rnd, x

TRADE_COLS = ["trade_id", "version", "status", "fund", "strategy", "counterparty_id", "sec_id", "side", "quantity", "price",
              "fx_rate", "commission", "trade_date", "settle_date", "settle_status", "trader", "source", "confirm_status",
              "created_at", "updated_at", "note"]


def locked_through(fund: str) -> date | None:
    r = q1("SELECT MAX(period_date) AS d FROM v2_close_periods WHERE fund = ? AND status = 'Locked'", [fund])
    return r["d"] if r else None


def _snapshot(trade_id: str, change: str, user: dict[str, Any]) -> None:
    t = q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])
    x("INSERT INTO v2_trade_history VALUES (?,?,?,?,?,?)",
      [trade_id, t["version"], change, json.dumps(t, default=str), user["name"], now_iso()])


def blotter(funds: list[str], status: str | None = None, sec_id: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
    where = [f"t.fund IN ({','.join('?' * len(funds))})"]
    params: list[Any] = list(funds)
    if status:
        where.append("t.settle_status = ?")
        params.append(status)
    if sec_id:
        where.append("t.sec_id = ?")
        params.append(sec_id)
    return q(f"""SELECT t.*, s.ticker, s.name AS sec_name, s.asset_class, s.currency,
        ROUND(t.quantity * t.price * t.fx_rate, 2) AS notional_usd
        FROM v2_trades t JOIN securities s USING (sec_id) WHERE {' AND '.join(where)}
        ORDER BY t.trade_date DESC, t.created_at DESC LIMIT {int(limit)}""", params)


def book_trade(req: dict[str, Any], user: dict[str, Any], pretrade) -> dict[str, Any]:
    sec = q1("SELECT * FROM securities WHERE sec_id = ?", [req["sec_id"]])
    if not sec:
        raise HTTPException(404, "Unknown security")
    if req["fund"] not in user["funds"]:
        raise HTTPException(403, f"{user['name']} is not entitled to {req['fund']}")
    px = req.get("price") or sec["market_price"]
    checks = pretrade(req["fund"], req["sec_id"], req["side"], float(req["quantity"]), px)
    hard = [c for c in checks["results"] if c["outcome"] == "Block"]
    if hard:  # hard limits are not overridable at the ticket; breaches go through the compliance waiver workflow
        audit(user["name"], "PRETRADE_BLOCKED", "trade", req["sec_id"], {"fund": req["fund"], "rules": [c["rule_id"] for c in hard]})
        raise HTTPException(422, detail={"message": "Pre-trade compliance blocked this order", "checks": checks})
    tid = next_id("v2_trades", "trade_id", "T-", 5)
    fx = A.fxr(sec["currency"], AS_OF)
    sd = add_bdays(AS_OF, 1 if sec["asset_class"] in ("Equities", "Fixed Income") and sec["currency"] == "USD" else 2)
    ts = now_iso()
    cp = req.get("counterparty_id") or "GS-PB"
    x(f"INSERT INTO v2_trades VALUES ({','.join('?' * 21)})", [
        tid, 1, "Active", req["fund"], req.get("strategy") or "Long/Short Equity", cp, req["sec_id"], req["side"],
        float(req["quantity"]), float(px), fx, rnd(float(req["quantity"]) * px * fx * 0.0004), AS_OF, sd, "Pending",
        user["name"], "Meridian OMS (manual ticket)", "Pending", ts, ts, req.get("override_reason") or ""])
    _snapshot(tid, "NEW", user)
    audit(user["name"], "TRADE_BOOKED", "trade", tid, {"side": req["side"], "qty": req["quantity"], "sec": sec["ticker"],
                                                      "price": px, "fund": req["fund"], "warnings": [c["rule_id"] for c in checks["results"] if c["outcome"] != "Pass"]})
    A.bump()
    return {"trade": q1("SELECT * FROM v2_trades WHERE trade_id = ?", [tid]), "checks": checks}


def amend_trade(trade_id: str, changes: dict[str, Any], reason: str, user: dict[str, Any]) -> dict[str, Any]:
    t = q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])
    if not t:
        raise HTTPException(404, "Trade not found")
    lk = locked_through(t["fund"])
    if lk and t["trade_date"] <= lk:
        raise HTTPException(409, f"Period locked through {lk.isoformat()} – amendments require re-opening the period")
    if t["status"] == "Cancelled":
        raise HTTPException(409, "Trade is cancelled")
    allowed = {k: v for k, v in changes.items() if k in ("quantity", "price", "counterparty_id", "strategy", "settle_date") and v not in (None, "")}
    if not allowed:
        raise HTTPException(400, "No amendable fields supplied")
    sets = ", ".join(f"{k} = ?" for k in allowed)
    x(f"UPDATE v2_trades SET {sets}, version = version + 1, updated_at = ?, note = ? WHERE trade_id = ?",
      [*allowed.values(), now_iso(), f"Amended: {reason}", trade_id])
    _snapshot(trade_id, "AMEND", user)
    audit(user["name"], "TRADE_AMENDED", "trade", trade_id, {"before": {k: t[k] for k in allowed}, "after": allowed, "reason": reason})
    A.bump()
    return q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])


def cancel_trade(trade_id: str, reason: str, user: dict[str, Any]) -> dict[str, Any]:
    t = q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])
    if not t:
        raise HTTPException(404, "Trade not found")
    lk = locked_through(t["fund"])
    if lk and t["trade_date"] <= lk:
        raise HTTPException(409, f"Period locked through {lk.isoformat()}")
    x("UPDATE v2_trades SET status = 'Cancelled', settle_status = 'Cancelled', version = version + 1, updated_at = ?, note = ? WHERE trade_id = ?",
      [now_iso(), f"Cancelled: {reason}", trade_id])
    _snapshot(trade_id, "CANCEL", user)
    audit(user["name"], "TRADE_CANCELLED", "trade", trade_id, {"reason": reason})
    A.bump()
    return q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])


def trade_history(trade_id: str) -> list[dict[str, Any]]:
    rows = q("SELECT * FROM v2_trade_history WHERE trade_id = ? ORDER BY version", [trade_id])
    for r in rows:
        r["snapshot"] = json.loads(r["snapshot"])
    return rows


def settlement_summary(funds: list[str]) -> dict[str, Any]:
    rows = blotter(funds, limit=5000)
    by = defaultdict(lambda: {"count": 0, "notional_usd": 0.0})
    for r in rows:
        b = by[r["settle_status"]]
        b["count"] += 1
        b["notional_usd"] += abs(r["notional_usd"])
    fails = []
    for r in rows:
        if r["settle_status"] != "Failed":
            continue
        days_failed = max(1, len([d for d in range(1, 30) if add_bdays(r["settle_date"], d) <= AS_OF]))
        rate = 1.0 if r["asset_class"] == "Equities" else 0.5  # CSDR bps/day: liquid shares 1.0bp, sovereign 0.5bp
        penalty = abs(r["notional_usd"]) * rate / 1e4 * days_failed
        ssi = q1("SELECT * FROM v2_ssi WHERE counterparty_id = ? AND currency = ? ORDER BY status = 'Verified' LIMIT 1",
                 [r["counterparty_id"], r["currency"]])
        fails.append({**r, "days_failed": days_failed, "csdr_penalty_usd": rnd(penalty), "penalty_rate_bps": rate,
                      "ssi_status": ssi["status"] if ssi else "Missing", "ssi_id": ssi["ssi_id"] if ssi else None})
    confirms = defaultdict(int)
    for r in rows:
        confirms[r["confirm_status"]] += 1
    return {"by_status": {k: {"count": v["count"], "notional_usd": rnd(v["notional_usd"])} for k, v in by.items()},
            "fails": fails, "confirms": dict(confirms), "ssi": q("SELECT * FROM v2_ssi ORDER BY counterparty_id, currency"),
            "unmatched_confirms": [r for r in rows if r["confirm_status"] in ("Unmatched", "Alleged")]}


def resolve_fail(trade_id: str, action: str, user: dict[str, Any]) -> dict[str, Any]:
    t = q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])
    if not t or t["settle_status"] != "Failed":
        raise HTTPException(409, "Trade is not in a failed state")
    if action == "Resettle":
        x("UPDATE v2_trades SET settle_status = 'Pending', settle_date = ?, updated_at = ?, note = ? WHERE trade_id = ?",
          [add_bdays(AS_OF, 1), now_iso(), "Re-instructed for T+1 settlement after SSI correction", trade_id])
        if "SSI" in (t["note"] or ""):
            x("UPDATE v2_ssi SET status = 'Verified', last_verified = ? WHERE counterparty_id = ? AND status = 'Mismatch'",
              [AS_OF, t["counterparty_id"]])
    elif action == "Buy-in":
        x("UPDATE v2_trades SET note = ?, updated_at = ? WHERE trade_id = ?", ["CSDR mandatory buy-in initiated", now_iso(), trade_id])
    _snapshot(trade_id, f"FAIL_{action.upper()}", user)
    audit(user["name"], "SETTLEMENT_FAIL_ACTION", "trade", trade_id, {"action": action})
    return q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])


def affirm(trade_id: str, user: dict[str, Any]) -> dict[str, Any]:
    x("UPDATE v2_trades SET confirm_status = 'Matched', updated_at = ? WHERE trade_id = ?", [now_iso(), trade_id])
    _snapshot(trade_id, "AFFIRM", user)
    audit(user["name"], "CONFIRM_AFFIRMED", "trade", trade_id, {"via": "CTM (simulated)"})
    return q1("SELECT * FROM v2_trades WHERE trade_id = ?", [trade_id])


# ---------------------------------------------------------------- corporate actions

def _record_qty(fund: str, sec_id: str, d: date) -> float:
    return sum(A.signed_qty(t) for t in A.trades() if t["fund"] == fund and t["sec_id"] == sec_id and t["trade_date"] < d)


def entitlements(ca_id: str) -> list[dict[str, Any]]:
    ev = q1("SELECT * FROM v2_ca_events WHERE ca_id = ?", [ca_id])
    if not ev:
        raise HTTPException(404, "Corporate action not found")
    booked = {(e["fund"]): e for e in q("SELECT * FROM v2_ca_entitlements WHERE ca_id = ?", [ca_id])}
    funds = sorted({t["fund"] for t in A.trades() if t["sec_id"] == ev["sec_id"]})
    out = []
    for f in funds:
        qty = _record_qty(f, ev["sec_id"], ev["ex_date"])
        if not qty:
            continue
        fx = A.fxr(ev["currency"], ev["pay_date"] if ev["pay_date"] <= AS_OF else AS_OF)
        if ev["event_type"] == "Stock Split":
            out.append({"fund": f, "sec_id": ev["sec_id"], "qty": qty, "new_qty": qty * ev["ratio"], "gross_amount": 0.0,
                        "withholding": 0.0, "net_amount": 0.0, "currency": ev["currency"], "net_usd": 0.0,
                        "status": booked[f]["status"] if f in booked else "Projected",
                        "note": f"Position {qty:,.0f} → {qty * ev['ratio']:,.0f}; lot cost basis ÷ {ev['ratio']:g}"})
            continue
        rate = ev["rate"] or 0.0
        if ev["event_type"] in ("Coupon",):
            gross = qty * rate
        elif ev["event_type"] == "Tender Offer":
            gross = qty * rate if ev["election_choice"] == "Tender" else 0.0
        elif ev["event_type"] == "PIK Interest":
            gross = qty * 100 * rate / 100 / 4
        else:
            gross = qty * rate
        wht = gross * (ev["withholding_pct"] or 0) / 100 if qty > 0 else 0.0
        net = gross - wht
        out.append({"fund": f, "sec_id": ev["sec_id"], "qty": qty, "gross_amount": rnd(gross), "withholding": rnd(wht),
                    "net_amount": rnd(net), "currency": ev["currency"], "net_usd": rnd(net * fx),
                    "status": booked[f]["status"] if f in booked else "Projected",
                    "note": "Manufactured dividend payable (short)" if qty < 0 else ""})
    return out


def ca_list() -> list[dict[str, Any]]:
    rows = q("SELECT c.*, s.ticker, s.name AS sec_name FROM v2_ca_events c JOIN securities s USING (sec_id) ORDER BY ex_date DESC")
    for r in rows:
        r["sources"] = json.loads(r["sources"])
        ents = entitlements(r["ca_id"])
        r["impacted_funds"] = len(ents)
        r["net_usd"] = rnd(sum(e["net_usd"] for e in ents))
    return rows


def process_ca(ca_id: str, user: dict[str, Any]) -> dict[str, Any]:
    ev = q1("SELECT * FROM v2_ca_events WHERE ca_id = ?", [ca_id])
    if not ev:
        raise HTTPException(404, "Not found")
    if ev["status"] in ("Processed", "Processing"):
        raise HTTPException(409, f"Already {ev['status'].lower()}")
    if ev["election_required"] and not ev["election_choice"]:
        raise HTTPException(409, "Election required before processing")
    if ev["event_type"] == "Stock Split" and ev["ex_date"] > AS_OF:
        raise HTTPException(409, f"Split effective {ev['ex_date'].isoformat()} – cannot process before ex-date")
    holders = {e["fund"] for e in entitlements(ca_id)}
    if ev["election_required"]:  # holdings may have changed since the election: the elector must still cover every holder
        last = q1("SELECT actor FROM v2_audit_chain WHERE action = 'CA_ELECTION' AND entity_id = ? ORDER BY seq DESC LIMIT 1", [ca_id])
        elector = next((u for u in USERS if last and u["name"] == last["actor"]), None)
        uncovered = holders - set(elector["funds"] if elector else [])
        if uncovered:
            raise HTTPException(409, f"Election must be re-confirmed by a PM covering {', '.join(sorted(uncovered))}")
    lk = max((d for d in (locked_through(f) for f in holders) if d), default=None)
    if lk and ev["ex_date"] <= lk:
        raise HTTPException(409, f"Ex-date {ev['ex_date'].isoformat()} falls in a locked period (locked through {lk.isoformat()}) – reopen the period or book as a prior-period adjustment")
    if not q("UPDATE v2_ca_events SET status = 'Processing' WHERE ca_id = ? AND status = ? "
             "AND election_choice IS NOT DISTINCT FROM ? RETURNING ca_id", [ca_id, ev["status"], ev["election_choice"]]):
        raise HTTPException(409, "Event changed or is already being processed – refresh and retry")  # claim first so concurrent requests cannot book twice
    try:
        ents = entitlements(ca_id)
        rows = []
        for e in ents:
            eid = next_id("v2_ca_entitlements", "ent_id", "ENT-", 5)
            x("INSERT INTO v2_ca_entitlements VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
              [eid, ca_id, e["fund"], e["sec_id"], e["qty"], e["gross_amount"], e["withholding"], e["net_amount"], e["currency"],
               e["net_usd"], "Booked", now_iso()])
            rows.append(eid)
        if ev["event_type"] == "Tender Offer" and ev["election_choice"] == "Tender":
            _book_tender_disposals(ev, ents, user)
        x("UPDATE v2_ca_events SET status = 'Processed' WHERE ca_id = ?", [ca_id])
    except Exception:
        x("UPDATE v2_ca_events SET status = ? WHERE ca_id = ?", [ev["status"], ca_id])
        raise
    # book receivable to the cash ledger so cash recs can match the custodian payment
    if ev["event_type"] in ("Cash Dividend", "Coupon"):
        for e in ents:
            acct = q1("SELECT account_id FROM v2_accounts WHERE fund = ? AND currency = ? LIMIT 1", [e["fund"], e["currency"]]) or \
                q1("SELECT account_id FROM v2_accounts WHERE fund = ? LIMIT 1", [e["fund"]])
            cid = next_id("v2_cash_ledger", "entry_id", "CL-", 5)
            x("INSERT INTO v2_cash_ledger VALUES (?,?,?,?,?,?,?,?,?,?)",
              [cid, e["fund"], acct["account_id"], ev["pay_date"], e["net_amount"], e["currency"], "Corporate Action", ca_id,
               f"{ev['description']} – entitlement on {e['qty']:,.0f}", "Expected"])
    resolved = _resolve_linked_breaks(ev, user)
    audit(user["name"], "CA_PROCESSED", "corporate_action", ca_id, {"entitlements": rows, "resolved_breaks": resolved,
                                                                  "net_usd": rnd(sum(e["net_usd"] for e in ents))})
    A.bump()
    return {"ca": q1("SELECT * FROM v2_ca_events WHERE ca_id = ?", [ca_id]), "entitlements": entitlements(ca_id), "resolved_breaks": resolved}


def _book_tender_disposals(ev: dict[str, Any], ents: list[dict[str, Any]], user: dict[str, Any]) -> None:
    """Tendered holdings leave the book at the tender price; proceeds settle on the pay date via the trade."""
    ts = now_iso()
    for e in ents:
        if e["qty"] <= 0:
            continue
        orig = q1("SELECT strategy, counterparty_id FROM v2_trades WHERE fund = ? AND sec_id = ? AND status = 'Active' ORDER BY trade_date DESC LIMIT 1",
                  [e["fund"], e["sec_id"]]) or {}
        tid = next_id("v2_trades", "trade_id", "T-", 5)
        x(f"INSERT INTO v2_trades VALUES ({','.join('?' * 21)})", [
            tid, 1, "Active", e["fund"], orig.get("strategy") or "Credit", orig.get("counterparty_id") or "GS-PB", e["sec_id"], "SELL",
            float(e["qty"]), float(ev["rate"]), A.fxr(ev["currency"], AS_OF), 0.0, max(AS_OF, ev["ex_date"]), ev["pay_date"], "Pending",
            user["name"], f"Corporate action {ev['ca_id']} (tender)", "Matched", ts, ts, ""])
        _snapshot(tid, "NEW", user)


def _resolve_linked_breaks(ev: dict[str, Any], user: dict[str, Any]) -> list[str]:
    brks = q("SELECT break_id FROM recon_breaks WHERE sec_id = ? AND break_type LIKE '%Cash%' AND status IN ('Open', 'Escalated')",
             [ev["sec_id"]])
    ids = [b["break_id"] for b in brks]
    for bid in ids:
        x("UPDATE recon_breaks SET status = 'Resolved', resolution_note = ?, updated_at = ? WHERE break_id = ?",
          [f"Auto-resolved: {ev['ca_id']} entitlement booked ({ev['description']})", now_iso(), bid])
        x("UPDATE v2_exceptions SET status = 'Resolved', resolution = ?, auto_rule = 'CA entitlement match', updated_at = ? WHERE entity_ref = ?",
          [f"Resolved by {ev['ca_id']}", now_iso(), bid])
    return ids


def elect_ca(ca_id: str, choice: str, user: dict[str, Any]) -> dict[str, Any]:
    ev = q1("SELECT * FROM v2_ca_events WHERE ca_id = ?", [ca_id])
    if not ev or not ev["election_required"]:
        raise HTTPException(409, "No election on this event")
    if ev["status"] in ("Processed", "Processing"):
        raise HTTPException(409, "Event already processed – elections are closed")
    require(user, "trade.book")
    outside = {e["fund"] for e in entitlements(ca_id)} - set(user["funds"])  # only funds holding on the ex-date
    if outside:
        raise HTTPException(403, f"{user['name']} cannot change the tender election for {', '.join(sorted(outside))}")
    if not q("UPDATE v2_ca_events SET election_choice = ?, status = 'Election Submitted' "
             "WHERE ca_id = ? AND status NOT IN ('Processed', 'Processing') AND election_choice IS NOT DISTINCT FROM ? RETURNING ca_id",
             [choice, ca_id, ev["election_choice"]]):
        raise HTTPException(409, "Election changed or event processed meanwhile – refresh and retry")
    audit(user["name"], "CA_ELECTION", "corporate_action", ca_id, {"choice": choice, "deadline": str(ev["election_deadline"])})
    return q1("SELECT * FROM v2_ca_events WHERE ca_id = ?", [ca_id])


# ---------------------------------------------------------------- cash reconciliation

def cash_recon_view() -> dict[str, Any]:
    stm = q("SELECT b.*, a.fund FROM v2_bank_statement b JOIN v2_accounts a USING (account_id) ORDER BY value_date DESC, stmt_id")
    led = q("SELECT * FROM v2_cash_ledger ORDER BY value_date DESC, entry_id")
    matched = sum(1 for s in stm if s["match_status"] not in ("Unmatched", "Exception"))
    return {"statement": stm, "ledger": led, "matched": matched, "total": len(stm),
            "unmatched_value_usd": rnd(sum(abs(s["amount"]) * A.fxr(s["currency"], AS_OF) for s in stm if s["match_status"] in ("Unmatched", "Exception")))}


def run_cash_match(user: dict[str, Any], tolerance: float = 1.0) -> dict[str, Any]:
    stm = q("SELECT * FROM v2_bank_statement WHERE match_status IN ('Unmatched', 'Exception') ORDER BY value_date")
    led = q("SELECT * FROM v2_cash_ledger WHERE status = 'Expected' ORDER BY value_date")
    used: set[str] = set()
    results = {"exact": 0, "tolerance": 0, "many_to_one": 0, "unmatched": 0}

    def mark(s, entries, rule, conf, status="Matched"):
        x("UPDATE v2_bank_statement SET match_status = ?, matched_entry_ids = ?, match_rule = ?, confidence = ? WHERE stmt_id = ?",
          [status, ",".join(e["entry_id"] for e in entries), rule, conf, s["stmt_id"]])
        for e in entries:
            used.add(e["entry_id"])
            x("UPDATE v2_cash_ledger SET status = 'Matched' WHERE entry_id = ?", [e["entry_id"]])
        if s["match_status"] == "Exception":
            x("UPDATE v2_exceptions SET status = 'Resolved', resolution = ?, updated_at = ? WHERE entity_ref = ? AND status <> 'Resolved'",
              [f"Matched by {rule}", now_iso(), s["stmt_id"]])

    for s in stm:
        cands = [e for e in led if e["entry_id"] not in used and e["account_id"] == s["account_id"] and e["currency"] == s["currency"]]
        exact = [e for e in cands if abs(e["amount"] - s["amount"]) < 0.005 and abs((e["value_date"] - s["value_date"]).days) <= 3]
        if exact:
            e = min(exact, key=lambda e: abs((e["value_date"] - s["value_date"]).days))
            mark(s, [e], "R1 Exact amount + account (±3d)", 99.0 if e["value_date"] == s["value_date"] else 93.0)
            results["exact"] += 1
            continue
        tol = [] if s["match_status"] == "Exception" else [  # flagged lines need an exact or netting match
            e for e in cands if abs(e["amount"] - s["amount"]) <= min(max(tolerance, abs(s["amount"]) * 0.0001), 100.0) and e["value_date"] == s["value_date"]]
        if tol:
            mark(s, [tol[0]], f"R2 Amount within tolerance (Δ {s['amount'] - tol[0]['amount']:+,.2f})", 88.0)
            results["tolerance"] += 1
            continue
        same_day = [e for e in cands if e["value_date"] == s["value_date"] and (e["amount"] > 0) == (s["amount"] > 0)]
        found = None
        for size in (2, 3, 4):
            from itertools import combinations
            for combo in combinations(same_day, size):
                if abs(sum(c["amount"] for c in combo) - s["amount"]) < 0.01:
                    found = combo
                    break
            if found:
                break
        if found:
            mark(s, list(found), f"R3 Many-to-one netting ({len(found)} ledger → 1 statement)", 91.0)
            results["many_to_one"] += 1
            continue
        results["unmatched"] += 1
    audit(user["name"], "CASH_RECON_RUN", "cash_recon", "camt.053", results)
    return {"results": results, **cash_recon_view()}


def create_cash_exception(stmt_id: str, user: dict[str, Any]) -> dict[str, Any]:
    from . import workflow
    s = q1("SELECT b.*, a.fund FROM v2_bank_statement b JOIN v2_accounts a USING (account_id) WHERE stmt_id = ?", [stmt_id])
    if not s:
        raise HTTPException(404, "Statement line not found")
    exc = workflow.open_exception("Cash Break", "Cash Recon", f"Unmatched {s['currency']} {s['amount']:,.2f} – {s['narrative']}",
                                  s["fund"], stmt_id, abs(s["amount"]) * A.fxr(s["currency"], AS_OF), user)
    x("UPDATE v2_bank_statement SET match_status = 'Exception' WHERE stmt_id = ?", [stmt_id])
    return exc


# ---------------------------------------------------------------- OTC derivatives lifecycle

def deriv_calendar() -> list[dict[str, Any]]:
    rows = q("""SELECT d.*, s.ticker, s.name AS sec_name, p.fund, p.quantity, p.counterparty_id FROM v2_deriv_events d
        JOIN securities s USING (sec_id) LEFT JOIN positions p USING (sec_id) ORDER BY event_date""")
    for r in rows:
        r["days_to_event"] = (r["event_date"] - AS_OF).days
        if r["event_type"].startswith("Expiry") and r["sec_id"] == "SEC-013":
            spx = 6200 * A.price("SEC-013", AS_OF) / 71.0
            r["moneyness"] = "ITM" if A.price("SEC-013", AS_OF) > 50 else "OTM"
            r["est_cashflow_usd"] = rnd((r["quantity"] or 0) * A.price("SEC-013", AS_OF))
            r["detail"] = f"Intrinsic est. {r['est_cashflow_usd']:,.0f} at current mark; SPX ref ≈ {spx:,.0f}"
    return rows


def process_deriv_event(event_id: str, user: dict[str, Any]) -> dict[str, Any]:
    ev = q1("SELECT * FROM v2_deriv_events WHERE event_id = ?", [event_id])
    if not ev:
        raise HTTPException(404, "Not found")
    if ev["status"] != "Upcoming" or not q(
            "UPDATE v2_deriv_events SET status = 'Processing' WHERE event_id = ? AND status = 'Upcoming' RETURNING event_id", [event_id]):
        raise HTTPException(409, f"Event already {ev['status']}")
    try:
        pos = q1("SELECT fund FROM positions WHERE sec_id = ? LIMIT 1", [ev["sec_id"]])
        ev["est_cashflow_usd"] = next((r["est_cashflow_usd"] for r in deriv_calendar() if r["event_id"] == event_id), None) or ev["est_cashflow_usd"]
        if ev["est_cashflow_usd"] and pos:
            acct = q1("SELECT account_id FROM v2_accounts WHERE fund = ? AND currency = 'USD' LIMIT 1", [pos["fund"]]) or \
                q1("SELECT account_id FROM v2_accounts WHERE fund = ? LIMIT 1", [pos["fund"]])
            cid = next_id("v2_cash_ledger", "entry_id", "CL-", 5)
            x("INSERT INTO v2_cash_ledger VALUES (?,?,?,?,?,?,?,?,?,?)",
              [cid, pos["fund"], acct["account_id"], ev["event_date"], ev["est_cashflow_usd"], "USD", "OTC Lifecycle", event_id,
               f"{ev['event_type']} – {ev['description']}", "Expected"])
        x("UPDATE v2_deriv_events SET status = 'Processed', est_cashflow_usd = ? WHERE event_id = ?", [ev["est_cashflow_usd"], event_id])
    except Exception:
        x("UPDATE v2_deriv_events SET status = 'Upcoming' WHERE event_id = ?", [event_id])
        raise
    audit(user["name"], "DERIV_EVENT_PROCESSED", "derivative_event", event_id, {"type": ev["event_type"], "cashflow": ev["est_cashflow_usd"]})
    return q1("SELECT * FROM v2_deriv_events WHERE event_id = ?", [event_id])


def utc_now() -> datetime:
    return datetime.now(timezone.utc)



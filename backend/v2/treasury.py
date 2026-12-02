"""Treasury: cash ladder & sweeps, margin replication & calls, collateral optimisation, securities finance, payments, FX hedging."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from xml.sax.saxutils import escape, quoteattr
from typing import Any

from fastapi import HTTPException

from . import accounting as A
from .core import AS_OF, FUNDS, add_bdays, audit, next_id, now_iso, q, q1, request_approval, rnd, x

MMF_YIELD = 4.32
PB_CREDIT = 4.05
BUFFER_PCT = 2.0
ASSET_TYPE = {"US Treasuries": "SEC-009", "G10 Sovereign (non-USD)": "SEC-012", "IG Corporate": "SEC-010"}
CARRY_COST_BPS = {"Cash (USD)": 432, "US Treasuries": 18, "G10 Sovereign (non-USD)": 25, "IG Corporate": 40, "Equities (Large Cap)": 60}


def cash_ladder(funds: list[str], horizon: int = 10) -> dict[str, Any]:
    days = [add_bdays(AS_OF, i) for i in range(horizon + 1)]
    flows: list[dict[str, Any]] = []
    # NAV cash is trade-date; the ladder runs on a settlement basis, so unsettled trade cash is added back to opening
    unsettled: dict[str, float] = defaultdict(float)
    for t in A.trades():
        if t["fund"] in funds and t["trade_date"] <= AS_OF and t["settle_status"] in ("Pending", "Failed"):
            amt = -A.signed_qty(t) * t["price"] * t["fx_rate"] - t["commission"]
            unsettled[t["fund"]] += amt
            d = max(t["settle_date"], AS_OF) if t["settle_status"] != "Failed" else add_bdays(AS_OF, 1)
            flows.append({"date": d, "fund": t["fund"], "type": "Trade settlement", "ref": t["trade_id"], "amount_usd": amt})
    for c in q("SELECT * FROM v2_capital_activity WHERE effective_date > ?", [AS_OF]):
        if c["fund"] in funds:
            flows.append({"date": c["effective_date"], "fund": c["fund"], "type": c["activity_type"], "ref": c["activity_id"], "amount_usd": c["amount_usd"]})
    for ev in q("SELECT * FROM v2_ca_events WHERE pay_date >= ? AND event_type IN ('Cash Dividend','Coupon') "
                "OR (pay_date >= ? AND event_type = 'Tender Offer' AND status <> 'Processed')", [AS_OF, AS_OF]):
        from .posttrade import entitlements
        for e in entitlements(ev["ca_id"]):
            if e["fund"] in funds and e["net_usd"]:
                flows.append({"date": ev["pay_date"], "fund": e["fund"], "type": f"CA: {ev['event_type']}", "ref": ev["ca_id"], "amount_usd": e["net_usd"]})
    for d in q("SELECT d.*, p.fund FROM v2_deriv_events d JOIN positions p USING (sec_id) WHERE event_date >= ? AND d.status IN ('Upcoming', 'Processed')", [AS_OF]):
        if d["fund"] in funds and d["est_cashflow_usd"]:
            flows.append({"date": d["event_date"], "fund": d["fund"], "type": f"OTC: {d['event_type']}", "ref": d["event_id"], "amount_usd": d["est_cashflow_usd"]})
    for m in q("SELECT * FROM v2_margin_calls WHERE status IN ('Agreed', 'Open')"):
        flows.append({"date": add_bdays(AS_OF, 1), "fund": "Meridian Multi-Strat LP", "type": "Margin call", "ref": m["call_id"],
                      "amount_usd": -m["amount_usd"] if m["direction"] == "Pay" else m["amount_usd"]})
    # released payments stay projected until their value date; rejected ones drop out
    for p in q("SELECT * FROM v2_payments WHERE status IN ('Draft','Pending Approval','Approved','Released') AND value_date >= ?", [AS_OF]):
        if p["fund"] in funds:
            flows.append({"date": p["value_date"], "fund": p["fund"], "type": "Payment", "ref": p["payment_id"], "amount_usd": -p["amount"]})
    opening = {f: (A.nav_on(f, AS_OF) or {}).get("cash", 0.0) - unsettled[f] for f in funds}
    ladder, bal = [], sum(opening.values())
    for i, d in enumerate(days):
        lo = days[i - 1] if i else date(1900, 1, 1)
        day_flows = [fl for fl in flows if (lo < fl["date"] <= d) or (i == 0 and fl["date"] <= d)]
        inflow = sum(fl["amount_usd"] for fl in day_flows if fl["amount_usd"] > 0)
        outflow = sum(fl["amount_usd"] for fl in day_flows if fl["amount_usd"] < 0)
        bal += inflow + outflow
        ladder.append({"date": d.isoformat(), "label": "T+0" if i == 0 else f"T+{i}", "inflow_usd": rnd(inflow), "outflow_usd": rnd(outflow),
                       "closing_usd": rnd(bal)})
    navs = sum((A.nav_on(f, AS_OF) or {}).get("nav", 0.0) for f in funds)
    min_bal = min(l_["closing_usd"] for l_ in ladder)
    buffer = navs * BUFFER_PCT / 100
    sweepable = max(0.0, min_bal - buffer)
    return {"opening_usd": rnd(sum(opening.values())), "by_fund_opening": {k: rnd(v) for k, v in opening.items()}, "ladder": ladder,
            "flows": sorted([{**fl, "date": fl["date"].isoformat(), "amount_usd": rnd(fl["amount_usd"])} for fl in flows], key=lambda f_: f_["date"]),
            "min_projected_usd": rnd(min_bal), "buffer_usd": rnd(buffer), "sweepable_usd": rnd(sweepable),
            "sweep_pickup_usd_pa": rnd(sweepable * (MMF_YIELD - PB_CREDIT) / 100), "mmf_yield_pct": MMF_YIELD, "pb_credit_pct": PB_CREDIT}


def request_sweep(amount: float, fund: str, user: dict[str, Any]) -> dict[str, Any]:
    from .core import require
    require(user, "sweep.request")
    pid = next_id("v2_payments", "payment_id", "PAY-", 4)
    x("INSERT INTO v2_payments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
      [pid, fund, "BlackRock Liquidity FedFund (Inst)", "BLKRUS33XXX", "TFIXX-88120", amount, "USD", "MMF sweep – idle cash",
       AS_OF, "Pending Approval", user["user_id"], None, now_iso(), None])
    appr = request_approval("SWEEP", pid, f"Sweep ${amount:,.0f} {fund} → MMF (yield {MMF_YIELD}%)", {"payment_id": pid}, user, amount)
    x("UPDATE v2_payments SET approval_id = ? WHERE payment_id = ?", [appr["approval_id"], pid])
    return {"payment": q1("SELECT * FROM v2_payments WHERE payment_id = ?", [pid]), "approval": appr}


# ---------------------------------------------------------------- margin replication

def margin_replication() -> list[dict[str, Any]]:
    ag = {a["counterparty_id"]: a for a in q("SELECT * FROM treasury_agreements")}
    stm = {s["counterparty_id"]: s for s in q("SELECT * FROM v2_margin_statements ORDER BY stmt_date")}
    pos = A.positions(AS_OF)
    out = []
    for cp, a in ag.items():
        cps = [p for p in pos if p["counterparty_id"] == cp and p["trade_count"]]
        lines, req = [], 0.0
        for p in cps:
            pct = a["equity_margin_pct"] if p["asset_class"] == "Equities" else a["credit_margin_pct"] if p["asset_class"] in ("Fixed Income", "Private Markets") else a["deriv_margin_pct"]
            if cp == "STT-CUST":
                pct = 0.0
            m = abs(p["market_value_usd"]) * pct / 100
            req += m
            lines.append({"ticker": p["ticker"], "market_value_usd": p["market_value_usd"], "rate_pct": pct, "requirement_usd": rnd(m)})
        s = stm.get(cp, {"house_add_on": 0.0, "note": ""})
        reported = s.get("reported_requirement") or (req + s["house_add_on"])
        posted = a["collateral_posted_usd"]
        excess = posted - reported
        call = q1("SELECT * FROM v2_margin_calls WHERE counterparty_id = ? AND call_date = ? ORDER BY call_id DESC LIMIT 1", [cp, AS_OF])
        out.append({"counterparty_id": cp, "name": a["counterparty_name"], "replicated_usd": rnd(req), "reported_usd": rnd(reported),
                    "difference_usd": rnd(reported - req), "difference_pct": rnd((reported - req) / req * 100, 2) if req else 0.0,
                    "statement_note": s["note"], "collateral_posted_usd": posted, "excess_deficit_usd": rnd(excess),
                    "tolerance_breached": abs(reported - req) > max(250_000, req * 0.01),
                    "lines": sorted(lines, key=lambda l_: -l_["requirement_usd"]), "call": call})
    return out


def generate_calls(user: dict[str, Any]) -> list[dict[str, Any]]:
    csa = {c["counterparty_id"]: c for c in q("SELECT * FROM v2_csa_terms")}
    created = []
    for r in margin_replication():
        if r["call"] or r["counterparty_id"] == "STT-CUST":
            continue
        mta = csa.get(r["counterparty_id"], {}).get("mta_usd", 0)
        need = r["reported_usd"] - r["collateral_posted_usd"]
        if abs(need) < mta:
            continue
        cid = next_id("v2_margin_calls", "call_id", "MC-", 4)
        direction = "Pay" if need > 0 else "Receive"
        x("INSERT INTO v2_margin_calls VALUES (?,?,?,?,?,?,?,?,?,?,?)",
          [cid, r["counterparty_id"], AS_OF, direction, rnd(abs(need)), r["replicated_usd"], r["reported_usd"], "Open",
           "Replication difference within tolerance" if not r["tolerance_breached"] else f"Replication gap {r['difference_usd']:,.0f} – review add-on",
           "Margin Engine", now_iso()])
        audit(user["name"], "MARGIN_CALL_CREATED", "margin_call", cid, {"cp": r["counterparty_id"], "direction": direction, "amount": rnd(abs(need))})
        created.append(cid)
    return q("SELECT * FROM v2_margin_calls ORDER BY call_id DESC")


def margin_action(call_id: str, action: str, note: str, user: dict[str, Any]) -> dict[str, Any]:
    c = q1("SELECT * FROM v2_margin_calls WHERE call_id = ?", [call_id])
    if not c:
        raise HTTPException(404, "Call not found")
    status = {"Agree": "Agreed", "Dispute": "Disputed", "Settle": "Settled", "Partial Agree": "Partially Agreed"}[action]
    amt = c["amount_usd"]
    if action == "Partial Agree":
        amt = rnd(c["amount_usd"] - abs(c["reported_usd"] - c["replicated_usd"]))
    x("UPDATE v2_margin_calls SET status = ?, note = ?, amount_usd = ?, updated_by = ?, updated_at = ? WHERE call_id = ?",
      [status, note or c["note"], amt, user["name"], now_iso(), call_id])
    if action == "Settle":
        x("UPDATE treasury_agreements SET collateral_posted_usd = collateral_posted_usd + ? WHERE counterparty_id = ?",
          [amt if c["direction"] == "Pay" else -amt, c["counterparty_id"]])
    audit(user["name"], "MARGIN_CALL_DISPUTED" if action == "Dispute" else f"MARGIN_CALL_{status.upper().replace(' ', '_')}", "margin_call", call_id,
          {"cp": c["counterparty_id"], "amount": amt, "note": note})
    return q1("SELECT * FROM v2_margin_calls WHERE call_id = ?", [call_id])


# ---------------------------------------------------------------- collateral optimisation

def collateral_optimise() -> dict[str, Any]:
    sched = defaultdict(dict)
    for s in q("SELECT * FROM v2_collateral_schedule WHERE eligible"):
        sched[s["counterparty_id"]][s["asset_type"]] = s["haircut_pct"]
    pos = A.positions(AS_OF)
    inventory = {"Cash (USD)": sum(max((A.nav_on(f, AS_OF) or {}).get("cash", 0), 0) for f in FUNDS)}
    for at, sid in ASSET_TYPE.items():
        inventory[at] = sum(p["market_value_usd"] for p in pos if p["sec_id"] == sid and p["quantity"] > 0) * 0.6
    inventory["Equities (Large Cap)"] = sum(p["market_value_usd"] for p in pos if p["asset_class"] == "Equities" and p["quantity"] > 0) * 0.3
    remaining = dict(inventory)
    reqs = [r for r in margin_replication() if r["counterparty_id"] != "STT-CUST"]
    allocs, cur_cost, opt_cost = [], 0.0, 0.0
    for r in sorted(reqs, key=lambda r_: -r_["reported_usd"]):
        need = r["reported_usd"]
        cur_cost += need * CARRY_COST_BPS["Cash (USD)"] / 1e4
        elig = sched.get(r["counterparty_id"], {})
        options = sorted(elig.items(), key=lambda kv: CARRY_COST_BPS.get(kv[0], 500) / (1 - kv[1] / 100))
        lines = []
        for at, hc in options:
            if need <= 0:
                break
            cap = remaining.get(at, 0.0) * (1 - hc / 100)
            use = min(cap, need)
            if use <= 0:
                continue
            mv = use / (1 - hc / 100)
            remaining[at] -= mv
            need -= use
            cost = mv * CARRY_COST_BPS[at] / 1e4
            opt_cost += cost
            lines.append({"asset_type": at, "haircut_pct": hc, "market_value_usd": rnd(mv), "collateral_value_usd": rnd(use), "annual_cost_usd": rnd(cost)})
        allocs.append({"counterparty_id": r["counterparty_id"], "requirement_usd": r["reported_usd"], "allocation": lines, "shortfall_usd": rnd(max(need, 0))})
    return {"inventory": {k: rnd(v) for k, v in inventory.items()}, "allocations": allocs, "current_annual_cost_usd": rnd(cur_cost),
            "optimised_annual_cost_usd": rnd(opt_cost), "annual_savings_usd": rnd(cur_cost - opt_cost),
            "carry_cost_bps": CARRY_COST_BPS, "schedule": {k: v for k, v in sched.items()}}


# ---------------------------------------------------------------- securities finance

def sec_finance() -> dict[str, Any]:
    bor = {b["sec_id"]: b for b in q("SELECT * FROM v2_borrow")}
    shorts = []
    for p in A.positions(AS_OF):
        if p["quantity"] >= 0:
            continue
        b = bor.get(p["sec_id"], {})
        fee = b.get("fee_bps", 30)
        shorts.append({"fund": p["fund"], "ticker": p["ticker"], "sec_id": p["sec_id"], "short_qty": -p["quantity"], "short_mv_usd": rnd(-p["market_value_usd"]),
                       "fee_bps": fee, "annual_cost_usd": rnd(-p["market_value_usd"] * fee / 1e4), "htb": b.get("htb", False),
                       "utilization_pct": b.get("utilization_pct"), "recall_risk": b.get("recall_risk"), "lender": p["counterparty_id"]})
    avail = q("SELECT b.*, s.ticker, s.name FROM v2_borrow b JOIN securities s USING (sec_id) ORDER BY fee_bps DESC")
    return {"shorts": shorts, "availability": avail, "locates": q("SELECT l.*, s.ticker FROM v2_locates l JOIN securities s USING (sec_id) ORDER BY requested_at DESC"),
            "total_borrow_cost_usd_pa": rnd(sum(s["annual_cost_usd"] for s in shorts))}


def request_locate(sec_id: str, fund: str, qty: float, user: dict[str, Any]) -> dict[str, Any]:
    b = q1("SELECT * FROM v2_borrow WHERE sec_id = ?", [sec_id])
    if not b:
        raise HTTPException(404, "No borrow availability for security")
    approved = min(qty, b["available_qty"])
    status = "Approved" if approved == qty else ("Partial" if approved > 0 else "Rejected")
    lid = next_id("v2_locates", "locate_id", "LOC-", 4)
    lender = "GS-PB" if fund == "Meridian Multi-Strat LP" else "MS-PB"
    x("INSERT INTO v2_locates VALUES (?,?,?,?,?,?,?,?,?,?)", [lid, sec_id, fund, qty, user["user_id"], status, approved, b["fee_bps"], now_iso(), lender])
    x("UPDATE v2_borrow SET available_qty = available_qty - ?, utilization_pct = LEAST(99, utilization_pct + ?) WHERE sec_id = ?",
      [approved, approved / max(b["available_qty"], 1) * 10, sec_id])
    audit(user["name"], "LOCATE_REQUESTED", "locate", lid, {"sec_id": sec_id, "qty": qty, "approved": approved, "status": status})
    return q1("SELECT * FROM v2_locates WHERE locate_id = ?", [lid])


# ---------------------------------------------------------------- payments

def payments() -> list[dict[str, Any]]:
    return q("SELECT * FROM v2_payments ORDER BY created_at DESC")


def _validate_payment(body: dict[str, Any]) -> None:
    if not re.fullmatch(r"[A-Z]{3}", str(body.get("currency", "USD"))):
        raise HTTPException(400, "Currency must be an ISO 4217 code")
    if body.get("beneficiary_bic") and not re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", str(body["beneficiary_bic"])):
        raise HTTPException(400, "Invalid BIC")
    if body.get("account") and not re.fullmatch(r"[A-Za-z0-9 \-]{1,34}", str(body["account"])):
        raise HTTPException(400, "Account must be alphanumeric (max 34)")
    if float(body.get("amount") or 0) <= 0:
        raise HTTPException(400, "Amount must be positive")


def create_payment(body: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
    from .core import require
    require(user, "payment.request")
    _validate_payment(body)
    pid = next_id("v2_payments", "payment_id", "PAY-", 4)
    x("INSERT INTO v2_payments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
      [pid, body["fund"], body["beneficiary"], body.get("beneficiary_bic", ""), body.get("account", ""), float(body["amount"]),
       body.get("currency", "USD"), body.get("purpose", ""), body.get("value_date") or add_bdays(AS_OF, 1), "Pending Approval",
       user["user_id"], None, now_iso(), None])
    appr = request_approval("PAYMENT", pid, f"{body.get('currency', 'USD')} {float(body['amount']):,.2f} to {body['beneficiary']} ({body.get('purpose', '')})",
                            {"payment_id": pid}, user, float(body["amount"]))
    x("UPDATE v2_payments SET approval_id = ? WHERE payment_id = ?", [appr["approval_id"], pid])
    return {"payment": q1("SELECT * FROM v2_payments WHERE payment_id = ?", [pid]), "approval": appr}


def submit_payment(payment_id: str, user: dict[str, Any]) -> dict[str, Any]:
    p = q1("SELECT * FROM v2_payments WHERE payment_id = ?", [payment_id])
    if not p or p["status"] != "Draft" or not q(
            "UPDATE v2_payments SET status = 'Pending Approval', requested_by = ? WHERE payment_id = ? AND status = 'Draft' RETURNING payment_id",
            [user["user_id"], payment_id]):
        raise HTTPException(409, "Only draft payments can be submitted")
    try:
        appr = request_approval("PAYMENT", payment_id, f"{p['currency']} {p['amount']:,.2f} to {p['beneficiary']} ({p['purpose']})",
                                {"payment_id": payment_id}, user, p["amount"])
    except Exception:
        x("UPDATE v2_approvals SET status = 'Cancelled' WHERE kind = 'PAYMENT' AND entity_id = ? AND status = 'Pending'", [payment_id])
        x("UPDATE v2_payments SET status = 'Draft' WHERE payment_id = ?", [payment_id])
        raise
    x("UPDATE v2_payments SET status = 'Pending Approval', approval_id = ?, requested_by = ? WHERE payment_id = ?", [appr["approval_id"], user["user_id"], payment_id])
    return {"payment": q1("SELECT * FROM v2_payments WHERE payment_id = ?", [payment_id]), "approval": appr}


def payment_release_handler(payload: dict[str, Any], user: dict[str, Any]) -> str:
    if not q("UPDATE v2_payments SET status = 'Released', approved_by = ? WHERE payment_id = ? AND status = 'Pending Approval' RETURNING payment_id",
             [user["user_id"], payload["payment_id"]]):
        raise HTTPException(409, "Payment is no longer pending approval")
    p = q1("SELECT * FROM v2_payments WHERE payment_id = ?", [payload["payment_id"]])
    audit(user["name"], "PAYMENT_RELEASED", "payment", p["payment_id"], {"amount": p["amount"], "beneficiary": p["beneficiary"]})
    return f"Released {p['currency']} {p['amount']:,.2f} via SWIFT pain.001"


def payment_reject_handler(payload: dict[str, Any], user: dict[str, Any]) -> str:
    x("UPDATE v2_payments SET status = 'Rejected', approved_by = ? WHERE payment_id = ? AND status = 'Pending Approval'", [user["user_id"], payload["payment_id"]])
    return f"Payment {payload['payment_id']} rejected"


def pain001(payment_id: str) -> str:
    p = q1("SELECT * FROM v2_payments WHERE payment_id = ?", [payment_id])
    if not p:
        raise HTTPException(404, "Payment not found")
    if p["status"] != "Released":
        raise HTTPException(409, f"pain.001 is only generated for released payments (status: {p['status']})")
    p = {k: escape(str(v)) if isinstance(v, str) else v for k, v in p.items()}
    ccy = quoteattr(p["currency"])
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.09">
  <CstmrCdtTrfInitn>
    <GrpHdr><MsgId>{p['payment_id']}-{AS_OF:%Y%m%d}</MsgId><CreDtTm>{p['created_at']}</CreDtTm><NbOfTxs>1</NbOfTxs>
      <CtrlSum>{p['amount']:.2f}</CtrlSum><InitgPty><Nm>{p['fund']}</Nm></InitgPty></GrpHdr>
    <PmtInf><PmtInfId>{p['payment_id']}</PmtInfId><PmtMtd>TRF</PmtMtd><ReqdExctnDt><Dt>{p['value_date']}</Dt></ReqdExctnDt>
      <Dbtr><Nm>{p['fund']}</Nm></Dbtr>
      <CdtTrfTxInf><PmtId><EndToEndId>{p['payment_id']}</EndToEndId></PmtId>
        <Amt><InstdAmt Ccy={ccy}>{p['amount']:.2f}</InstdAmt></Amt>
        <CdtrAgt><FinInstnId><BICFI>{p['beneficiary_bic']}</BICFI></FinInstnId></CdtrAgt>
        <Cdtr><Nm>{p['beneficiary']}</Nm></Cdtr><CdtrAcct><Id><Othr><Id>{p['account']}</Id></Othr></Id></CdtrAcct>
        <RmtInf><Ustrd>{p['purpose']}</Ustrd></RmtInf></CdtTrfTxInf>
    </PmtInf>
  </CstmrCdtTrfInitn>
</Document>"""


# ---------------------------------------------------------------- FX / share-class hedging

def hedging() -> list[dict[str, Any]]:
    out = []
    for h in q("SELECT * FROM v2_hedges"):
        acct = next((a for a in A.capital_accounts(h["fund"]) if a["investor_id"] == h["investor_id"]), None)
        class_nav = acct["ending_capital"] if acct else 0.0
        ratio = h["hedge_notional_usd"] / class_nav if class_nav else 0.0
        drift = ratio - h["target_ratio"]
        fx = A.fxr(h["ccy"], AS_OF)
        out.append({**h, "class_nav_usd": rnd(class_nav), "class_nav_local": rnd(class_nav / fx), "hedge_ratio_pct": rnd(ratio * 100, 2),
                    "drift_pct": rnd(drift * 100, 2), "status": "Rebalance" if abs(drift) > 0.02 else "Within tolerance",
                    "spot": fx, "proposed_adjustment_usd": rnd(class_nav * h["target_ratio"] - h["hedge_notional_usd"]),
                    "proposed_trade": f"{'SELL' if class_nav > h['hedge_notional_usd'] else 'BUY'} {h['ccy']} {abs(class_nav - h['hedge_notional_usd']) / fx:,.0f} "
                                      f"1M forward vs USD (roll {h['forward_maturity']})"})
    return out


def roll_hedge(share_class_id: str, user: dict[str, Any]) -> dict[str, Any]:
    h = next((r for r in hedging() if r["share_class_id"] == share_class_id), None)
    if not h:
        raise HTTPException(404, "Share class not found")
    x("UPDATE v2_hedges SET hedge_notional_usd = ?, forward_maturity = ? WHERE share_class_id = ?",
      [h["class_nav_usd"] * h["target_ratio"], date(2027, 1, 29), share_class_id])
    audit(user["name"], "HEDGE_ROLLED", "share_class", share_class_id, {"trade": h["proposed_trade"], "adjustment_usd": h["proposed_adjustment_usd"]})
    return next(r for r in hedging() if r["share_class_id"] == share_class_id)

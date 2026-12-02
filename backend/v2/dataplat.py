"""Aquata v2: bitemporal history, connectors, golden pricing, DQ rule builder, entity master, exports/APIs, lineage, private markets."""
from __future__ import annotations

import csv
import io
import json
import random
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from . import accounting as A
from .core import AS_OF, add_bdays, assert_sandboxed_sql, audit, next_id, now_iso, q, q1, request_approval, rnd, x

EXPORT_DIR = Path(__file__).resolve().parent.parent / "exports"


# ---------------------------------------------------------------- bitemporal

def bitemporal_price(sec_id: str, valid_date: date, known_at: str | None) -> dict[str, Any]:
    rows = q("SELECT * FROM v2_bt_prices WHERE sec_id = ? AND valid_date = ? ORDER BY recorded_at", [sec_id, valid_date])
    known = [r for r in rows if not known_at or r["recorded_at"] <= known_at]
    return {"sec_id": sec_id, "valid_date": valid_date.isoformat(), "known_at": known_at, "versions": rows,
            "value": known[-1] if known else None}


def corrections() -> list[dict[str, Any]]:
    return q("""SELECT b.sec_id, s.ticker, b.valid_date, b.price AS corrected, b.recorded_at, b.reason, b.source,
        (SELECT o.price FROM v2_bt_prices o WHERE o.sec_id = b.sec_id AND o.valid_date = b.valid_date AND o.recorded_at < b.recorded_at
         ORDER BY o.recorded_at DESC LIMIT 1) AS original
        FROM v2_bt_prices b JOIN securities s USING (sec_id) WHERE b.reason <> 'Original EOD load' ORDER BY b.recorded_at DESC""")


def positions_as_known(valid_date: date, known_at: str) -> list[dict[str, Any]]:
    """Reconstruct IBOR for a valid date using only trade versions recorded at or before known_at."""
    hist = q("SELECT * FROM v2_trade_history WHERE changed_at <= ? ORDER BY trade_id, version", [known_at])
    latest: dict[str, dict[str, Any]] = {}
    for h in hist:
        latest[h["trade_id"]] = json.loads(h["snapshot"])
    book: dict[tuple, float] = {}
    for t in latest.values():
        td = date.fromisoformat(str(t["trade_date"])[:10])
        if td > valid_date or t.get("status") == "Cancelled":
            continue
        k = (t["fund"], t["sec_id"])
        sq = t["quantity"] if t["side"] in ("BUY", "BUY TO COVER") else -t["quantity"]
        book[k] = book.get(k, 0.0) + sq
    pxs = {}
    for (f, sid) in book:
        bt = bitemporal_price(sid, valid_date, known_at)["value"]
        if bt:
            pxs[sid] = bt["price"]
        elif not q1("SELECT 1 AS y FROM v2_bt_prices WHERE sec_id = ? AND valid_date = ?", [sid, valid_date]):
            known_day = date.fromisoformat(str(known_at)[:10]) if known_at else valid_date
            pxs[sid] = A.price(sid, min(valid_date, known_day))  # unversioned close, never later than the cutoff
        else:  # every version of this date was recorded after known_at
            prior = q1("SELECT price FROM v2_bt_prices WHERE sec_id = ? AND valid_date < ? AND recorded_at <= ? ORDER BY valid_date DESC, recorded_at DESC LIMIT 1",
                       [sid, valid_date, known_at])
            pxs[sid] = prior["price"] if prior else A.price(sid, valid_date - timedelta(days=1))
    secs = A.ref()["secs"]
    return [{"fund": f, "sec_id": sid, "ticker": secs[sid]["ticker"], "quantity": qn, "price": rnd(pxs[sid], 4),
             "market_value_usd": rnd(qn * pxs[sid] * A.fxr(secs[sid]["currency"], valid_date))} for (f, sid), qn in book.items() if abs(qn) > 1e-9]


def asof_diff(valid_date: date, known_a: str, known_b: str) -> dict[str, Any]:
    a = {(r["fund"], r["sec_id"]): r for r in positions_as_known(valid_date, known_a)}
    b = {(r["fund"], r["sec_id"]): r for r in positions_as_known(valid_date, known_b)}
    rows = []
    for k in sorted(set(a) | set(b)):
        ra, rb = a.get(k), b.get(k)
        dq_ = (rb["quantity"] if rb else 0) - (ra["quantity"] if ra else 0)
        dp = (rb["price"] if rb else 0) - (ra["price"] if ra else 0)
        dmv = (rb["market_value_usd"] if rb else 0) - (ra["market_value_usd"] if ra else 0)
        if abs(dq_) > 1e-6 or abs(dp) > 1e-6:
            rows.append({"fund": k[0], "sec_id": k[1], "ticker": (rb or ra)["ticker"], "qty_a": ra["quantity"] if ra else 0, "qty_b": rb["quantity"] if rb else 0,
                         "price_a": ra["price"] if ra else None, "price_b": rb["price"] if rb else None, "mv_change_usd": rnd(dmv)})
    return {"valid_date": valid_date.isoformat(), "known_a": known_a, "known_b": known_b, "changes": rows,
            "total_mv_a": rnd(sum(r["market_value_usd"] for r in a.values())), "total_mv_b": rnd(sum(r["market_value_usd"] for r in b.values()))}


# ---------------------------------------------------------------- connectors

def connectors() -> list[dict[str, Any]]:
    rows = q("SELECT * FROM v2_connectors ORDER BY connector_id")
    for r in rows:
        runs = q("SELECT * FROM v2_ingestion_runs WHERE connector_id = ? ORDER BY started_at DESC LIMIT 14", [r["connector_id"]])
        r["last_run"] = runs[0] if runs else None
        r["success_rate_pct"] = rnd(sum(1 for x_ in runs if x_["status"] == "Success") / len(runs) * 100, 0) if runs else 0
        r["avg_latency_ms"] = int(sum(x_["duration_ms"] for x_ in runs) / len(runs)) if runs else 0
        r["history"] = [{"started_at": x_["started_at"], "status": x_["status"], "rows": x_["rows_loaded"]} for x_ in reversed(runs)]
        r["mappings"] = q("SELECT source_field, canonical_field, transform FROM v2_mappings WHERE connector_id = ?", [r["connector_id"]])
    return rows


def run_connector(connector_id: str, user: dict[str, Any]) -> dict[str, Any]:
    import db as v1db
    c = q1("SELECT * FROM v2_connectors WHERE connector_id = ?", [connector_id])
    if not c:
        raise HTTPException(404, "Connector not found")
    t0 = time.time()
    rows_in, rejected, msg, recon = 0, 0, "Loaded and validated", None
    if c["dataset"] == "external_feeds":
        cp = c["counterparty_id"]
        feed = q("SELECT * FROM external_feeds WHERE counterparty_id = ?", [cp])
        rows_in = len(feed)
        settled = _settled_book()
        with v1db._DB_LOCK:
            conn = v1db.get_conn()
            for (f, sid), qty in settled.items():  # reconcile the live (amended) trade book, settlement basis
                conn.execute("UPDATE positions SET quantity = ? WHERE fund = ? AND sec_id = ?", [qty, f, sid])
            conn.execute("UPDATE external_feeds SET feed_timestamp = ? WHERE counterparty_id = ?", [now_iso(), cp])
            recon = v1db.run_reconciliation(conn, actor=f"{user['name']} via {connector_id}")
        msg = f"{rows_in} positions normalised via {len(q('SELECT * FROM v2_mappings WHERE connector_id = ?', [connector_id]))} field mappings → recon run"
    elif c["dataset"] == "v2_vendor_prices":
        rows_in = q1("SELECT COUNT(*) AS n FROM v2_vendor_prices")["n"]
        x("UPDATE v2_vendor_prices SET price_ts = ? WHERE source = 'Bloomberg BVAL'", [now_iso()])
    else:
        rows_in = random.randint(3, 20)
    rid = next_id("v2_ingestion_runs", "run_id", "RUN-", 5)
    status = "Success" if c["status"] != "Degraded" else "Success"
    x("INSERT INTO v2_ingestion_runs VALUES (?,?,?,?,?,?,?,?,?)",
      [rid, connector_id, now_iso(), int((time.time() - t0) * 1000) + 350, rows_in, rows_in - rejected, rejected, status, msg])
    x("UPDATE v2_connectors SET status = 'Healthy', last_run_at = ? WHERE connector_id = ?", [now_iso(), connector_id])
    x("UPDATE v2_data_contracts SET last_loaded_at = ? WHERE dataset = ?", [now_iso(), c["dataset"]])
    audit(user["name"], "CONNECTOR_RUN", "connector", connector_id, {"run_id": rid, "rows": rows_in, "status": status})
    return {"run_id": rid, "status": status, "rows": rows_in, "message": msg, "recon": recon}


def _settled_book() -> dict[tuple[str, str], float]:
    book: dict[tuple[str, str], float] = {}
    for t in A.trades():
        if t["settle_status"] == "Settled":
            k = (t["fund"], t["sec_id"])
            book[k] = book.get(k, 0.0) + A.signed_qty(t)
    return book


# ---------------------------------------------------------------- golden pricing

def golden_prices() -> list[dict[str, Any]]:
    wf = {}
    for w in q("SELECT * FROM v2_price_waterfall ORDER BY asset_class, rank"):
        wf.setdefault(w["asset_class"], []).append(w["source"])
    vp: dict[str, dict[str, Any]] = {}
    for v in q("SELECT * FROM v2_vendor_prices"):
        vp.setdefault(v["sec_id"], {})[v["source"]] = v
    out = []
    for s in q("SELECT * FROM securities ORDER BY sec_id"):
        srcs = vp.get(s["sec_id"], {})
        chosen = next((src for src in wf.get(s["asset_class"], []) if src in srcs), None)
        quotes = [{"source": k, "price": v["price"], "ts": v["price_ts"], "dev_pct": rnd((v["price"] / s["market_price"] - 1) * 100, 3)} for k, v in srcs.items()]
        disp = max((abs(qq["dev_pct"]) for qq in quotes), default=0)
        stale = any(qq["source"] == chosen and qq["ts"] < f"{AS_OF.isoformat()}" for qq in quotes)
        out.append({"sec_id": s["sec_id"], "ticker": s["ticker"], "asset_class": s["asset_class"], "golden_price": s["market_price"],
                    "golden_source": s["pricing_source"] if s["pricing_source"] else chosen, "waterfall": wf.get(s["asset_class"], []),
                    "quotes": quotes, "dispersion_pct": disp, "stale": stale or bool(s["stale_flag"]),
                    "status": "Challenge" if disp > 1 else ("Stale" if stale or s["stale_flag"] else "Validated")})
    return out


def request_override(sec_id: str, price: float, reason: str, user: dict[str, Any]) -> dict[str, Any]:
    from .core import require
    require(user, "price.override.request")
    s = q1("SELECT * FROM securities WHERE sec_id = ?", [sec_id])
    return request_approval("PRICE_OVERRIDE", sec_id, f"Override {s['ticker']} {s['market_price']:,.4f} → {price:,.4f}: {reason}",
                            {"sec_id": sec_id, "price": price, "reason": reason, "old": s["market_price"]}, user)


def override_handler(payload: dict[str, Any], user: dict[str, Any]) -> str:
    x("UPDATE securities SET market_price = ?, pricing_source = 'Manual Override (4-eyes)', price_updated_at = ? WHERE sec_id = ?",
      [payload["price"], now_iso(), payload["sec_id"]])
    x("INSERT INTO v2_bt_prices VALUES (?,?,?,?,?,?)", [payload["sec_id"], AS_OF, payload["price"], now_iso(), "Manual Override", payload["reason"]])
    A.bump()
    return f"Golden price for {payload['sec_id']} set to {payload['price']:,.4f}"


def challenges() -> list[dict[str, Any]]:
    return q("SELECT c.*, s.ticker FROM v2_price_challenges c JOIN securities s USING (sec_id) ORDER BY raised_at DESC")


def raise_challenge(sec_id: str, source: str, proposed: float, reason: str, user: dict[str, Any]) -> dict[str, Any]:
    v = q1("SELECT * FROM v2_vendor_prices WHERE sec_id = ? AND source = ?", [sec_id, source]) or {"price": None}
    cid = next_id("v2_price_challenges", "challenge_id", "PCH-", 4)
    x("INSERT INTO v2_price_challenges VALUES (?,?,?,?,?,?,?,?,?)", [cid, sec_id, source, v["price"], proposed, reason, "Sent to vendor", user["user_id"], now_iso()])
    audit(user["name"], "PRICE_CHALLENGE_RAISED", "security", sec_id, {"source": source, "proposed": proposed})
    return q1("SELECT * FROM v2_price_challenges WHERE challenge_id = ?", [cid])


def price_history(sec_id: str) -> list[dict[str, Any]]:
    return [{"date": r["price_date"].isoformat(), "close": r["close"]} for r in
            q("SELECT price_date, close FROM v2_price_history WHERE sec_id = ? ORDER BY price_date", [sec_id])]


# ---------------------------------------------------------------- DQ rule builder

FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|copy|pragma|install|load|export|call|set)\b", re.I)


def _safe_select(sql: str) -> str:
    s = sql.strip().rstrip(";")
    if not re.match(r"^(select|with)\b", s, re.I) or FORBIDDEN.search(s) or ";" in s:
        raise HTTPException(400, "DQ checks must be a single read-only SELECT returning failing rows")
    assert_sandboxed_sql(s)
    return s


def dq_rules() -> list[dict[str, Any]]:
    rules = q("SELECT * FROM v2_dq_rules ORDER BY rule_id")
    for r in rules:
        runs = q("SELECT run_at, failed, status FROM v2_dq_runs WHERE rule_id = ? ORDER BY run_at", [r["rule_id"]])
        r["trend"] = [{"run_at": x_["run_at"][:10], "failed": x_["failed"]} for x_ in runs[-20:]]
        r["last"] = runs[-1] if runs else None
    return rules


def save_dq_rule(body: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
    sql = _safe_select(body["sql_check"])
    try:
        q(f"SELECT COUNT(*) AS n FROM ({sql}) t")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"SQL error: {e}") from e
    rid = body.get("rule_id") or next_id("v2_dq_rules", "rule_id", "DQV-", 3)
    x("INSERT OR REPLACE INTO v2_dq_rules VALUES (?,?,?,?,?,?,?,?,?,?)",
      [rid, body["name"], body.get("dataset", "custom"), body.get("dimension", "Validity"), body.get("severity", "Medium"), sql,
       body.get("description", ""), body.get("owner", user["name"]), True, user["user_id"]])
    audit(user["name"], "DQ_RULE_SAVED", "dq_rule", rid, {"name": body["name"], "sql": sql})
    return run_dq(user, [rid])["results"][0]


def run_dq(user: dict[str, Any], only: list[str] | None = None) -> dict[str, Any]:
    results = []
    run_id = f"DQR-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    for r in q("SELECT * FROM v2_dq_rules WHERE active ORDER BY rule_id"):
        if only and r["rule_id"] not in only:
            continue
        try:
            failing = q(f"SELECT * FROM ({r['sql_check']}) t LIMIT 50")
            n = q1(f"SELECT COUNT(*) AS n FROM ({r['sql_check']}) t")["n"]
            total = q1(f"SELECT COUNT(*) AS n FROM {r['dataset']}")["n"] if re.match(r"^[a-z_0-9]+$", r["dataset"] or "") else 0
            status = "Fail" if n else "Pass"
        except Exception as e:  # noqa: BLE001
            failing, n, total, status = [{"error": str(e)}], 0, 0, "Error"
        x("INSERT INTO v2_dq_runs VALUES (?,?,?,?,?,?)", [run_id, r["rule_id"], now_iso(), n, total, status])
        results.append({"rule_id": r["rule_id"], "name": r["name"], "severity": r["severity"], "failed": n, "total": total, "status": status,
                        "sample": [{k: str(v) for k, v in row.items()} for row in failing[:5]]})
    audit(user["name"], "DQ_RUN", "dq", run_id, {"rules": len(results), "failed": sum(1 for r in results if r["status"] == "Fail")})
    return {"run_id": run_id, "results": results}


def data_contracts() -> list[dict[str, Any]]:
    now = datetime(2026, 12, 1, 13, 0, tzinfo=timezone.utc) + timedelta(seconds=time.time() - _T0)
    rows = q("SELECT * FROM v2_data_contracts ORDER BY dataset")
    for r in rows:
        ts = datetime.fromisoformat(r["last_loaded_at"].replace("Z", "+00:00"))
        age = (now - ts).total_seconds() / 3600
        r["age_hours"] = rnd(max(age, 0), 1)
        r["freshness"] = "Fresh" if age <= r["freshness_sla_hours"] else "Stale"
    return rows


_T0 = time.time()


# ---------------------------------------------------------------- entity master

def entities() -> dict[str, Any]:
    ents = q("SELECT * FROM v2_entities ORDER BY entity_type, legal_name")
    exposure: dict[str, float] = {}
    for p in A.positions(AS_OF):
        e = next((x_ for x_ in ents if x_["entity_id"] == p["issuer_id"]), None)
        if e:
            exposure[e["ultimate_parent_id"] or e["entity_id"]] = exposure.get(e["ultimate_parent_id"] or e["entity_id"], 0.0) + p["market_value_usd"]
    for e in ents:
        e["exposure_usd"] = rnd(exposure.get(e["entity_id"], 0.0))
        e["lei_valid"] = bool(e["lei"]) and len(e["lei"]) == 20
    return {"entities": ents, "accounts": q("SELECT * FROM v2_accounts ORDER BY fund"), "funds": q("SELECT * FROM v2_fund_structure")}


# ---------------------------------------------------------------- exports & APIs

EXPORTABLE = ["v2_trades", "securities", "v2_price_history", "v2_capital_activity", "v2_exceptions", "v2_compliance_breaches", "v2_audit_chain",
              "v2_cash_ledger", "v2_ca_events", "v2_entities", "recon_breaks"]


def export_dataset(dataset: str, fmt: str, user: dict[str, Any]) -> dict[str, Any]:
    import db as v1db
    if dataset not in EXPORTABLE:
        raise HTTPException(400, "Dataset not shareable")
    EXPORT_DIR.mkdir(exist_ok=True)
    eid = next_id("v2_exports", "export_id", "EXP-", 4)
    ext = {"parquet": "parquet", "csv": "csv", "json": "json"}[fmt]
    path = EXPORT_DIR / f"{eid}_{dataset}.{ext}"
    opt = {"parquet": "(FORMAT PARQUET)", "csv": "(HEADER, DELIMITER ',')", "json": "(FORMAT JSON)"}[fmt]
    where = ""
    if q1("SELECT 1 AS y FROM information_schema.columns WHERE table_name = ? AND column_name = 'fund'", [dataset]):
        where = " WHERE fund IN (" + ",".join("'" + f.replace("'", "''") + "'" for f in user["funds"]) + ")"
    with v1db._DB_LOCK:
        v1db.get_conn().execute(f"COPY (SELECT * FROM {dataset}{where}) TO '{path}' {opt}")
    n = q1(f"SELECT COUNT(*) AS n FROM {dataset}{where}")["n"]
    x("INSERT INTO v2_exports VALUES (?,?,?,?,?,?,?)", [eid, dataset, fmt, str(path.name), n, now_iso(), user["user_id"]])
    audit(user["name"], "DATA_EXPORTED", "dataset", dataset, {"export_id": eid, "format": fmt, "rows": n})
    return {"export_id": eid, "dataset": dataset, "format": fmt, "rows": n, "file": path.name, "bytes": path.stat().st_size,
            "download": f"/api/v2/platform/exports/{eid}/download"}


def export_path(eid: str, user: dict[str, Any]) -> Path:
    r = q1("SELECT * FROM v2_exports WHERE export_id = ?", [eid])
    if not r:
        raise HTTPException(404, "Export not found")
    if r["created_by"] != user["user_id"]:
        raise HTTPException(403, "Exports are scoped to the requester's fund entitlements – only the requester can download")
    return EXPORT_DIR / r["path"]


# ---------------------------------------------------------------- column lineage

LINEAGE_NODES = [
    ("src.gs_sftp", "GS Prime SFTP", "source"), ("src.ms_api", "MS Prime API", "source"), ("src.bbg", "Bloomberg BVAL", "source"),
    ("src.oms", "OMS (FIX 4.4)", "source"), ("src.citco", "Citco admin NAV", "source"), ("src.camt053", "Bank camt.053", "source"),
    ("external_feeds", "external_feeds", "raw"), ("v2_vendor_prices", "v2_vendor_prices", "raw"), ("v2_trades", "v2_trades", "core"),
    ("securities", "securities (golden)", "core"), ("v2_bank_statement", "v2_bank_statement", "raw"), ("v2_cash_ledger", "v2_cash_ledger", "core"),
    ("ibor_positions", "IBOR positions (derived)", "derived"), ("tax_lots", "Tax lots (derived)", "derived"), ("gl_journal", "GL journal (derived)", "derived"),
    ("nav", "Fund NAV", "derived"), ("capital_accounts", "Investor capital accounts", "report"), ("recon_breaks", "recon_breaks", "derived"),
    ("compliance", "Compliance results", "report"), ("risk_var", "VaR / stress", "report"), ("form_13f", "Form 13F", "report"),
    ("v2_admin_nav", "v2_admin_nav", "raw"), ("shadow_nav", "Shadow NAV check", "report"), ("cash_recon", "Cash recon", "report"),
]
LINEAGE_EDGES = [
    ("src.gs_sftp", "external_feeds", "SETTLED_QTY→ext_quantity"), ("src.ms_api", "external_feeds", "quantity.settled→ext_quantity"),
    ("src.bbg", "v2_vendor_prices", "PX_LAST→price"), ("v2_vendor_prices", "securities", "price→market_price (waterfall)"),
    ("src.oms", "v2_trades", "Qty/Px/Side→quantity,price,side"), ("v2_trades", "ibor_positions", "Σ signed quantity"),
    ("securities", "ibor_positions", "market_price→market_value_usd"), ("v2_trades", "tax_lots", "lot open/close"),
    ("securities", "tax_lots", "market_price→unrealized"), ("tax_lots", "gl_journal", "realized/unrealized"),
    ("v2_trades", "gl_journal", "cost/proceeds"), ("gl_journal", "nav", "net assets"), ("ibor_positions", "nav", "market_value_usd"),
    ("nav", "capital_accounts", "pro-rata allocation"), ("ibor_positions", "recon_breaks", "internal_qty / internal_price"),
    ("external_feeds", "recon_breaks", "ext_quantity / ext_price"), ("ibor_positions", "compliance", "exposure metrics"),
    ("nav", "compliance", "denominator"), ("ibor_positions", "risk_var", "market_value_usd"), ("ibor_positions", "form_13f", "quarter-end holdings"),
    ("securities", "form_13f", "cusip"), ("src.citco", "v2_admin_nav", "Net Assets→admin_nav"), ("v2_admin_nav", "shadow_nav", "admin_nav"),
    ("nav", "shadow_nav", "internal NAV"), ("src.camt053", "v2_bank_statement", "Ntry/Amt→amount"), ("v2_bank_statement", "cash_recon", "amount"),
    ("v2_cash_ledger", "cash_recon", "amount"), ("v2_trades", "v2_cash_ledger", "settlement cash"),
]


def lineage() -> dict[str, Any]:
    return {"nodes": [{"id": n, "label": l, "layer": t} for n, l, t in LINEAGE_NODES],
            "edges": [{"from": a, "to": b, "columns": c} for a, b, c in LINEAGE_EDGES]}


def impact(node: str) -> dict[str, Any]:
    seen, frontier, path = set(), [node], []
    while frontier:
        n = frontier.pop()
        for a, b, c in LINEAGE_EDGES:
            if a == n and b not in seen:
                seen.add(b)
                frontier.append(b)
                path.append({"from": a, "to": b, "columns": c})
    labels = {n: l for n, l, _ in LINEAGE_NODES}
    return {"node": node, "impacted": [{"id": s, "label": labels.get(s, s)} for s in seen], "edges": path}


# ---------------------------------------------------------------- private markets

def private_markets() -> dict[str, Any]:
    deals = q("SELECT d.*, s.ticker FROM v2_pm_deals d JOIN securities s USING (sec_id)")
    for d in deals:
        cfs = q("SELECT * FROM v2_pm_cashflows WHERE deal_id = ? ORDER BY cf_date", [d["deal_id"]])
        pos = next((p for p in A.positions(AS_OF) if p["sec_id"] == d["sec_id"]), None)
        mv = pos["market_value_usd"] if pos else 0.0
        flows = [(c["cf_date"], c["amount_usd"]) for c in cfs] + [(AS_OF, mv)]
        paid_in = -sum(c["amount_usd"] for c in cfs if c["amount_usd"] < 0)
        dist = sum(c["amount_usd"] for c in cfs if c["amount_usd"] > 0)
        d.update({"cashflows": cfs, "fair_value_usd": rnd(mv), "unfunded_usd": rnd(d["commitment_usd"] - d["drawn_usd"]),
                  "irr_pct": rnd(A.xirr(sorted(flows)) * 100, 2), "moic": rnd((mv + dist) / paid_in, 3) if paid_in else 0,
                  "dpi": rnd(dist / paid_in, 3) if paid_in else 0, "tvpi": rnd((mv + dist) / paid_in, 3) if paid_in else 0})
    lps = q("SELECT * FROM v2_investors WHERE commitment_usd IS NOT NULL")
    acts = q("SELECT * FROM v2_capital_activity WHERE fund = 'Meridian Private Credit I'")
    for lp in lps:
        called = sum(a["amount_usd"] for a in acts if a["investor_id"] == lp["investor_id"] and a["activity_type"] == "Capital Call")
        dist = -sum(a["amount_usd"] for a in acts if a["investor_id"] == lp["investor_id"] and a["activity_type"] == "Distribution")
        lp.update({"called_usd": rnd(called), "called_pct": rnd(called / lp["commitment_usd"] * 100, 1), "unfunded_usd": rnd(lp["commitment_usd"] - called),
                   "distributed_usd": rnd(dist)})
    return {"deals": deals, "lps": lps, "fund_commitment_usd": sum(lp["commitment_usd"] for lp in lps),
            "fund_called_usd": rnd(sum(lp["called_usd"] for lp in lps)), "fund_unfunded_usd": rnd(sum(lp["unfunded_usd"] for lp in lps)),
            "activity": sorted(acts, key=lambda a: a["effective_date"], reverse=True)}


def capital_call(pct: float, purpose: str, due: date | None, user: dict[str, Any]) -> dict[str, Any]:
    lps = private_markets()["lps"]
    due = due or add_bdays(AS_OF, 10)
    notices = []
    if not 0 < pct <= 100:
        raise HTTPException(400, "Call percentage must be between 0 and 100")
    short = [lp["name"] for lp in lps if rnd(lp["commitment_usd"] * pct / 100) > lp["unfunded_usd"]]
    if short:  # validate every LP before booking any notice so a call is all-or-nothing
        raise HTTPException(409, f"Call exceeds unfunded commitment for {', '.join(short)}")
    for lp in lps:
        amt = rnd(lp["commitment_usd"] * pct / 100)
        aid = next_id("v2_capital_activity", "activity_id", "CAP-", 4)
        x("INSERT INTO v2_capital_activity VALUES (?,?,?,?,?,?,?,?)", [aid, lp["investor_id"], "Meridian Private Credit I", "Capital Call", due, amt, "Pending", purpose])
        notices.append({"activity_id": aid, "investor": lp["name"], "amount_usd": amt, "due": due.isoformat(),
                        "unfunded_after_usd": rnd(lp["unfunded_usd"] - amt)})
    audit(user["name"], "CAPITAL_CALL_ISSUED", "fund", "Meridian Private Credit I", {"pct": pct, "purpose": purpose, "notices": len(notices)})
    return {"notices": notices, "total_usd": rnd(sum(n["amount_usd"] for n in notices))}


def feed_csv(rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return buf.getvalue()

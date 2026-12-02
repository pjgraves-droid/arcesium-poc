"""Compliance rules engine (pre/post-trade), market risk, regulatory reporting, counterparty limits, liquidity, ESG."""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import date
from typing import Any

from fastapi import HTTPException

from . import accounting as A
from .core import AS_OF, FUNDS, audit, bdays_between, next_id, now_iso, q, q1, rnd, x

EXCLUDED_ISSUER_SECTORS = {"Sovereign", "Index Derivatives", "Credit Indices", "FX"}
CUSTODY_ONLY = {"STT-CUST"}
RATING_SCORE = {"AAA": 7, "AA": 6, "A": 5, "BBB": 4, "BB": 3, "B": 2, "CCC": 1}


def _fund_nav(fund: str) -> float:
    n = A.nav_on(fund, AS_OF)
    return n["nav"] if n else 1.0


RULE_TYPES = {
    "issuer_concentration": "Issuer concentration (% NAV, parent look-through)",
    "sector_concentration": "Sector concentration (% NAV) – needs sector parameter",
    "gross_leverage": "Gross leverage (x NAV)",
    "counterparty_concentration": "Counterparty concentration (% gross)",
    "liquidity_floor": "Liquidity floor (% NAV liquidating ≤5d)",
    "esg_exclusion": "ESG exclusion (thermal coal revenue %)",
    "short_exposure": "Gross short exposure (% NAV)",
    "min_cash": "Minimum cash (% NAV)",
    "restricted_list": "Restricted list",
    "firm_issuer": "Firm-wide issuer concentration (% firm NAV)",
}


def _metrics(fund: str, rule: dict[str, Any], pos: list[dict[str, Any]], nav: float, extra_cash: float = 0.0) -> tuple[float, str]:
    rt = str(rule["rule_type"]).lower()
    if rt in ("issuer_concentration", "firm_issuer"):
        by: dict[str, float] = defaultdict(float)
        names = {}
        ents = {e["entity_id"]: e for e in q("SELECT entity_id, legal_name, ultimate_parent_id FROM v2_entities")}
        for p in pos:
            if p["sector"] in EXCLUDED_ISSUER_SECTORS or not p["issuer_id"]:
                continue
            parent = ents.get(p["issuer_id"], {}).get("ultimate_parent_id") or p["issuer_id"]
            by[parent] += p["market_value_usd"]
            names[parent] = ents.get(parent, {}).get("legal_name", parent)
        if not by:
            return 0.0, "—"
        k = max(by, key=lambda k_: abs(by[k_]))
        return abs(by[k]) / nav * 100, names[k]
    if rt == "sector_concentration":
        v = sum(p["market_value_usd"] for p in pos if p["sector"] == rule["param"])
        return v / nav * 100, rule["param"]
    if rt == "gross_leverage":
        return sum(abs(p["market_value_usd"]) for p in pos) / nav, "Gross / NAV"
    if rt == "counterparty_concentration":
        by = defaultdict(float)
        for p in pos:
            if p["counterparty_id"] not in CUSTODY_ONLY:
                by[p["counterparty_id"]] += abs(p["market_value_usd"])
        tot = sum(by.values())
        if not tot:
            return 0.0, "n/a (custody only)"
        k = max(by, key=by.get)
        return by[k] / tot * 100, k
    if rt == "liquidity_floor":
        liq = sum(abs(p["market_value_usd"]) for p in pos if _days_to_liquidate(p) <= 5)
        return liq / nav * 100, "≤5d @20% ADV"
    if rt == "esg_exclusion":
        worst = max((p for p in pos if p["quantity"] > 0), key=lambda p: _sec(p["sec_id"])["thermal_coal_pct"] or 0, default=None)
        if not worst:
            return 0.0, "—"
        return float(_sec(worst["sec_id"])["thermal_coal_pct"] or 0), worst["ticker"]
    if rt == "short_exposure":
        return sum(-p["market_value_usd"] for p in pos if p["quantity"] < 0) / nav * 100, "Gross short"
    if rt == "min_cash":
        n = A.nav_on(fund, AS_OF)
        return ((n["cash"] if n else 0.0) + extra_cash) / nav * 100, "Cash / NAV"
    if rt == "restricted_list":
        held = [p["ticker"] for p in pos if p["sec_id"] in {r["sec_id"] for r in q("SELECT sec_id FROM v2_restricted_list WHERE restriction = 'No new buys'")}]
        return 0.0, ", ".join(held) + " held (pre-existing – no new buys)" if held else "None held"
    raise HTTPException(400, f"Unsupported rule type '{rt}'")


def _sec(sid: str) -> dict[str, Any]:
    return A.ref()["secs"][sid]


def _status(rule: dict[str, Any], metric: float) -> str:
    rt = str(rule["rule_type"]).lower()
    if rt == "restricted_list":
        return "Pass"
    lower_bound = rt in ("liquidity_floor", "min_cash")
    thr = rule["threshold"]
    if lower_bound:
        if metric < thr:
            return "Breach"
        return "Warning" if metric < thr * rule["warn_pct"] / 100 else "Pass"
    if metric > thr:
        return "Breach"
    return "Warning" if metric > thr * rule["warn_pct"] / 100 else "Pass"


def _applicable(rule: dict[str, Any], fund: str) -> bool:
    if rule["scope_fund"] == fund:
        return True
    if rule["scope_fund"] != "ALL_FUNDS":
        return False
    override = q1("SELECT rule_id FROM v2_compliance_rules WHERE active AND lower(rule_type) = lower(?) AND scope_fund = ? AND COALESCE(param, '') = COALESCE(?, '')",
                  [rule["rule_type"], fund, rule.get("param")])
    return override is None


def run_post_trade(user: dict[str, Any] | None = None, record: bool = True) -> list[dict[str, Any]]:
    rules = q("SELECT * FROM v2_compliance_rules WHERE active ORDER BY rule_id")
    all_pos = A.positions(AS_OF)
    firm_nav = sum(_fund_nav(f) for f in FUNDS)
    out = []
    for r in rules:
        scopes = ["Firm"] if r["scope_fund"] == "FIRM" else [f for f in FUNDS if _applicable(r, f)]
        for f in scopes:
            if f == "Firm":
                metric, detail = _metrics(f, {**r, "rule_type": "issuer_concentration"}, all_pos, firm_nav)
            else:
                metric, detail = _metrics(f, r, [p for p in all_pos if p["fund"] == f], _fund_nav(f))
            st = _status(r, metric)
            unit = "x" if r["rule_type"] == "gross_leverage" else "%"
            row = {"rule_id": r["rule_id"], "name": r["name"], "fund": f, "severity": r["severity"], "metric": rnd(metric, 2),
                   "threshold": r["threshold"], "unit": unit, "status": st, "detail": detail, "description": r["description"],
                   "headroom": rnd(r["threshold"] - metric, 2), "rule_type": r["rule_type"]}
            if record and st == "Breach":
                existing = q1("SELECT * FROM v2_compliance_breaches WHERE rule_id = ? AND fund = ? AND status IN ('Open','Escalated','Waiver Requested','Waived')",
                              [r["rule_id"], f])
                if not existing:
                    bid = next_id("v2_compliance_breaches", "breach_id", "CB-", 4)
                    x("INSERT INTO v2_compliance_breaches VALUES (?,?,?,?,?,?,?,?,?)",
                      [bid, r["rule_id"], f, now_iso(), rnd(metric, 2), r["threshold"], "Open", detail, "Compliance Engine"])
                    audit("Compliance Engine", "COMPLIANCE_BREACH", "compliance_rule", r["rule_id"],
                          {"fund": f, "metric": rnd(metric, 2), "threshold": r["threshold"], "breach_id": bid})
                    existing = {"breach_id": bid, "status": "Open"}
                row["breach_id"] = existing["breach_id"]
                row["breach_status"] = existing["status"]
            out.append(row)
    if user:
        audit(user["name"], "COMPLIANCE_RUN", "compliance", "post-trade", {"rules": len(rules), "breaches": sum(1 for o in out if o["status"] == "Breach")})
    return out


def pretrade_check(fund: str, sec_id: str, side: str, qty: float, px: float) -> dict[str, Any]:
    s = _sec(sec_id)
    fx = A.fxr(s["currency"], AS_OF)
    sign = 1 if side in ("BUY", "BUY TO COVER") else -1
    pos = [dict(p) for p in A.positions(AS_OF) if p["fund"] == fund]
    hit = next((p for p in pos if p["sec_id"] == sec_id), None)
    delta_mv = sign * qty * px * fx
    if hit:
        hit["quantity"] += sign * qty
        hit["market_value_usd"] += delta_mv
    else:
        pos.append({"sec_id": sec_id, "ticker": s["ticker"], "sector": s["sector"], "issuer_id": s["issuer_id"], "quantity": sign * qty,
                    "market_value_usd": delta_mv, "counterparty_id": "GS-PB", "asset_class": s["asset_class"], "currency": s["currency"]})
    nav = _fund_nav(fund)
    base = {(r["rule_id"]): r for r in run_post_trade(record=False) if r["fund"] == fund}
    results = []
    for r in q("SELECT * FROM v2_compliance_rules WHERE active ORDER BY rule_id"):
        if r["scope_fund"] == "FIRM" or not _applicable(r, fund):
            continue
        if str(r["rule_type"]).lower() == "restricted_list":
            rl = q1("SELECT * FROM v2_restricted_list WHERE sec_id = ?", [sec_id])
            blocked = rl and sign > 0 and rl["restriction"] == "No new buys"
            results.append({"rule_id": r["rule_id"], "name": r["name"], "severity": r["severity"], "before": None, "after": None,
                            "threshold": None, "outcome": "Block" if blocked else ("Warn" if rl else "Pass"),
                            "detail": rl["reason"] if rl else "Not restricted"})
            continue
        after, detail = _metrics(fund, r, pos, nav, extra_cash=-delta_mv)
        before = base.get(r["rule_id"], {}).get("metric", 0.0)
        st = _status(r, after)
        worse = (after > before) if str(r["rule_type"]).lower() not in ("liquidity_floor", "min_cash") else (after < before)
        outcome = "Pass" if st == "Pass" or not worse else ("Block" if st == "Breach" and r["severity"] == "Hard" else "Warn")
        results.append({"rule_id": r["rule_id"], "name": r["name"], "severity": r["severity"], "before": rnd(before, 2),
                        "after": rnd(after, 2), "threshold": r["threshold"], "outcome": outcome, "detail": detail})
    overall = "Block" if any(r["outcome"] == "Block" for r in results) else ("Warn" if any(r["outcome"] == "Warn" for r in results) else "Pass")
    return {"fund": fund, "sec_id": sec_id, "ticker": s["ticker"], "side": side, "quantity": qty, "price": px,
            "notional_usd": rnd(abs(delta_mv)), "overall": overall, "results": results}


def breaches() -> list[dict[str, Any]]:
    return q("SELECT b.*, r.name, r.severity FROM v2_compliance_breaches b JOIN v2_compliance_rules r USING (rule_id) ORDER BY detected_at DESC")


def breach_action(breach_id: str, action: str, note: str, user: dict[str, Any]) -> dict[str, Any]:
    from .core import request_approval
    b = q1("SELECT * FROM v2_compliance_breaches WHERE breach_id = ?", [breach_id])
    if not b:
        raise HTTPException(404, "Breach not found")
    if action == "Request Waiver":
        appr = request_approval("COMPLIANCE_WAIVER", breach_id, f"Waive {b['rule_id']} for {b['fund']} ({b['metric']} vs {b['threshold']})",
                                {"breach_id": breach_id, "note": note}, user)
        x("UPDATE v2_compliance_breaches SET status = 'Waiver Requested', updated_by = ? WHERE breach_id = ?", [user["name"], breach_id])
        return {"approval": appr}
    status = {"Escalate": "Escalated", "Resolve": "Resolved", "Acknowledge": "Acknowledged"}[action]
    x("UPDATE v2_compliance_breaches SET status = ?, note = ?, updated_by = ? WHERE breach_id = ?", [status, note or b["note"], user["name"], breach_id])
    audit(user["name"], f"COMPLIANCE_{action.upper()}", "compliance_breach", breach_id, {"note": note})
    return q1("SELECT * FROM v2_compliance_breaches WHERE breach_id = ?", [breach_id])


def _waiver_handler(payload: dict[str, Any], user: dict[str, Any]) -> str:
    x("UPDATE v2_compliance_breaches SET status = 'Waived', updated_by = ? WHERE breach_id = ?", [user["name"], payload["breach_id"]])
    return f"Breach {payload['breach_id']} waived"


def _waiver_reject_handler(payload: dict[str, Any], user: dict[str, Any]) -> str:
    x("UPDATE v2_compliance_breaches SET status = 'Open', updated_by = ? WHERE breach_id = ?", [user["name"], payload["breach_id"]])
    return f"Waiver for {payload['breach_id']} rejected – breach reopened"


def rules() -> list[dict[str, Any]]:
    return q("SELECT * FROM v2_compliance_rules ORDER BY rule_id")


def upsert_rule(body: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
    rt = str(body.get("rule_type", "")).strip().lower()
    if rt not in RULE_TYPES:
        raise HTTPException(400, f"Unsupported rule type '{body.get('rule_type')}'. Supported: {', '.join(RULE_TYPES)}")
    if rt == "sector_concentration" and not body.get("param"):
        raise HTTPException(400, "Sector concentration rules need a sector parameter")
    if body.get("severity", "Soft") not in ("Hard", "Soft"):
        raise HTTPException(400, "Severity must be Hard or Soft")
    rid = body.get("rule_id") or next_id("v2_compliance_rules", "rule_id", "CR-", 3)
    x("INSERT OR REPLACE INTO v2_compliance_rules VALUES (?,?,?,?,?,?,?,?,?,?)",
      [rid, body["name"], rt, body.get("scope_fund", "ALL_FUNDS"), body.get("param"), float(body["threshold"]),
       float(body.get("warn_pct", 90)), body.get("severity", "Soft"), body.get("description", ""), bool(body.get("active", True))])
    audit(user["name"], "COMPLIANCE_RULE_SAVED", "compliance_rule", rid, body)
    return q1("SELECT * FROM v2_compliance_rules WHERE rule_id = ?", [rid])


def restricted() -> list[dict[str, Any]]:
    return q("SELECT r.*, s.ticker, s.name FROM v2_restricted_list r JOIN securities s USING (sec_id)")


# ---------------------------------------------------------------- market risk

def _returns_matrix(days_back: int = 250) -> tuple[list[date], dict[str, list[float]]]:
    days = bdays_between(date(2025, 12, 1), AS_OF)[-(days_back + 1):]
    out = {}
    for sid, s in A.ref()["secs"].items():
        lv = [A.price(sid, d) * A.fxr(s["currency"], d) for d in days]
        out[sid] = [(b / a - 1) if a else 0.0 for a, b in zip(lv, lv[1:])]
    return days[1:], out


BACKTEST_WINDOW = 125


def _backtest(pnl: list[float]) -> int:
    """Out-of-sample: each day's loss vs the 99% VaR estimated from the preceding window only."""
    exc = 0
    for i in range(BACKTEST_WINDOW, len(pnl)):
        w = sorted(pnl[i - BACKTEST_WINDOW:i])
        if -pnl[i] > -w[int(len(w) * 0.01)]:
            exc += 1
    return exc


def var_report(funds: list[str]) -> dict[str, Any]:
    days, rets = _returns_matrix()
    res = []
    for f in funds:
        pos = [p for p in A.positions(AS_OF) if p["fund"] == f]
        pnl = [sum(p["market_value_usd"] * rets[p["sec_id"]][i] for p in pos) for i in range(len(days))]
        nav = _fund_nav(f)
        srt = sorted(pnl)
        n = len(srt)
        v99, v95 = -srt[int(n * 0.01)], -srt[int(n * 0.05)]
        es = -statistics.mean(srt[: max(1, int(n * 0.025))])
        sd = statistics.pstdev(pnl)
        comp = []
        for p in pos:
            contrib = [p["market_value_usd"] * rets[p["sec_id"]][i] for i in range(len(days))]
            cov = statistics.mean([(a - statistics.mean(contrib)) * (b - statistics.mean(pnl)) for a, b in zip(contrib, pnl)])
            comp.append({"ticker": p["ticker"], "component_var_usd": rnd(2.326 * cov / sd if sd else 0.0), "market_value_usd": p["market_value_usd"]})
        comp.sort(key=lambda c: -abs(c["component_var_usd"]))
        res.append({"fund": f, "nav_usd": rnd(nav), "hist_var_99_usd": rnd(v99), "hist_var_95_usd": rnd(v95), "es_975_usd": rnd(es),
                    "param_var_99_usd": rnd(2.326 * sd), "var_99_pct_nav": rnd(v99 / nav * 100, 2),
                    "pnl_distribution": _histogram(pnl), "backtest_exceptions": _backtest(pnl), "backtest_days": max(0, len(pnl) - BACKTEST_WINDOW),
                    "component_var": comp[:8]})
    return {"as_of": AS_OF.isoformat(), "method": "Historical simulation, 250d full revaluation (linear), 1-day horizon", "funds": res}


def _histogram(vals: list[float], bins: int = 24) -> list[dict[str, Any]]:
    lo, hi = min(vals), max(vals)
    w = (hi - lo) / bins or 1
    counts = [0] * bins
    for v in vals:
        counts[min(bins - 1, int((v - lo) / w))] += 1
    return [{"bucket": rnd(lo + w * (i + 0.5), 0), "count": c} for i, c in enumerate(counts)]


SCENARIOS = [
    {"id": "EQ-20", "name": "Equity crash (-20%)", "equity": -0.20, "rates_bp": -50, "credit_bp": 120, "usd": 0.04},
    {"id": "RATES+100", "name": "Rates +100bp parallel", "equity": -0.05, "rates_bp": 100, "credit_bp": 25, "usd": 0.02},
    {"id": "CREDIT+200", "name": "Credit spread blowout (+200bp)", "equity": -0.10, "rates_bp": -25, "credit_bp": 200, "usd": 0.03},
    {"id": "USD+10", "name": "USD rally +10%", "equity": -0.03, "rates_bp": 10, "credit_bp": 10, "usd": 0.10},
    {"id": "COVID-20", "name": "Mar-2020 replay", "equity": -0.34, "rates_bp": -120, "credit_bp": 350, "usd": 0.06},
    {"id": "GILT-22", "name": "Sep-2022 UK LDI / gilt shock", "equity": -0.07, "rates_bp": 150, "credit_bp": 60, "usd": 0.08},
]


def _shock(p: dict[str, Any], sc: dict[str, Any]) -> float:
    s = _sec(p["sec_id"])
    mv = p["market_value_usd"]
    pnl = 0.0
    if s["asset_class"] in ("Equities",) or s["sector"] in ("Index Derivatives",) or p["sec_id"] == "SEC-016":
        beta = s["beta"] or 1.0
        pnl += mv * sc["equity"] * (beta if s["asset_class"] == "Equities" else (1.3 if p["sec_id"] == "SEC-016" else 1.0))
        if s["sector"] == "Index Derivatives":
            pnl = mv * max(-1.0, sc["equity"] * 9.5)
    if s["asset_class"] in ("Fixed Income", "Private Markets") or s["sector"] == "Credit Indices":
        dur = s["duration"] or 0.0
        if s["sector"] != "Credit Indices":
            pnl += -mv * dur * sc["rates_bp"] / 1e4
        if s["sector"] not in ("Sovereign",):
            spread_dur = dur if s["sector"] != "Credit Indices" else 4.4
            sign = -1 if s["sector"] != "Credit Indices" else 1  # long protection on CDX benefits from widening
            pnl += sign * abs(p["quantity"]) * 100 * spread_dur * sc["credit_bp"] / 1e4 * (0.35 if s["asset_class"] == "Private Markets" else 1.0) * (1 if s["sector"] != "Credit Indices" else 0.3)
    if s["currency"] != "USD":
        pnl += -mv * sc["usd"]
    if p["sec_id"] == "SEC-015":
        pnl += -mv * sc["usd"]
    return pnl


def stress(funds: list[str], custom: dict[str, Any] | None = None) -> dict[str, Any]:
    scs = SCENARIOS + ([{"id": "CUSTOM", "name": "Custom scenario", **custom}] if custom else [])
    pos = [p for p in A.positions(AS_OF) if p["fund"] in funds]
    out = []
    for sc in scs:
        by_fund = {}
        for f in funds:
            pnl = sum(_shock(p, sc) for p in pos if p["fund"] == f)
            by_fund[f] = {"pnl_usd": rnd(pnl), "pct_nav": rnd(pnl / _fund_nav(f) * 100, 2)}
        tot = sum(v["pnl_usd"] for v in by_fund.values())
        out.append({**sc, "by_fund": by_fund, "total_pnl_usd": rnd(tot),
                    "pct_nav": rnd(tot / sum(_fund_nav(f) for f in funds) * 100, 2)})
    return {"scenarios": out}


def sensitivities(funds: list[str]) -> list[dict[str, Any]]:
    out = []
    for p in A.positions(AS_OF):
        if p["fund"] not in funds:
            continue
        s = _sec(p["sec_id"])
        mv = p["market_value_usd"]
        row = {"fund": p["fund"], "ticker": p["ticker"], "asset_class": p["asset_class"], "market_value_usd": mv,
               "beta_adj_delta_usd": 0.0, "dv01_usd": 0.0, "cs01_usd": 0.0, "fx_delta_usd": 0.0, "vega_usd": 0.0, "gamma_usd": 0.0}
        if s["asset_class"] == "Equities" or p["sec_id"] == "SEC-016":
            row["beta_adj_delta_usd"] = rnd(mv * (s["beta"] or 1))
        if s["sector"] == "Index Derivatives":
            spot, k_, t_, vol = 6380.0, s.get("strike") or 6200.0, 17 / 365, 0.16
            d1 = (math.log(spot / k_) + 0.5 * vol * vol * t_) / (vol * math.sqrt(t_))
            nd1 = 0.5 * (1 + math.erf(d1 / math.sqrt(2)))
            pdf = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
            mult = p["quantity"]
            row.update({"beta_adj_delta_usd": rnd(nd1 * spot * mult / 100 * 0.01 * 100), "delta": rnd(nd1, 3),
                        "gamma_usd": rnd(pdf / (spot * vol * math.sqrt(t_)) * spot * spot * 0.0001 * mult), "vega_usd": rnd(spot * pdf * math.sqrt(t_) * 0.01 * mult)})
        if s["duration"] and s["sector"] != "Credit Indices":
            row["dv01_usd"] = rnd(-mv * s["duration"] / 1e4)
        if s["asset_class"] in ("Fixed Income", "Private Markets") and s["sector"] not in ("Sovereign",) or s["sector"] == "Credit Indices":
            row["cs01_usd"] = rnd((-1 if s["sector"] != "Credit Indices" else 1) * abs(p["quantity"]) * 100 * (s["duration"] or 4.4) / 1e4 * (0.3 if s["sector"] == "Credit Indices" else 1))
        if s["currency"] != "USD" or p["sec_id"] == "SEC-015":
            row["fx_delta_usd"] = rnd(mv * 0.01)
        out.append(row)
    return out


# ---------------------------------------------------------------- liquidity

def _days_to_liquidate(p: dict[str, Any], part: float = 0.20) -> float:
    s = _sec(p["sec_id"])
    if s["asset_class"] == "Private Markets":
        return 365.0
    adv = s["adv"] or 0
    if not adv:
        return 365.0
    return max(1.0, math.ceil(abs(p["quantity"]) / (adv * part)))


BUCKETS = [("Highly liquid (≤3d)", 3), ("Moderately liquid (4–7d)", 7), ("Less liquid (8–30d)", 30), ("Illiquid (>30d)", 1e9)]


def liquidity(funds: list[str], redemption_pct: float = 25.0, participation: float = 20.0) -> dict[str, Any]:
    out = []
    for f in funds:
        pos = [p for p in A.positions(AS_OF) if p["fund"] == f]
        nav = _fund_nav(f)
        n = A.nav_on(f, AS_OF)
        cash = n["cash"] if n else 0.0
        b = {name: 0.0 for name, _ in BUCKETS}
        rows = []
        for p in pos:
            d = _days_to_liquidate(p, participation / 100)
            name = next(nm for nm, lim in BUCKETS if d <= lim)
            b[name] += abs(p["market_value_usd"])
            rows.append({"ticker": p["ticker"], "market_value_usd": p["market_value_usd"], "days_to_liquidate": d, "bucket": name})
        need = nav * redemption_pct / 100
        avail, waterfall, t_ = max(cash, 0.0), [], 0
        for p in sorted(rows, key=lambda r: r["days_to_liquidate"]):
            if avail >= need:
                break
            if p["market_value_usd"] <= 0:
                continue
            avail += p["market_value_usd"]
            t_ = max(t_, p["days_to_liquidate"])
            waterfall.append(p["ticker"])
        remaining_nav = max(nav - need, 1.0)
        illiq_after = b["Illiquid (>30d)"] / remaining_nav * 100
        out.append({"fund": f, "nav_usd": rnd(nav), "buckets": [{"bucket": k, "value_usd": rnd(v), "pct_nav": rnd(v / nav * 100, 1)} for k, v in b.items()],
                    "redemption_pct": redemption_pct, "redemption_usd": rnd(need), "can_meet": avail >= need,
                    "days_to_meet": t_ if avail >= need else None, "liquidation_order": waterfall,
                    "illiquid_pct_before": rnd(b["Illiquid (>30d)"] / nav * 100, 1), "illiquid_pct_after": rnd(illiq_after, 1),
                    "positions": sorted(rows, key=lambda r: -r["days_to_liquidate"])})
    return {"participation_pct": participation, "funds": out}


# ---------------------------------------------------------------- counterparty credit

def counterparty_limits() -> list[dict[str, Any]]:
    ag = {a["counterparty_id"]: a for a in q("SELECT * FROM treasury_agreements")}
    pos = A.positions(AS_OF)
    out = []
    for cp, a in ag.items():
        cps = [p for p in pos if p["counterparty_id"] == cp]
        mv = sum(p["market_value_usd"] for p in cps)
        deriv_notional = sum(abs(p["market_value_usd"]) for p in cps if p["asset_class"] == "Derivatives")
        pfe = deriv_notional * 0.08 + sum(abs(p["market_value_usd"]) for p in cps if p["asset_class"] != "Derivatives") * 0.02
        exposure = max(0.0, a["collateral_posted_usd"] + max(a["cash_balance_usd"], 0) * 0.0 + pfe + max(mv, 0) * 0.0) + max(a["cash_balance_usd"], 0)
        gross = sum(abs(p["market_value_usd"]) for p in cps)
        usage = gross / a["credit_limit_usd"] * 100 if a["credit_limit_usd"] else 0.0
        out.append({"counterparty_id": cp, "name": a["counterparty_name"], "agreement": a["agreement_type"], "gross_exposure_usd": rnd(gross),
                    "net_mv_usd": rnd(mv), "pfe_addon_usd": rnd(pfe), "collateral_posted_usd": a["collateral_posted_usd"],
                    "cash_balance_usd": a["cash_balance_usd"], "credit_exposure_usd": rnd(exposure), "limit_usd": a["credit_limit_usd"],
                    "usage_pct": rnd(usage, 1), "status": "Breach" if usage > 100 else ("Alert" if usage > 75 else "Within limit")})
    return out


# ---------------------------------------------------------------- regulatory reporting

def regulatory() -> dict[str, Any]:
    pos = A.positions(AS_OF)
    q_end = date(2026, 9, 30)
    pos_q = A.positions(q_end)
    us_eq = [p for p in pos_q if p["asset_class"] == "Equities" and p["quantity"] > 0 and p["sec_id"] in
             ("SEC-001", "SEC-002", "SEC-003", "SEC-004", "SEC-006", "SEC-007", "SEC-008")]
    agg: dict[str, dict[str, Any]] = {}
    for p in us_eq:
        s = _sec(p["sec_id"])
        a = agg.setdefault(p["sec_id"], {"issuer": s["name"], "class": "COM" if p["sec_id"] not in ("SEC-003", "SEC-008") else "SPONSORED ADR",
                                         "cusip": s["cusip"], "value_usd": 0.0, "shares": 0.0, "discretion": "SOLE", "voting_sole": 0.0})
        a["value_usd"] += p["market_value_usd"]
        a["shares"] += p["quantity"]
        a["voting_sole"] += p["quantity"]
    f13 = [{**v, "value_usd": rnd(v["value_usd"]), "value_thousands": round(v["value_usd"] / 1000)} for v in agg.values()]
    shorts = []
    for p in pos:
        if p["quantity"] >= 0:
            continue
        s = _sec(p["sec_id"])
        ext = q1("SELECT shares_outstanding FROM v2_sec_ext WHERE sec_id = ?", [p["sec_id"]])
        shares_out = ext["shares_outstanding"] if ext else None
        if not shares_out:
            continue  # short-position regimes apply to listed shares only
        pct = -p["quantity"] / shares_out * 100
        if s["currency"] == "AUD":
            regime, rep = "ASIC RG 196 (Corporations Act s1020AB)", -p["market_value_usd"] / 0.652 > 100_000 or pct > 0.01
            thr = "> A$100k or 0.01% of shares on issue"
        else:
            regime, rep = "SEC Rule 13f-2 / Form SHO", -p["market_value_usd"] > 10_000_000 or pct > 2.5
            thr = "Monthly avg gross short ≥ US$10m or ≥ 2.5% of shares outstanding"
        shorts.append({"fund": p["fund"], "ticker": p["ticker"], "name": s["name"], "short_qty": -p["quantity"], "short_value_usd": rnd(-p["market_value_usd"]),
                       "pct_shares_outstanding": rnd(pct, 4), "regime": regime, "threshold": thr, "reportable": bool(rep),
                       "due": "T+3 (ASIC)" if s["currency"] == "AUD" else "14 days after month-end"})
    navs = {f: _fund_nav(f) for f in FUNDS}
    pf = []
    lq = liquidity(FUNDS)["funds"]
    for f in FUNDS:
        fp = [p for p in pos if p["fund"] == f]
        gav = sum(abs(p["market_value_usd"]) for p in fp)
        n = A.nav_on(f, AS_OF)
        borrowing = max(-(n["cash"] if n else 0), 0)
        top_cp = sorted(counterparty_limits(), key=lambda c: -c["gross_exposure_usd"])[:3]
        lb = next(l_ for l_ in lq if l_["fund"] == f)
        pf.append({"fund": f, "section": "Form PF §1b / §2 (Qualifying Hedge Fund)" if f != "Meridian Private Credit I" else "Form PF §1b / §4 (Private Credit)",
                   "gav_usd": rnd(gav), "nav_usd": rnd(navs[f]), "borrowings_usd": rnd(borrowing),
                   "gross_leverage_x": rnd(gav / navs[f], 2), "commitment_leverage_x": rnd((gav - sum(abs(p["market_value_usd"]) for p in fp if p["sec_id"] == "SEC-015") * 0.5) / navs[f], 2),
                   "top_counterparties": [c["counterparty_id"] for c in top_cp],
                   "liquidity_profile": lb["buckets"], "aifmd_annex_iv": {"principal_markets": sorted({p["currency"] for p in fp}),
                                                                         "sub_asset_types": sorted({p["sub_class"] for p in fp})[:6]}})
    return {"13f": {"period": q_end.isoformat(), "manager": "Meridian Capital Management LP", "cik": "0001987654",
                    "total_value_usd": rnd(sum(r["value_usd"] for r in f13)), "rows": f13, "lineage": ["v2_trades → IBOR (as-of 2026-09-30)", "securities.cusip", "v2_price_history"]},
            "short_positions": shorts, "form_pf": pf,
            "calendar": [{"report": "Form 13F-HR (Q3 2026)", "due": "2026-11-14", "status": "Filed"},
                         {"report": "Form 13F-HR (Q4 2026)", "due": "2027-02-14", "status": "Draft"},
                         {"report": "Form SHO (Nov-2026)", "due": "2026-12-14", "status": "Ready for review"},
                         {"report": "ASIC short position report (BHP)", "due": "2026-12-04", "status": "Ready for review"},
                         {"report": "Form PF (Q3 2026)", "due": "2026-11-29", "status": "Filed"},
                         {"report": "AIFMD Annex IV (H2 2026)", "due": "2027-01-31", "status": "Data collection"}]}


# ---------------------------------------------------------------- ESG

def esg(funds: list[str]) -> list[dict[str, Any]]:
    out = []
    for f in funds:
        pos = [p for p in A.positions(AS_OF) if p["fund"] == f and p["quantity"] > 0]
        rated = [p for p in pos if _sec(p["sec_id"])["esg_rating"]]
        tot = sum(p["market_value_usd"] for p in rated) or 1.0
        score = sum(RATING_SCORE.get(_sec(p["sec_id"])["esg_rating"], 4) * p["market_value_usd"] for p in rated) / tot
        waci = sum((_sec(p["sec_id"])["carbon_intensity"] or 0) * p["market_value_usd"] for p in rated) / tot
        flags = [{"ticker": p["ticker"], "issue": f"Thermal coal {_sec(p['sec_id'])['thermal_coal_pct']}% revenue"} for p in pos if (_sec(p["sec_id"])["thermal_coal_pct"] or 0) > 10]
        flags += [{"ticker": p["ticker"], "issue": f"{_sec(p['sec_id'])['controversy']} controversy"} for p in pos if _sec(p["sec_id"])["controversy"] == "Severe"]
        grade = min(RATING_SCORE, key=lambda k: abs(RATING_SCORE[k] - score))
        out.append({"fund": f, "coverage_pct": rnd(len(rated) / max(len(pos), 1) * 100, 0), "weighted_rating": grade, "score": rnd(score, 2),
                    "waci_tco2e_per_musd": rnd(waci, 1), "sfdr": "Article 8" if f == "Meridian Multi-Strat LP" else "Article 6",
                    "flags": flags, "holdings": [{"ticker": p["ticker"], "rating": _sec(p["sec_id"])["esg_rating"], "carbon": _sec(p["sec_id"])["carbon_intensity"],
                                                  "weight_pct": rnd(p["market_value_usd"] / tot * 100, 1)} for p in rated]})
    return out

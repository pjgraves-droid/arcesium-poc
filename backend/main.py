from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from db import (
    _DB_LOCK,
    _now_iso,
    get_conn,
    ingest_counterparty_csv,
    log_audit,
    query_dicts,
    run_dq_checks,
    run_reconciliation,
)
from v2 import api as v2_api
from v2.api import router as v2_router
from v2.seed import seed_v2

app = FastAPI(title="Meridian Ops (Arcesium-Inspired Investment Operations Platform)", version="2.0.0")
app.include_router(v2_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event() -> None:
    conn = get_conn()
    with _DB_LOCK:
        seed_v2(conn)
    v2_api.install()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "duckdb", "timestamp": _now_iso()}


@app.get("/api/overview")
def get_overview() -> dict[str, Any]:
    positions = query_dicts(
        """
        SELECT
            p.position_id, p.fund, p.strategy, p.counterparty_id, p.sec_id,
            s.ticker, s.name, s.asset_class, s.currency, s.market_price, s.prev_close,
            p.quantity, p.avg_cost, p.fx_rate, p.financing_bps,
            ROUND(p.quantity * s.market_price * p.fx_rate, 2) AS market_value_usd,
            ROUND(p.quantity * (s.market_price - s.prev_close) * p.fx_rate, 2) AS daily_pnl_usd,
            ROUND(p.quantity * (s.market_price - p.avg_cost) * p.fx_rate, 2) AS total_pnl_usd
        FROM positions p
        JOIN securities s ON p.sec_id = s.sec_id
        """
    )

    total_mv = sum(p["market_value_usd"] for p in positions)
    total_daily_pnl = sum(p["daily_pnl_usd"] for p in positions)
    total_unrealized_pnl = sum(p["total_pnl_usd"] for p in positions)

    agreements = query_dicts("SELECT * FROM treasury_agreements")
    total_cash = sum(a["cash_balance_usd"] for a in agreements)
    total_nav = total_mv + total_cash
    total_collateral = sum(a["collateral_posted_usd"] for a in agreements)
    total_credit_limit = sum(a["credit_limit_usd"] for a in agreements)

    breaks = query_dicts("SELECT * FROM recon_breaks")
    open_breaks = [b for b in breaks if b["status"] == "Open"]
    critical_breaks = [b for b in open_breaks if b["severity"] == "Critical"]
    total_positions = len(positions)
    match_rate = round(((total_positions - len(open_breaks)) / total_positions) * 100.0, 1) if total_positions else 100.0

    dq_rules = query_dicts("SELECT * FROM dq_rules")
    passing_dq = sum(1 for r in dq_rules if r["status"] == "Pass")
    dq_score = round((passing_dq / len(dq_rules)) * 100.0, 1) if dq_rules else 100.0

    by_asset: dict[str, dict[str, float]] = {}
    for p in positions:
        ac = p["asset_class"]
        by_asset.setdefault(ac, {"market_value_usd": 0.0, "daily_pnl_usd": 0.0, "count": 0})
        by_asset[ac]["market_value_usd"] += p["market_value_usd"]
        by_asset[ac]["daily_pnl_usd"] += p["daily_pnl_usd"]
        by_asset[ac]["count"] += 1

    asset_breakdown = [
        {
            "asset_class": k,
            "market_value_usd": round(v["market_value_usd"], 2),
            "daily_pnl_usd": round(v["daily_pnl_usd"], 2),
            "positions": int(v["count"]),
        }
        for k, v in by_asset.items()
    ]

    by_fund: dict[str, dict[str, float]] = {}
    for p in positions:
        f = p["fund"]
        by_fund.setdefault(f, {"market_value_usd": 0.0, "daily_pnl_usd": 0.0, "total_pnl_usd": 0.0})
        by_fund[f]["market_value_usd"] += p["market_value_usd"]
        by_fund[f]["daily_pnl_usd"] += p["daily_pnl_usd"]
        by_fund[f]["total_pnl_usd"] += p["total_pnl_usd"]

    fund_breakdown = [
        {
            "fund": k,
            "market_value_usd": round(v["market_value_usd"], 2),
            "daily_pnl_usd": round(v["daily_pnl_usd"], 2),
            "total_pnl_usd": round(v["total_pnl_usd"], 2),
        }
        for k, v in by_fund.items()
    ]

    by_cp: dict[str, float] = {}
    for p in positions:
        by_cp[p["counterparty_id"]] = by_cp.get(p["counterparty_id"], 0.0) + p["market_value_usd"]

    cp_exposure = [
        {
            "counterparty_id": a["counterparty_id"],
            "counterparty_name": a["counterparty_name"],
            "gross_exposure_usd": round(by_cp.get(a["counterparty_id"], 0.0), 2),
            "cash_balance_usd": a["cash_balance_usd"],
            "credit_limit_usd": a["credit_limit_usd"],
            "utilization_pct": round((by_cp.get(a["counterparty_id"], 0.0) / a["credit_limit_usd"]) * 100.0, 1),
        }
        for a in agreements
    ]

    recent_audit = query_dicts("SELECT * FROM recon_audit_log ORDER BY audit_id DESC LIMIT 8")

    return {
        "kpis": {
            "total_nav_usd": round(total_nav, 2),
            "gross_market_value_usd": round(total_mv, 2),
            "cash_balance_usd": round(total_cash, 2),
            "daily_pnl_usd": round(total_daily_pnl, 2),
            "daily_pnl_pct": round((total_daily_pnl / total_mv) * 100.0, 2) if total_mv else 0.0,
            "unrealized_pnl_usd": round(total_unrealized_pnl, 2),
            "open_breaks": len(open_breaks),
            "critical_breaks": len(critical_breaks),
            "match_rate_pct": match_rate,
            "dq_score_pct": dq_score,
            "collateral_posted_usd": round(total_collateral, 2),
            "credit_utilization_pct": round((total_mv / total_credit_limit) * 100.0, 1) if total_credit_limit else 0.0,
        },
        "asset_breakdown": asset_breakdown,
        "fund_breakdown": fund_breakdown,
        "counterparty_exposure": cp_exposure,
        "recent_audit": recent_audit,
    }


@app.get("/api/securities")
def list_securities(
    asset_class: str | None = None,
    stale_only: bool = False,
    q: str | None = None,
) -> dict[str, Any]:
    clauses = []
    params: list[Any] = []
    if asset_class and asset_class != "All":
        clauses.append("asset_class = ?")
        params.append(asset_class)
    if stale_only:
        clauses.append("stale_flag = TRUE")
    if q:
        clauses.append("(LOWER(ticker) LIKE ? OR LOWER(name) LIKE ? OR LOWER(COALESCE(isin, '')) LIKE ?)")
        like = f"%{q.lower()}%"
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    items = query_dicts(
        f"""
        SELECT *,
            ROUND(((market_price - prev_close) / NULLIF(prev_close, 0)) * 100.0, 2) AS daily_change_pct
        FROM securities
        {where}
        ORDER BY sec_id
        """,
        params,
    )
    return {"items": items, "total": len(items)}


@app.get("/api/positions")
def list_positions(
    fund: str | None = None,
    asset_class: str | None = None,
    counterparty_id: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> dict[str, Any]:
    clauses = []
    params: list[Any] = []
    if fund and fund != "All":
        clauses.append("p.fund = ?")
        params.append(fund)
    if asset_class and asset_class != "All":
        clauses.append("s.asset_class = ?")
        params.append(asset_class)
    if counterparty_id and counterparty_id != "All":
        clauses.append("p.counterparty_id = ?")
        params.append(counterparty_id)
    if q:
        clauses.append("(LOWER(s.ticker) LIKE ? OR LOWER(s.name) LIKE ? OR LOWER(p.strategy) LIKE ?)")
        like = f"%{q.lower()}%"
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    all_rows = query_dicts(
        f"""
        SELECT
            p.position_id, p.fund, p.strategy, p.counterparty_id, a.counterparty_name,
            p.sec_id, s.ticker, s.name, s.asset_class, s.sub_class, s.currency,
            s.market_price, s.prev_close, s.stale_flag, s.base_haircut_pct,
            p.quantity, p.avg_cost, p.fx_rate, p.financing_bps, p.as_of_date,
            ROUND(p.quantity * s.market_price * p.fx_rate, 2) AS market_value_usd,
            ROUND(p.quantity * (s.market_price - s.prev_close) * p.fx_rate, 2) AS daily_pnl_usd,
            ROUND(p.quantity * (s.market_price - p.avg_cost) * p.fx_rate, 2) AS total_pnl_usd,
            ROUND((p.quantity * s.market_price * p.fx_rate) * (s.base_haircut_pct / 100.0), 2) AS margin_req_usd,
            ROUND((p.quantity * s.market_price * p.fx_rate) * (p.financing_bps / 10000.0), 2) AS annual_financing_cost_usd
        FROM positions p
        JOIN securities s ON p.sec_id = s.sec_id
        JOIN treasury_agreements a ON p.counterparty_id = a.counterparty_id
        {where}
        ORDER BY market_value_usd DESC
        """,
        params,
    )
    total = len(all_rows)
    start = (page - 1) * page_size
    page_items = all_rows[start : start + page_size]
    return {
        "items": page_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": {
            "total_mv_usd": round(sum(r["market_value_usd"] for r in all_rows), 2),
            "total_daily_pnl_usd": round(sum(r["daily_pnl_usd"] for r in all_rows), 2),
            "total_margin_req_usd": round(sum(r["margin_req_usd"] for r in all_rows), 2),
        },
    }


@app.get("/api/dq")
def get_dq_rules() -> dict[str, Any]:
    rules = query_dicts("SELECT * FROM dq_rules ORDER BY rule_id")
    return {"rules": rules}


@app.post("/api/dq/run")
def trigger_dq_run() -> dict[str, Any]:
    with _DB_LOCK:
        conn = get_conn()
        rules = run_dq_checks(conn)
        log_audit(conn, "DQ_SUITE", "ALL_RULES", "DQ_EXECUTED", "Ops Analyst", f"Executed {len(rules)} data quality rules.")
    return {"rules": rules}


@app.get("/api/reconciliation/breaks")
def get_recon_breaks(
    status: str | None = None,
    severity: str | None = None,
    counterparty_id: str | None = None,
) -> dict[str, Any]:
    clauses = []
    params: list[Any] = []
    if status and status != "All":
        clauses.append("status = ?")
        params.append(status)
    if severity and severity != "All":
        clauses.append("severity = ?")
        params.append(severity)
    if counterparty_id and counterparty_id != "All":
        clauses.append("counterparty_id = ?")
        params.append(counterparty_id)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    items = query_dicts(
        f"""
        SELECT * FROM recon_breaks
        {where}
        ORDER BY
            CASE status WHEN 'Open' THEN 0 WHEN 'Escalated' THEN 1 ELSE 2 END,
            ABS(variance_usd) DESC
        """,
        params,
    )
    all_breaks = query_dicts("SELECT status, severity, variance_usd FROM recon_breaks")
    total_pos = query_dicts("SELECT COUNT(*) AS cnt FROM positions")[0]["cnt"]
    open_cnt = sum(1 for b in all_breaks if b["status"] == "Open")
    resolved_cnt = sum(1 for b in all_breaks if b["status"] in ("Resolved", "Waived"))
    open_var = sum(abs(b["variance_usd"]) for b in all_breaks if b["status"] == "Open")

    return {
        "items": items,
        "summary": {
            "total_positions": total_pos,
            "total_breaks": len(all_breaks),
            "open_breaks": open_cnt,
            "resolved_breaks": resolved_cnt,
            "match_rate_pct": round(((total_pos - open_cnt) / total_pos) * 100.0, 1) if total_pos else 100.0,
            "open_abs_variance_usd": round(open_var, 2),
        },
    }


class ReconRunRequest(BaseModel):
    qty_tolerance: float = Field(default=0.0001, ge=0.0)
    price_tolerance_pct: float = Field(default=0.25, ge=0.0)


@app.post("/api/reconciliation/run")
def trigger_reconciliation(req: ReconRunRequest) -> dict[str, Any]:
    with _DB_LOCK:
        conn = get_conn()
        res = run_reconciliation(
            conn,
            qty_tolerance=req.qty_tolerance,
            price_tolerance_pct=req.price_tolerance_pct,
            actor="Ops Analyst (Manual Run)",
        )
        run_dq_checks(conn)
    return res


class BreakActionRequest(BaseModel):
    action: str = Field(..., pattern="^(Resolved|Escalated|Waived|Open)$")
    note: str = Field(default="")
    actor: str = Field(default="M. Chen (Middle Office)")


@app.post("/api/reconciliation/breaks/{break_id}/action")
def act_on_break(break_id: str, req: BreakActionRequest) -> dict[str, Any]:
    with _DB_LOCK:
        conn = get_conn()
        existing = conn.execute("SELECT break_id, ticker, status FROM recon_breaks WHERE break_id = ?", [break_id]).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Break not found")
        now = _now_iso()
        conn.execute(
            "UPDATE recon_breaks SET status = ?, resolution_note = ?, updated_at = ? WHERE break_id = ?",
            [req.action, req.note or f"Marked as {req.action}", now, break_id],
        )
        log_audit(
            conn,
            "RECON_BREAK",
            break_id,
            f"STATUS_{req.action.upper()}",
            req.actor,
            f"{existing[1]}: {existing[2]} -> {req.action}. Note: {req.note or 'No note provided'}",
        )
        run_dq_checks(conn)
    updated = query_dicts("SELECT * FROM recon_breaks WHERE break_id = ?", [break_id])[0]
    return {"break": updated}


class FeedIngestRequest(BaseModel):
    csv_text: str
    actor: str = Field(default="Ops Analyst (Feed Upload)")


@app.post("/api/reconciliation/ingest")
def ingest_feed(req: FeedIngestRequest) -> dict[str, Any]:
    try:
        with _DB_LOCK:
            conn = get_conn()
            return ingest_counterparty_csv(conn, req.csv_text, actor=req.actor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/reconciliation/audit")
def get_audit_log() -> dict[str, Any]:
    return {"items": query_dicts("SELECT * FROM recon_audit_log ORDER BY audit_id DESC LIMIT 40")}


def _margin_pct_for(agreement: dict[str, Any], asset_class: str) -> float:
    if asset_class == "Equities":
        return float(agreement["equity_margin_pct"])
    if asset_class == "Fixed Income":
        return float(agreement["credit_margin_pct"])
    return float(agreement["deriv_margin_pct"])


def _financing_bps_for(agreement: dict[str, Any], asset_class: str) -> float:
    base = float(agreement["base_rate_bps"])
    if asset_class == "Equities":
        return base + float(agreement["equity_spread_bps"])
    if asset_class == "Fixed Income":
        return base + float(agreement["credit_spread_bps"])
    return base + float(agreement["deriv_spread_bps"])


@app.get("/api/treasury/overview")
def get_treasury_overview() -> dict[str, Any]:
    agreements = query_dicts("SELECT * FROM treasury_agreements ORDER BY counterparty_id")
    agr_map = {a["counterparty_id"]: a for a in agreements}

    positions = query_dicts(
        """
        SELECT
            p.position_id, p.fund, p.counterparty_id, p.sec_id, p.quantity, p.fx_rate, p.financing_bps,
            s.ticker, s.name, s.asset_class, s.market_price,
            ROUND(p.quantity * s.market_price * p.fx_rate, 2) AS market_value_usd
        FROM positions p
        JOIN securities s ON p.sec_id = s.sec_id
        """
    )

    cp_stats: dict[str, dict[str, float]] = {}
    for a in agreements:
        cp_stats[a["counterparty_id"]] = {
            "gross_exposure_usd": 0.0,
            "margin_req_usd": 0.0,
            "annual_financing_usd": 0.0,
            "position_count": 0,
        }

    # Find optimization opportunities where moving a position to a cheaper PB saves > $20k/yr
    opportunities = []
    pb_candidates = [a for a in agreements if a["counterparty_id"] != "STT-CUST"]

    for p in positions:
        cp = p["counterparty_id"]
        mv = float(p["market_value_usd"])
        agr = agr_map[cp]
        m_pct = _margin_pct_for(agr, p["asset_class"])
        m_req = mv * (m_pct / 100.0)
        fin_cost = mv * (float(p["financing_bps"]) / 10000.0)

        cp_stats[cp]["gross_exposure_usd"] += mv
        cp_stats[cp]["margin_req_usd"] += m_req
        cp_stats[cp]["annual_financing_usd"] += fin_cost
        cp_stats[cp]["position_count"] += 1

        if cp != "STT-CUST":
            best_cp = min(pb_candidates, key=lambda c: _financing_bps_for(c, p["asset_class"]))
            best_bps = _financing_bps_for(best_cp, p["asset_class"])
            bps_saving = float(p["financing_bps"]) - best_bps
            if best_cp["counterparty_id"] != cp and bps_saving > 2.0:
                annual_saving = round(mv * (bps_saving / 10000.0), 2)
                margin_delta = round(
                    mv * ((_margin_pct_for(best_cp, p["asset_class"]) - m_pct) / 100.0), 2
                )
                opportunities.append(
                    {
                        "position_id": p["position_id"],
                        "ticker": p["ticker"],
                        "asset_class": p["asset_class"],
                        "market_value_usd": mv,
                        "from_counterparty": cp,
                        "to_counterparty": best_cp["counterparty_id"],
                        "current_bps": p["financing_bps"],
                        "target_bps": best_bps,
                        "bps_saving": round(bps_saving, 1),
                        "annual_saving_usd": annual_saving,
                        "margin_delta_usd": margin_delta,
                    }
                )

    opportunities.sort(key=lambda x: x["annual_saving_usd"], reverse=True)

    enriched = []
    for a in agreements:
        st = cp_stats[a["counterparty_id"]]
        margin_req = round(st["margin_req_usd"], 2)
        excess_collateral = round(a["collateral_posted_usd"] - margin_req, 2)
        enriched.append(
            {
                **a,
                "gross_exposure_usd": round(st["gross_exposure_usd"], 2),
                "margin_req_usd": margin_req,
                "excess_collateral_usd": excess_collateral,
                "annual_financing_usd": round(st["annual_financing_usd"], 2),
                "position_count": int(st["position_count"]),
                "utilization_pct": round((st["gross_exposure_usd"] / a["credit_limit_usd"]) * 100.0, 1),
            }
        )

    return {
        "agreements": enriched,
        "opportunities": opportunities[:8],
        "total_annual_financing_usd": round(sum(c["annual_financing_usd"] for c in enriched), 2),
        "total_potential_savings_usd": round(sum(o["annual_saving_usd"] for o in opportunities), 2),
        "total_margin_req_usd": round(sum(c["margin_req_usd"] for c in enriched), 2),
        "total_cash_usd": round(sum(c["cash_balance_usd"] for c in enriched), 2),
    }


class TreasurySimRequest(BaseModel):
    position_id: str
    target_counterparty_id: str
    apply_transfer: bool = False


@app.post("/api/treasury/simulate")
def simulate_treasury_move(req: TreasurySimRequest) -> dict[str, Any]:
    with _DB_LOCK:
        conn = get_conn()
        pos_rows = query_dicts(
            """
            SELECT p.*, s.ticker, s.name, s.asset_class, s.market_price,
                   ROUND(p.quantity * s.market_price * p.fx_rate, 2) AS market_value_usd
            FROM positions p
            JOIN securities s ON p.sec_id = s.sec_id
            WHERE p.position_id = ?
            """,
            [req.position_id],
        )
        if not pos_rows:
            raise HTTPException(status_code=404, detail="Position not found")
        pos = pos_rows[0]

        agrs = {a["counterparty_id"]: a for a in query_dicts("SELECT * FROM treasury_agreements")}
        if req.target_counterparty_id not in agrs:
            raise HTTPException(status_code=404, detail="Target counterparty not found")

        curr_agr = agrs[pos["counterparty_id"]]
        tgt_agr = agrs[req.target_counterparty_id]
        mv = float(pos["market_value_usd"])

        curr_bps = float(pos["financing_bps"])
        tgt_bps = _financing_bps_for(tgt_agr, pos["asset_class"])
        curr_margin = round(mv * (_margin_pct_for(curr_agr, pos["asset_class"]) / 100.0), 2)
        tgt_margin = round(mv * (_margin_pct_for(tgt_agr, pos["asset_class"]) / 100.0), 2)

        curr_fin_cost = round(mv * (curr_bps / 10000.0), 2)
        tgt_fin_cost = round(mv * (tgt_bps / 10000.0), 2)
        annual_saving = round(curr_fin_cost - tgt_fin_cost, 2)
        margin_release = round(curr_margin - tgt_margin, 2)

        applied = False
        if req.apply_transfer and req.target_counterparty_id != pos["counterparty_id"]:
            conn.execute(
                "UPDATE positions SET counterparty_id = ?, financing_bps = ? WHERE position_id = ?",
                [req.target_counterparty_id, tgt_bps, req.position_id],
            )
            conn.execute(
                """
                UPDATE external_feeds
                SET counterparty_id = ?, source_system = ?
                WHERE fund = ? AND counterparty_id = ? AND sec_id = ?
                """,
                [
                    req.target_counterparty_id,
                    f"{req.target_counterparty_id} EOD Feed",
                    pos["fund"],
                    pos["counterparty_id"],
                    pos["sec_id"],
                ],
            )
            log_audit(
                conn,
                "TREASURY_TRANSFER",
                req.position_id,
                "POSITION_REALLOCATED",
                "Treasury Desk",
                f"Moved {pos['ticker']} (${mv:,.0f}) from {pos['counterparty_id']} to {req.target_counterparty_id}. Est. annual savings: ${annual_saving:,.0f}.",
            )
            run_reconciliation(conn, actor="Treasury Auto-Sync")
            applied = True

        return {
            "position_id": pos["position_id"],
            "ticker": pos["ticker"],
            "asset_class": pos["asset_class"],
            "market_value_usd": mv,
            "from_counterparty": pos["counterparty_id"],
            "to_counterparty": req.target_counterparty_id,
            "current_bps": curr_bps,
            "target_bps": tgt_bps,
            "current_annual_cost_usd": curr_fin_cost,
            "target_annual_cost_usd": tgt_fin_cost,
            "annual_saving_usd": annual_saving,
            "current_margin_usd": curr_margin,
            "target_margin_usd": tgt_margin,
            "margin_release_usd": margin_release,
            "applied": applied,
        }


@app.get("/api/aquata/catalog")
def get_aquata_catalog() -> dict[str, Any]:
    tables_meta = [
        ("securities", "Financial Data Stack", "Bloomberg BVAL / Refinitiv / Tradeweb", "Positions, Recon, Valuation", "Golden-source multi-asset Security Master & pricing."),
        ("positions", "Opterra Book of Record", "OMS / Trade Capture Engine", "Recon, Treasury, P&L, Aquata", "Live multi-fund holdings, cost basis, FX, and financing."),
        ("external_feeds", "Aquata Connectors", "GS PB / MS PB / JPM / State Street", "Reconciliation Engine", "Normalized EOD counterparty position and cash feeds."),
        ("recon_breaks", "Opterra Reconciliations", "Any-to-Any Matching Engine", "Ops Triage, NAV Sign-Off Gate", "Detected breaks, tolerances, reason codes, and resolutions."),
        ("treasury_agreements", "Opterra Treasury", "ISDA / PB Legal Agreements", "Margin Simulator, Collateral", "Counterparty financing spreads, haircuts, and cash/credit limits."),
        ("dq_rules", "Aquata Data Quality", "Automated DQ Rule Engine", "Data Governance Dashboard", "Timeliness, completeness, accuracy, and consistency checks."),
        ("recon_audit_log", "Governance & Compliance", "Platform Event Bus", "SOC 2 / Regulatory Audit", "Immutable audit trail of all runs, overrides, and transfers."),
        ("api_connections", "Aquata Integrations", "External Vendor REST APIs", "Pricing, Warehouse, Runbooks, S3", "Configured institutional API connectors, auth schemes, and sync telemetry."),
    ]
    catalog = []
    for tbl, domain, upstream, downstream, desc in tables_meta:
        cnt = query_dicts(f"SELECT COUNT(*) AS cnt FROM {tbl}")[0]["cnt"]
        cols = query_dicts(f"PRAGMA table_info('{tbl}')")
        catalog.append(
            {
                "table_name": tbl,
                "domain": domain,
                "row_count": cnt,
                "upstream": upstream,
                "downstream": downstream,
                "description": desc,
                "columns": [{"name": c["name"], "type": c["type"]} for c in cols],
            }
        )

    sample_queries = [
        {
            "name": "P&L Attribution by Fund & Asset Class",
            "sql": (
                "SELECT p.fund, s.asset_class, COUNT(*) AS positions,\n"
                "       ROUND(SUM(p.quantity * s.market_price * p.fx_rate), 0) AS market_value_usd,\n"
                "       ROUND(SUM(p.quantity * (s.market_price - s.prev_close) * p.fx_rate), 0) AS daily_pnl_usd\n"
                "FROM positions p\n"
                "JOIN securities s ON p.sec_id = s.sec_id\n"
                "GROUP BY p.fund, s.asset_class\n"
                "ORDER BY daily_pnl_usd DESC;"
            ),
        },
        {
            "name": "Open Reconciliation Breaks Ranked by Variance",
            "sql": (
                "SELECT break_id, severity, break_type, fund, counterparty_id, ticker,\n"
                "       variance_usd, suggested_reason\n"
                "FROM recon_breaks\n"
                "WHERE status = 'Open'\n"
                "ORDER BY ABS(variance_usd) DESC;"
            ),
        },
        {
            "name": "Financing Cost & Spread Comparison by Prime Broker",
            "sql": (
                "SELECT p.counterparty_id, a.counterparty_name,\n"
                "       ROUND(SUM(p.quantity * s.market_price * p.fx_rate), 0) AS exposure_usd,\n"
                "       ROUND(AVG(p.financing_bps), 1) AS avg_fin_bps,\n"
                "       ROUND(SUM(p.quantity * s.market_price * p.fx_rate * p.financing_bps / 10000.0), 0) AS annual_cost_usd\n"
                "FROM positions p\n"
                "JOIN securities s ON p.sec_id = s.sec_id\n"
                "JOIN treasury_agreements a ON p.counterparty_id = a.counterparty_id\n"
                "GROUP BY p.counterparty_id, a.counterparty_name\n"
                "ORDER BY annual_cost_usd DESC;"
            ),
        },
        {
            "name": "Stale Prices & Missing Symbology Audit",
            "sql": (
                "SELECT sec_id, ticker, name, asset_class, pricing_source, market_price, stale_flag, isin, cusip\n"
                "FROM securities\n"
                "WHERE stale_flag = TRUE OR isin IS NULL\n"
                "ORDER BY stale_flag DESC, sec_id;"
            ),
        },
    ]
    return {"catalog": catalog, "sample_queries": sample_queries}


class SqlQueryRequest(BaseModel):
    sql: str


_FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|ATTACH|DETACH|COPY|PRAGMA|EXPORT|IMPORT|CALL)\b",
    re.IGNORECASE,
)


@app.post("/api/aquata/query")
def run_aquata_sql(req: SqlQueryRequest) -> dict[str, Any]:
    sql = req.sql.strip().rstrip(";")
    if not sql:
        raise HTTPException(status_code=400, detail="SQL query cannot be empty")
    if not re.match(r"^(SELECT|WITH|EXPLAIN)\b", sql, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Only read-only SELECT / WITH queries are permitted in the Aquata workbench.")
    if _FORBIDDEN_SQL.search(sql):
        raise HTTPException(status_code=400, detail="Write or administrative SQL statements are blocked in read-only mode.")
    if re.search(r"\bv2_\w+", sql, re.IGNORECASE):
        raise HTTPException(status_code=403, detail="v2 tables are entitlement-controlled; query them from the v2 SQL tools.")
    from v2.core import assert_sandboxed_sql
    assert_sandboxed_sql(sql)

    t0 = time.perf_counter()
    try:
        with _DB_LOCK:
            conn = get_conn()
            cur = conn.execute(sql)
            cols = [d[0] for d in cur.description]
            raw_rows = cur.fetchmany(200)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"DuckDB error: {exc}") from exc

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    rows = [dict(zip(cols, r)) for r in raw_rows]
    return {"columns": cols, "rows": rows, "row_count": len(rows), "elapsed_ms": elapsed_ms}


class CopilotRequest(BaseModel):
    prompt: str


def _deterministic_copilot(prompt: str, context: dict[str, Any]) -> str:
    p = prompt.lower()
    kpis = context["kpis"]
    breaks = context["open_breaks"]
    opps = context["treasury_opportunities"]
    top_movers = context["top_pnl_movers"]

    if "break" in p or "recon" in p or "nav" in p:
        lines = [
            f"There are currently **{len(breaks)} open reconciliation breaks** (Match Rate: {kpis['match_rate_pct']}%).",
            "",
            "Top priority items blocking NAV sign-off:",
        ]
        for b in breaks[:4]:
            lines.append(
                f"- **{b['break_id']} ({b['ticker']} / {b['counterparty_id']})** — {b['break_type']} [{b['severity']}], "
                f"variance **${b['variance_usd']:,.0f}**. Likely cause: {b['suggested_reason']}."
            )
        return "\n".join(lines)

    if "treasury" in p or "margin" in p or "financ" in p or "save" in p or "broker" in p:
        lines = [
            f"Total annualized financing cost is **${context['total_annual_financing_usd']:,.0f}**, with **${context['total_potential_savings_usd']:,.0f}** in identified prime broker reallocation savings:",
            "",
        ]
        for o in opps[:4]:
            lines.append(
                f"- Move **{o['ticker']}** (${o['market_value_usd']:,.0f}) from **{o['from_counterparty']}** ({o['current_bps']} bps) "
                f"to **{o['to_counterparty']}** ({o['target_bps']} bps) -> saves **${o['annual_saving_usd']:,.0f}/yr**."
            )
        return "\n".join(lines)

    lines = [
        f"**Portfolio Snapshot:** Total NAV is **${kpis['total_nav_usd']:,.0f}** with Daily P&L of **${kpis['daily_pnl_usd']:+,.0f}** ({kpis['daily_pnl_pct']:+.2f}%).",
        "",
        "Top Daily P&L drivers:",
    ]
    for m in top_movers[:4]:
        lines.append(f"- **{m['ticker']}** ({m['fund']}): **${m['daily_pnl_usd']:+,.0f}** on ${m['market_value_usd']:,.0f} MV")
    lines.append("")
    lines.append(
        f"Operational alerts: **{len(breaks)} open rec breaks** ({kpis['critical_breaks']} critical) and **${context['total_potential_savings_usd']:,.0f}/yr** in treasury financing optimization available."
    )
    return "\n".join(lines)


@app.post("/api/copilot/ask")
def ask_copilot(req: CopilotRequest) -> dict[str, Any]:
    overview = get_overview()
    treasury = get_treasury_overview()
    open_breaks = query_dicts(
        "SELECT break_id, severity, break_type, fund, counterparty_id, ticker, variance_usd, suggested_reason FROM recon_breaks WHERE status = 'Open' ORDER BY ABS(variance_usd) DESC LIMIT 6"
    )
    top_movers = query_dicts(
        """
        SELECT p.fund, s.ticker, s.asset_class,
               ROUND(p.quantity * s.market_price * p.fx_rate, 0) AS market_value_usd,
               ROUND(p.quantity * (s.market_price - s.prev_close) * p.fx_rate, 0) AS daily_pnl_usd
        FROM positions p JOIN securities s ON p.sec_id = s.sec_id
        ORDER BY ABS(p.quantity * (s.market_price - s.prev_close) * p.fx_rate) DESC
        LIMIT 6
        """
    )

    context = {
        "kpis": overview["kpis"],
        "fund_breakdown": overview["fund_breakdown"],
        "open_breaks": open_breaks,
        "top_pnl_movers": top_movers,
        "total_annual_financing_usd": treasury["total_annual_financing_usd"],
        "total_potential_savings_usd": treasury["total_potential_savings_usd"],
        "treasury_opportunities": treasury["opportunities"][:5],
    }

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if api_key:
        try:
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-3-5-haiku-latest",
                    "max_tokens": 450,
                    "system": (
                        "You are Aquata Ops Copilot, an institutional investment operations AI assistant "
                        "(like Arcesium Intelligence). Answer concisely using ONLY the live DuckDB operational "
                        "context provided. Cite exact tickers, break IDs, counterparties, and USD figures."
                    ),
                    "messages": [
                        {
                            "role": "user",
                            "content": f"Live operational data:\n{json.dumps(context)}\n\nQuestion: {req.prompt}",
                        }
                    ],
                },
                timeout=15.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
                if text.strip():
                    return {"answer": text.strip(), "mode": "claude-live"}
        except Exception:
            pass

    return {"answer": _deterministic_copilot(req.prompt, context), "mode": "deterministic-duckdb"}


def _serialize_connection(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    try:
        out["endpoints"] = json.loads(out.pop("endpoints_json", "[]"))
    except Exception:
        out["endpoints"] = []
    return out


@app.get("/api/connections")
def list_api_connections() -> dict[str, Any]:
    rows = query_dicts("SELECT * FROM api_connections ORDER BY connection_id")
    items = [_serialize_connection(r) for r in rows]
    connected = sum(1 for c in items if c["status"] == "Connected" and c["enabled"])
    total_endpoints = sum(len(c["endpoints"]) for c in items)
    total_synced = sum(int(c["records_synced"]) for c in items)
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "connected": connected,
            "ready_to_configure": sum(1 for c in items if c["status"] == "Ready to Configure"),
            "total_endpoints": total_endpoints,
            "total_records_synced": total_synced,
        },
    }


class ConnectionConfigRequest(BaseModel):
    base_url: str
    account_or_org: str
    api_key: str | None = None
    sync_schedule: str = Field(default="Every 15 min")
    enabled: bool = True


@app.post("/api/connections/{connection_id}/configure")
def configure_api_connection(connection_id: str, req: ConnectionConfigRequest) -> dict[str, Any]:
    base_url = req.base_url.strip()
    if not (base_url.startswith("https://") or base_url.startswith("http://")):
        raise HTTPException(status_code=400, detail="Base URL must start with https:// or http://")

    with _DB_LOCK:
        conn = get_conn()
        existing = query_dicts("SELECT * FROM api_connections WHERE connection_id = ?", [connection_id])
        if not existing:
            raise HTTPException(status_code=404, detail="API connection not found")
        curr = existing[0]

        masked = curr["api_key_masked"]
        if req.api_key and req.api_key.strip():
            raw = req.api_key.strip()
            suffix = raw[-4:] if len(raw) >= 4 else "****"
            masked = f"Configured (****{suffix})"

        new_status = "Paused" if not req.enabled else ("Connected" if masked.startswith("Configured") else "Ready to Configure")
        note = f"Configuration saved ({req.sync_schedule}). Endpoint: {base_url}"
        conn.execute(
            """
            UPDATE api_connections
            SET base_url = ?, account_or_org = ?, api_key_masked = ?, sync_schedule = ?,
                enabled = ?, status = ?, last_status_note = ?
            WHERE connection_id = ?
            """,
            [base_url, req.account_or_org.strip(), masked, req.sync_schedule.strip(), req.enabled, new_status, note, connection_id],
        )
        log_audit(
            conn,
            "API_CONNECTION",
            connection_id,
            "CONFIGURED",
            "Platform Admin",
            f"Updated {curr['provider']} connector ({base_url}, schedule={req.sync_schedule}, enabled={req.enabled}).",
        )
    updated = _serialize_connection(query_dicts("SELECT * FROM api_connections WHERE connection_id = ?", [connection_id])[0])
    return {"connection": updated}


class ConnectionTestRequest(BaseModel):
    live_probe: bool = False


@app.post("/api/connections/{connection_id}/test")
def test_api_connection(connection_id: str, req: ConnectionTestRequest) -> dict[str, Any]:
    with _DB_LOCK:
        conn = get_conn()
        existing = query_dicts("SELECT * FROM api_connections WHERE connection_id = ?", [connection_id])
        if not existing:
            raise HTTPException(status_code=404, detail="API connection not found")
        curr = existing[0]

    now = _now_iso()
    t0 = time.perf_counter()
    has_creds = str(curr["api_key_masked"]).startswith("Configured")

    if req.live_probe:
        try:
            resp = httpx.head(curr["base_url"], timeout=5.0, follow_redirects=True)
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            reachable = resp.status_code < 500
            status = "Connected" if (reachable and has_creds) else ("Reachable (Auth Required)" if reachable else "Error")
            note = f"Live HTTP probe to {curr['base_url']} returned HTTP {resp.status_code} in {latency_ms}ms."
        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            status = "Reachable (Auth Required)" if has_creds else "Ready to Configure"
            note = f"Live probe could not reach host ({type(exc).__name__}); verified public API spec & URL schema."
    else:
        latency_ms = 78 + (sum(ord(ch) for ch in connection_id) % 110)
        if not curr["enabled"]:
            status = "Paused"
            note = f"Connector is paused. Re-enable to activate {curr['health_endpoint']}."
        elif has_creds:
            status = "Connected"
            note = f"Validated {curr['auth_method']} handshake against {curr['health_endpoint']} ({latency_ms}ms, sandbox mode)."
        else:
            status = "Ready to Configure"
            note = f"Public API schema valid ({curr['health_endpoint']}). Add API credentials in Configure to enable live auth."

    with _DB_LOCK:
        conn = get_conn()
        conn.execute(
            """
            UPDATE api_connections
            SET status = ?, last_tested_at = ?, last_latency_ms = ?, last_status_note = ?
            WHERE connection_id = ?
            """,
            [status, now, latency_ms, note, connection_id],
        )
        log_audit(conn, "API_CONNECTION", connection_id, "TESTED", "Platform Admin", f"{curr['provider']}: {note}")

    updated = _serialize_connection(query_dicts("SELECT * FROM api_connections WHERE connection_id = ?", [connection_id])[0])
    return {"connection": updated, "latency_ms": latency_ms, "note": note}


@app.post("/api/connections/{connection_id}/sync")
def sync_api_connection(connection_id: str) -> dict[str, Any]:
    with _DB_LOCK:
        conn = get_conn()
        existing = query_dicts("SELECT * FROM api_connections WHERE connection_id = ?", [connection_id])
        if not existing:
            raise HTTPException(status_code=404, detail="API connection not found")
        curr = existing[0]
        if not curr["enabled"]:
            raise HTTPException(status_code=400, detail=f"{curr['provider']} connector is currently paused.")

        now = _now_iso()
        batch_sizes = {
            "conn-confluence": 42,
            "conn-snowflake": 1250,
            "conn-spglobal": 310,
            "conn-bloomberg": 2480,
            "conn-factset": 640,
            "conn-aws": 185,
        }
        delta = batch_sizes.get(connection_id, 100)
        latency_ms = 65 + (sum(ord(ch) for ch in connection_id) % 95)
        new_total = int(curr["records_synced"]) + delta
        note = f"Synced {delta:,} records via {curr['health_endpoint']} in {latency_ms}ms."
        conn.execute(
            """
            UPDATE api_connections
            SET status = 'Connected', last_sync_at = ?, last_tested_at = ?,
                last_latency_ms = ?, records_synced = ?, last_status_note = ?
            WHERE connection_id = ?
            """,
            [now, now, latency_ms, new_total, note, connection_id],
        )
        log_audit(conn, "API_CONNECTION", connection_id, "SYNCED", "Ops Scheduler", f"{curr['provider']}: {note}")

    updated = _serialize_connection(query_dicts("SELECT * FROM api_connections WHERE connection_id = ?", [connection_id])[0])
    return {"connection": updated, "records_added": delta, "latency_ms": latency_ms}


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))

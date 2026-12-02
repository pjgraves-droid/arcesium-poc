"""/api/v2 router – Meridian Ops Platform v2."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse

from . import accounting as A, ai, close as C, dataplat as D, posttrade as P, risk as R, treasury as T, workflow as W
from .core import (APPROVAL_RULES, AS_OF, FUNDS, ROLE_PERMISSIONS, USERS, audit, current_user, decide_approval, fund_filter, now_iso,
                   parse_date, q, q1, register_approval_handler, request_approval, require, rnd, verify_chain, x)

router = APIRouter(prefix="/api/v2", tags=["v2"])
U = Depends(current_user)


def _funds(user: dict[str, Any], fund: str | None) -> list[str]:
    fs = fund_filter(user, [fund] if fund and fund != "ALL" else None)
    if not fs:
        raise HTTPException(403, "Not entitled to this fund")
    return fs


def _one_fund(user: dict[str, Any], fund: str | None) -> str:
    return _funds(user, fund or user["funds"][0])[0]


def _entitled_row(user: dict[str, Any], table: str, key: str, value: str, label: str) -> dict[str, Any]:
    row = q1(f"SELECT * FROM {table} WHERE {key} = ?", [value])
    if not row:
        raise HTTPException(404, f"{label} not found")
    if row.get("fund") not in user["funds"]:
        raise HTTPException(403, f"{user['name']} is not entitled to {row.get('fund')}")
    return row


# ---------------------------------------------------------------- approval handlers

def _break_waiver(payload: dict[str, Any], user: dict[str, Any]) -> str:
    x("UPDATE recon_breaks SET status = 'Waived', resolution_note = ?, updated_at = ? WHERE break_id = ?",
      [f"Waived (4-eyes: {user['name']}): {payload.get('reason', '')}", now_iso(), payload["break_id"]])
    x("UPDATE v2_exceptions SET status = 'Resolved', updated_at = ? WHERE entity_ref = ?", [now_iso(), payload["break_id"]])
    return f"Break {payload['break_id']} waived"


def install() -> None:
    W.install()
    register_approval_handler("BREAK_WAIVER", _break_waiver)
    register_approval_handler("PRICE_OVERRIDE", D.override_handler)
    register_approval_handler("PAYMENT", T.payment_release_handler, T.payment_reject_handler)
    register_approval_handler("SWEEP", T.payment_release_handler, T.payment_reject_handler)
    register_approval_handler("PERIOD_LOCK", C.lock_override_handler)
    register_approval_handler("COMPLIANCE_WAIVER", R._waiver_handler, R._waiver_reject_handler)


# ---------------------------------------------------------------- identity & governance

@router.get("/meta")
def meta(user=U) -> dict[str, Any]:
    return {"as_of": AS_OF.isoformat(), "funds": FUNDS, "user": user, "users": USERS,
            "roles": {k: sorted(v) for k, v in ROLE_PERMISSIONS.items()}, "approval_kinds": APPROVAL_RULES,
            "pending_approvals": q1("SELECT COUNT(*) AS n FROM v2_approvals WHERE status = 'Pending'")["n"],
            "sso": {"provider": "Okta (SAML 2.0 / OIDC)", "mfa": "Enforced", "session": "8h idle timeout",
                    "scim": "Role & fund entitlements provisioned from IdP groups"}}


@router.get("/approvals")
def approvals(status: str | None = None, user=U) -> list[dict[str, Any]]:
    rows = q("SELECT * FROM v2_approvals" + (" WHERE status = ?" if status else "") + " ORDER BY requested_at DESC", [status] if status else [])
    for r in rows:
        rule = APPROVAL_RULES.get(r["kind"], {})
        r["label"] = rule.get("label", r["kind"])
        r["can_approve"] = r["status"] == "Pending" and rule.get("approve_perm") in ROLE_PERMISSIONS[user["role"]] and r["requested_by"] != user["user_id"]
        r["self_requested"] = r["requested_by"] == user["user_id"]
    return rows


@router.post("/approvals/{approval_id}/decide")
def decide(approval_id: str, body: dict[str, Any] = Body(...), user=U) -> dict[str, Any]:
    res = decide_approval(approval_id, body.get("decision", "Approved"), body.get("comment", ""), user)
    A.bump()
    return res


@router.get("/audit")
def audit_chain(limit: int = 200, entity_id: str | None = None, user=U) -> dict[str, Any]:
    sql = "SELECT * FROM v2_audit_chain" + (" WHERE entity_id = ?" if entity_id else "") + f" ORDER BY seq DESC LIMIT {int(limit)}"
    return {"rows": q(sql, [entity_id] if entity_id else []), "verification": verify_chain()}


@router.post("/audit/verify")
def audit_verify(body: dict[str, Any] = Body(default={}), user=U) -> dict[str, Any]:
    return verify_chain(body.get("simulate_tamper_seq"))


@router.get("/evidence")
def evidence(fund: str | None = None, user=U) -> dict[str, Any]:
    require(user, "audit.export")
    return C.evidence_pack(_one_fund(user, fund), user)


# ---------------------------------------------------------------- home / command centre

@router.get("/home")
def home(user=U) -> dict[str, Any]:
    funds = fund_filter(user)
    stats = [A.perf_stats(f) for f in funds]
    exc = W.listing(funds, "active")
    comp = [r for r in R.run_post_trade(record=False) if r["fund"] in funds and r["status"] != "Pass"]
    ladder = T.cash_ladder(funds)
    v = R.var_report(funds)
    series = A.nav_series(funds)
    return {"as_of": AS_OF.isoformat(), "funds": stats, "total_nav_usd": rnd(sum(s["nav_usd"] for s in stats)),
            "nav_series": series[-130:], "exceptions": {k: exc[k] for k in ("active", "sla_breached", "at_risk", "aging", "by_category")},
            "compliance": comp, "cash": {k: ladder[k] for k in ("opening_usd", "min_projected_usd", "sweepable_usd", "sweep_pickup_usd_pa")},
            "var": [{k: f[k] for k in ("fund", "hist_var_99_usd", "var_99_pct_nav")} for f in v["funds"]],
            "approvals_pending": q1("SELECT COUNT(*) AS n FROM v2_approvals WHERE status = 'Pending'")["n"],
            "close": [{"fund": f, **{k: C.checklist(f)[k] for k in ("complete", "total", "ready")}} for f in funds],
            "settlement": P.settlement_summary(funds)}


# ---------------------------------------------------------------- accounting / PerformA

@router.get("/accounting/positions")
def acc_positions(fund: str | None = None, as_of: str | None = None, user=U) -> list[dict[str, Any]]:
    return A.positions(parse_date(as_of), _funds(user, fund))


@router.get("/accounting/lots")
def acc_lots(method: str = "FIFO", fund: str | None = None, user=U) -> dict[str, Any]:
    return A.run_lots(method.upper(), AS_OF, _funds(user, fund))


@router.get("/accounting/lot-comparison")
def acc_lot_cmp(fund: str | None = None, user=U) -> Any:
    return A.lot_method_comparison(AS_OF, _funds(user, fund))


@router.get("/accounting/journal")
def acc_journal(fund: str | None = None, basis: str = "US GAAP", start: str | None = None, end: str | None = None, user=U) -> Any:
    f = _one_fund(user, fund)
    return A.journal(f, basis, parse_date(start, date(2026, 11, 1)), parse_date(end))


@router.get("/accounting/trial-balance")
def acc_tb(fund: str | None = None, basis: str = "US GAAP", end: str | None = None, user=U) -> Any:
    return A.trial_balance(_one_fund(user, fund), basis, parse_date(end))


@router.get("/accounting/book-tax")
def acc_booktax(fund: str | None = None, user=U) -> Any:
    return A.book_tax_differences(_one_fund(user, fund))


@router.get("/accounting/bases")
def acc_bases(user=U) -> Any:
    return A.BASES


@router.get("/accounting/nav-series")
def acc_nav_series(fund: str | None = None, user=U) -> Any:
    return A.nav_series(_funds(user, fund))


@router.get("/investors/capital-accounts")
def inv_accounts(fund: str | None = None, user=U) -> Any:
    f = _one_fund(user, fund)
    rows = A.capital_accounts(f)
    return {"fund": f, "accounts": rows, "activity": q("SELECT a.*, i.name FROM v2_capital_activity a JOIN v2_investors i USING (investor_id) WHERE a.fund = ? ORDER BY effective_date DESC", [f]),
            "structure": q("SELECT * FROM v2_fund_structure")}


@router.get("/investors/statement/{investor_id}")
def inv_statement(investor_id: str, user=U) -> Any:
    inv = q1("SELECT * FROM v2_investors WHERE investor_id = ?", [investor_id])
    if not inv:
        raise HTTPException(404, "Investor not found")
    _funds(user, inv["fund"])
    acct = next(a for a in A.capital_accounts(inv["fund"]) if a["investor_id"] == investor_id)
    return {"investor": inv, "account": acct, "activity": q("SELECT * FROM v2_capital_activity WHERE investor_id = ? ORDER BY effective_date", [investor_id]),
            "fund_perf": A.perf_stats(inv["fund"]), "generated_at": now_iso()}


@router.get("/investors/lookthrough")
def inv_lookthrough(user=U) -> Any:
    return A.feeder_lookthrough()


@router.get("/performance")
def performance(fund: str | None = None, user=U) -> Any:
    f = _one_fund(user, fund)
    return {"stats": A.perf_stats(f), "returns": A.returns(f), "attribution": A.attribution(f)}


@router.get("/close/checklist")
def close_checklist(fund: str | None = None, user=U) -> Any:
    return C.checklist(_one_fund(user, fund))


@router.post("/close/lock")
def close_lock(body: dict[str, Any] = Body(...), user=U) -> Any:
    return C.lock(_one_fund(user, body.get("fund")), parse_date(body.get("period"), date(2026, 11, 30)), body.get("note", ""), user)


# ---------------------------------------------------------------- post-trade

@router.get("/trades")
def trades(fund: str | None = None, status: str | None = None, sec_id: str | None = None, user=U) -> Any:
    return P.blotter(_funds(user, fund), status, sec_id)


@router.post("/trades")
def book(body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "trade.book")
    _funds(user, body.get("fund"))
    res = P.book_trade(body, user, R.pretrade_check)
    A.bump()
    return res


@router.post("/trades/pretrade")
def pretrade(body: dict[str, Any] = Body(...), user=U) -> Any:
    return R.pretrade_check(_one_fund(user, body.get("fund")), body["sec_id"], body["side"], float(body["quantity"]), float(body["price"]))


@router.post("/trades/{trade_id}/amend")
def amend(trade_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "trade.amend")
    _entitled_row(user, "v2_trades", "trade_id", trade_id, "Trade")
    res = P.amend_trade(trade_id, body.get("changes", {}), body.get("reason", ""), user)
    A.bump()
    return res


@router.post("/trades/{trade_id}/cancel")
def cancel(trade_id: str, body: dict[str, Any] = Body(default={}), user=U) -> Any:
    require(user, "trade.amend")
    _entitled_row(user, "v2_trades", "trade_id", trade_id, "Trade")
    res = P.cancel_trade(trade_id, body.get("reason", ""), user)
    A.bump()
    return res


@router.get("/trades/{trade_id}/history")
def history(trade_id: str, user=U) -> Any:
    _entitled_row(user, "v2_trades", "trade_id", trade_id, "Trade")
    return P.trade_history(trade_id)


@router.post("/trades/{trade_id}/affirm")
def affirm(trade_id: str, user=U) -> Any:
    require(user, "recon.act")
    return P.affirm(trade_id, user)


@router.post("/trades/{trade_id}/fail-action")
def fail_action(trade_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "recon.act")
    res = P.resolve_fail(trade_id, body.get("action", "Resettle"), user)
    A.bump()
    return res


@router.get("/settlement")
def settlement(fund: str | None = None, user=U) -> Any:
    return P.settlement_summary(_funds(user, fund))


@router.get("/ssi")
def ssi(user=U) -> Any:
    return q("SELECT * FROM v2_ssi ORDER BY counterparty_id, currency")


@router.get("/corporate-actions")
def cas(user=U) -> Any:
    return P.ca_list()


@router.get("/corporate-actions/{ca_id}")
def ca_detail(ca_id: str, user=U) -> Any:
    return {"event": q1("SELECT * FROM v2_ca_events WHERE ca_id = ?", [ca_id]), "entitlements": P.entitlements(ca_id)}


@router.post("/corporate-actions/{ca_id}/process")
def ca_process(ca_id: str, user=U) -> Any:
    require(user, "ca.process")
    res = P.process_ca(ca_id, user)
    A.bump()
    return res


@router.post("/corporate-actions/{ca_id}/elect")
def ca_elect(ca_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    ev = q1("SELECT election_choice FROM v2_ca_events WHERE ca_id = ?", [ca_id]) or {}
    tender = "Tender" in (body.get("choice"), ev.get("election_choice"))  # setting or withdrawing a tender is a PM decision
    require(user, "trade.book" if tender else "ca.process")
    return P.elect_ca(ca_id, body["choice"], user)


@router.get("/cash-recon")
def cash_recon(user=U) -> Any:
    return P.cash_recon_view()


@router.post("/cash-recon/run")
def cash_run(body: dict[str, Any] = Body(default={}), user=U) -> Any:
    require(user, "recon.act")
    return P.run_cash_match(user, float(body.get("tolerance", 1.0)))


@router.post("/cash-recon/{stmt_id}/exception")
def cash_exc(stmt_id: str, user=U) -> Any:
    require(user, "recon.act")
    return P.create_cash_exception(stmt_id, user)


@router.get("/derivatives")
def derivs(user=U) -> Any:
    return P.deriv_calendar()


@router.post("/derivatives/{event_id}/process")
def deriv_process(event_id: str, user=U) -> Any:
    require(user, "ca.process")
    return P.process_deriv_event(event_id, user)


@router.post("/breaks/{break_id}/waive")
def break_waive(break_id: str, body: dict[str, Any] = Body(default={}), user=U) -> Any:
    require(user, "waiver.request")
    b = q1("SELECT * FROM recon_breaks WHERE break_id = ?", [break_id])
    if not b:
        raise HTTPException(404, "Break not found")
    return request_approval("BREAK_WAIVER", break_id, f"Waive {b['ticker']} {b['break_type']} ({b['counterparty_id']}) variance ${b['variance_usd']:,.0f}: {body.get('reason', '')}",
                            {"break_id": break_id, "reason": body.get("reason", "")}, user, abs(b["variance_usd"]))


# ---------------------------------------------------------------- workflow

@router.get("/exceptions")
def exceptions(status: str | None = "active", category: str | None = None, fund: str | None = None, user=U) -> Any:
    W.sync_from_sources()
    return W.listing(_funds(user, fund), status, category)


@router.post("/exceptions/{exc_id}/action")
def exc_action(exc_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "exceptions.act")
    return W.act(exc_id, body["action"], body.get("note", ""), body.get("assignee"), body.get("root_cause"), user)


@router.post("/exceptions/auto-close")
def exc_auto(user=U) -> Any:
    require(user, "exceptions.act")
    return W.auto_close(user)


@router.get("/notifications")
def notifs(user=U) -> Any:
    return W.notifications()


@router.get("/sla-rules")
def sla_rules(user=U) -> Any:
    return q("SELECT * FROM v2_sla_rules ORDER BY category")


# ---------------------------------------------------------------- treasury

@router.get("/treasury/ladder")
def ladder(fund: str | None = None, horizon: int = 10, user=U) -> Any:
    return T.cash_ladder(_funds(user, fund), horizon)


@router.post("/treasury/sweep")
def sweep(body: dict[str, Any] = Body(...), user=U) -> Any:
    return T.request_sweep(float(body["amount"]), _one_fund(user, body.get("fund")), user)


@router.get("/treasury/margin")
def margin(user=U) -> Any:
    return {"replication": T.margin_replication(), "calls": q("SELECT * FROM v2_margin_calls ORDER BY call_date DESC, call_id DESC"),
            "csa": q("SELECT * FROM v2_csa_terms")}


@router.post("/treasury/margin/generate")
def margin_gen(user=U) -> Any:
    require(user, "margin.act")
    return T.generate_calls(user)


@router.post("/treasury/margin/{call_id}/action")
def margin_act(call_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "margin.act")
    return T.margin_action(call_id, body["action"], body.get("note", ""), user)


@router.get("/treasury/collateral")
def collateral(user=U) -> Any:
    return T.collateral_optimise()


@router.get("/treasury/secfin")
def secfin(user=U) -> Any:
    return T.sec_finance()


@router.post("/treasury/locates")
def locate(body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "locate.request")
    return T.request_locate(body["sec_id"], _one_fund(user, body.get("fund")), float(body["quantity"]), user)


@router.get("/treasury/payments")
def payments(user=U) -> Any:
    return [p for p in T.payments() if p["fund"] in user["funds"]]


@router.post("/treasury/payments")
def payment_new(body: dict[str, Any] = Body(...), user=U) -> Any:
    _funds(user, body.get("fund"))
    return T.create_payment(body, user)


@router.post("/treasury/payments/{payment_id}/submit")
def payment_submit(payment_id: str, user=U) -> Any:
    require(user, "payment.request")
    return T.submit_payment(payment_id, user)


@router.get("/treasury/payments/{payment_id}/pain001", response_class=PlainTextResponse)
def payment_xml(payment_id: str, user=U) -> str:
    _entitled_row(user, "v2_payments", "payment_id", payment_id, "Payment")
    return T.pain001(payment_id)


@router.get("/treasury/hedging")
def hedging(user=U) -> Any:
    return T.hedging()


@router.post("/treasury/hedging/{share_class_id}/roll")
def hedge_roll(share_class_id: str, user=U) -> Any:
    require(user, "payment.request")
    return T.roll_hedge(share_class_id, user)


@router.get("/treasury/liquidity")
def liquidity(fund: str | None = None, redemption_pct: float = 25.0, participation: float = 20.0, user=U) -> Any:
    return R.liquidity(_funds(user, fund), redemption_pct, participation)


# ---------------------------------------------------------------- risk & compliance

@router.get("/compliance")
def compliance(user=U) -> Any:
    funds = fund_filter(user)
    return {"results": [r for r in R.run_post_trade(record=False) if r["fund"] in funds], "rules": R.rules(),
            "breaches": R.breaches(), "restricted": R.restricted()}


@router.post("/compliance/run")
def compliance_run(user=U) -> Any:
    return R.run_post_trade(user, record=True)


@router.post("/compliance/rules")
def compliance_rule(body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "compliance.manage")
    return R.upsert_rule(body, user)


@router.post("/compliance/breaches/{breach_id}/action")
def breach_act(breach_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "waiver.request" if body.get("action") == "Request Waiver" else "compliance.manage")
    _entitled_row(user, "v2_compliance_breaches", "breach_id", breach_id, "Breach")
    return R.breach_action(breach_id, body["action"], body.get("note", ""), user)


@router.get("/risk/var")
def var(fund: str | None = None, user=U) -> Any:
    return R.var_report(_funds(user, fund))


@router.post("/risk/stress")
def stress(body: dict[str, Any] = Body(default={}), user=U) -> Any:
    return R.stress(_funds(user, body.get("fund")), body.get("custom"))


@router.get("/risk/sensitivities")
def sens(fund: str | None = None, user=U) -> Any:
    return R.sensitivities(_funds(user, fund))


@router.get("/risk/counterparty")
def cpty(user=U) -> Any:
    return R.counterparty_limits()


@router.get("/regulatory")
def regulatory(user=U) -> Any:
    return R.regulatory()


@router.get("/esg")
def esg(fund: str | None = None, user=U) -> Any:
    return R.esg(_funds(user, fund))


# ---------------------------------------------------------------- data platform

@router.get("/platform/bitemporal")
def bt(sec_id: str = "SEC-010", valid_date: str = "2026-11-27", known_at: str | None = None, user=U) -> Any:
    return D.bitemporal_price(sec_id, parse_date(valid_date), known_at)


@router.get("/platform/corrections")
def corrections(user=U) -> Any:
    return D.corrections()


@router.get("/platform/asof-diff")
def asof_diff(valid_date: str = "2026-11-25", known_a: str = "2026-11-20T00:00:00Z", known_b: str = "2026-12-01T23:59:00Z", user=U) -> Any:
    return D.asof_diff(parse_date(valid_date), known_a, known_b)


@router.get("/platform/connectors")
def connectors(user=U) -> Any:
    return D.connectors()


@router.post("/platform/connectors/{connector_id}/run")
def connector_run(connector_id: str, user=U) -> Any:
    require(user, "connector.run")
    return D.run_connector(connector_id, user)


@router.get("/platform/pricing")
def pricing(user=U) -> Any:
    return {"golden": D.golden_prices(), "challenges": D.challenges(), "waterfall": q("SELECT * FROM v2_price_waterfall ORDER BY asset_class, rank")}


@router.get("/platform/pricing/{sec_id}/history")
def px_hist(sec_id: str, user=U) -> Any:
    return D.price_history(sec_id)


@router.post("/platform/pricing/{sec_id}/override")
def px_override(sec_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    return D.request_override(sec_id, float(body["price"]), body.get("reason", ""), user)


@router.post("/platform/pricing/{sec_id}/challenge")
def px_challenge(sec_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    return D.raise_challenge(sec_id, body["source"], float(body["proposed"]), body.get("reason", ""), user)


@router.get("/platform/dq")
def dq(user=U) -> Any:
    return {"rules": D.dq_rules(), "contracts": D.data_contracts()}


@router.post("/platform/dq/rules")
def dq_save(body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "dq.manage")
    return D.save_dq_rule(body, user)


@router.post("/platform/dq/run")
def dq_run(user=U) -> Any:
    return D.run_dq(user)


@router.get("/platform/entities")
def entities(user=U) -> Any:
    return D.entities()


@router.get("/platform/exports")
def exports(user=U) -> Any:
    return {"datasets": D.EXPORTABLE, "exports": q("SELECT * FROM v2_exports ORDER BY created_at DESC"),
            "webhooks": q("SELECT * FROM v2_webhooks"), "deliveries": q("SELECT * FROM v2_webhook_deliveries ORDER BY delivered_at DESC LIMIT 40")}


@router.post("/platform/exports")
def export_new(body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "audit.export")
    return D.export_dataset(body["dataset"], body.get("format", "parquet"), user)


@router.get("/platform/exports/{export_id}/download")
def export_dl(export_id: str, user=U) -> FileResponse:
    require(user, "audit.export")
    p = D.export_path(export_id, user)
    return FileResponse(p, filename=p.name)


@router.post("/platform/webhooks/test")
def webhook_test(body: dict[str, Any] = Body(default={}), user=U) -> Any:
    W.dispatch(body.get("topic", "recon.break.escalated"), {"entity_type": "test", "entity_id": "TEST", "details": "Test event", "actor": user["name"]})
    return q("SELECT * FROM v2_webhook_deliveries ORDER BY delivered_at DESC LIMIT 5")


@router.get("/platform/lineage")
def lineage(user=U) -> Any:
    return D.lineage()


@router.get("/platform/lineage/impact")
def lineage_impact(node: str, user=U) -> Any:
    return D.impact(node)


@router.get("/platform/private-markets")
def pm(user=U) -> Any:
    return D.private_markets()


@router.post("/platform/private-markets/capital-call")
def pm_call(body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "nav.close")
    res = D.capital_call(float(body["pct"]), body.get("purpose", ""), parse_date(body.get("due")) if body.get("due") else None, user)
    A.bump()
    return res


# ---------------------------------------------------------------- AI

@router.post("/ai/copilot")
def copilot(body: dict[str, Any] = Body(...), user=U) -> Any:
    return ai.copilot(body["question"], user)


@router.get("/ai/break-suggestions")
def break_suggestions(user=U) -> Any:
    return ai.suggestions()


@router.post("/ai/break-suggestions/{break_id}/accept")
def accept(break_id: str, user=U) -> Any:
    require(user, "recon.act")
    return ai.accept_suggestion(break_id, user)


@router.get("/ai/audit")
def ai_audit(user=U) -> Any:
    return ai.ai_audit(None if "audit.export" in user["permissions"] else user["user_id"])


@router.get("/ai/documents")
def docs(user=U) -> Any:
    reviewer = "audit.export" in user["permissions"]
    visible = [d for d in ai.documents() if reviewer or d["uploaded_by"] == user["user_id"]
               or (d["status"] == "Pending Review" and ai.DOC_APPROVE_PERM.get(d["doc_type"]) in user["permissions"])]
    return {"documents": visible, "samples": {k: {"filename": v[0], "text": v[1]} for k, v in ai.SAMPLES.items()}}


@router.post("/ai/documents/extract")
def doc_extract(body: dict[str, Any] = Body(...), user=U) -> Any:
    require(user, "doc.extract")
    text = body.get("text") or ""
    if body.get("pdf_base64"):
        import base64
        import io

        from pypdf import PdfReader
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(base64.b64decode(body["pdf_base64"]))).pages)
    if not text.strip():
        raise HTTPException(400, "No text found in document")
    return ai.extract(body.get("filename", "document.txt"), text, user)


@router.post("/ai/documents/{doc_id}/approve")
def doc_approve(doc_id: str, body: dict[str, Any] = Body(...), user=U) -> Any:
    res = ai.approve_doc(doc_id, body.get("fields", {}), user)
    A.bump()
    return res


@router.post("/admin/reset")
def reset(user=U) -> Any:
    require(user, "demo.reset")
    import db as v1db

    from .seed import seed_v2
    with v1db._DB_LOCK:
        conn = v1db.get_conn()
        for t in ("recon_audit_log", "recon_breaks", "external_feeds", "positions", "treasury_agreements", "dq_rules", "securities"):
            conn.execute(f"DELETE FROM {t}")
        v1db._seed_all(conn)
        conn.execute("DELETE FROM v2_meta")
        seed_v2(conn)
    A.bump()
    audit(user["name"], "DEMO_RESET", "platform", "v2", {"at": now_iso()})
    return {"ok": True}


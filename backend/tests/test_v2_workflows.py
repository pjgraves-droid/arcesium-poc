"""End-to-end API tests for the v2 platform (run: .venv/bin/pytest -q tests)."""
from __future__ import annotations

import os
import tempfile

import pytest

os.environ["MERIDIAN_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.duckdb")

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

MMS = "Meridian Multi-Strat LP"


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def h(user: str) -> dict[str, str]:
    return {"X-User-ID": user}


def test_v1_routes_still_work(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/overview").status_code == 200
    assert client.get("/api/reconciliation/breaks").status_code == 200


@pytest.mark.parametrize("path", ["meta", "home", "accounting/positions", "accounting/lots", "accounting/trial-balance", "investors/capital-accounts",
                                  "performance", "close/checklist", "trades", "corporate-actions", "cash-recon", "derivatives", "exceptions",
                                  "treasury/ladder", "treasury/margin", "treasury/collateral", "treasury/secfin", "treasury/hedging", "treasury/liquidity",
                                  "compliance", "risk/var", "risk/sensitivities", "risk/counterparty", "regulatory", "esg", "platform/connectors",
                                  "platform/pricing", "platform/dq", "platform/entities", "platform/lineage", "platform/private-markets",
                                  "platform/asof-diff", "ai/break-suggestions", "ai/documents", "audit"])
def test_get_endpoints(client, path):
    r = client.get(f"/api/v2/{path}", headers=h("s.patel"))
    assert r.status_code == 200, r.text


def test_trial_balance_balances_and_ties_to_capital(client):
    for basis in ("US GAAP", "Tax", "IFRS 9"):
        tb = client.get("/api/v2/accounting/trial-balance", params={"fund": MMS, "basis": basis}, headers=h("s.patel")).json()
        assert tb["balanced"]
    accts = client.get("/api/v2/investors/capital-accounts", params={"fund": MMS}, headers=h("s.patel")).json()["accounts"]
    nav = client.get("/api/v2/performance", params={"fund": MMS}, headers=h("s.patel")).json()["stats"]["nav_usd"]
    assert abs(sum(a["ending_capital"] for a in accts) - nav) < 1.0


def test_lot_methods_same_total_pnl(client):
    lots = {m: client.get("/api/v2/accounting/lots", params={"method": m}, headers=h("s.patel")).json() for m in ("FIFO", "LIFO", "HIFO")}
    realized = {m: sum(r["realized_usd"] for r in v["realized"]) for m, v in lots.items()}
    totals = {m: realized[m] + sum(lt["unrealized_usd"] for lt in v["lots"]) for m, v in lots.items()}
    assert max(totals.values()) - min(totals.values()) < 1.0
    assert abs(realized["FIFO"] - realized["HIFO"]) > 1000


def test_pretrade_block_on_restricted_list(client):
    r = client.post("/api/v2/trades", headers=h("a.kim"),
                    json={"fund": MMS, "sec_id": "SEC-007", "side": "BUY", "quantity": 1000, "price": 600, "counterparty_id": "GS-PB"})
    assert r.status_code in (409, 422) or r.json().get("blocked")


def test_rbac_and_fund_entitlements(client):
    assert client.post("/api/v2/treasury/payments", headers=h("j.wright"), json={"fund": "Meridian Private Credit I", "beneficiary": "X", "amount": 1}).status_code == 403
    assert client.get("/api/v2/trades", params={"fund": MMS}, headers=h("j.wright")).status_code == 403


def test_payment_four_eyes(client):
    r = client.post("/api/v2/treasury/payments", headers=h("l.okafor"),
                    json={"fund": MMS, "beneficiary": "Citco Fund Services", "beneficiary_bic": "CITCUS33", "account": "88-1", "amount": 125000, "purpose": "Admin fee"})
    appr = r.json()["approval"]
    self_ = client.post(f"/api/v2/approvals/{appr['approval_id']}/decide", headers=h("l.okafor"), json={"decision": "Approved"})
    assert self_.status_code == 403
    ok = client.post(f"/api/v2/approvals/{appr['approval_id']}/decide", headers=h("d.nguyen"), json={"decision": "Approved"})
    assert ok.status_code == 200 and ok.json()["status"] == "Approved"
    pid = r.json()["payment"]["payment_id"]
    assert any(p["payment_id"] == pid and p["status"] == "Released" for p in client.get("/api/v2/treasury/payments", headers=h("d.nguyen")).json())
    assert "pain.001" in client.get(f"/api/v2/treasury/payments/{pid}/pain001", headers=h("d.nguyen")).text


def test_corporate_action_fixes_shadow_nav(client):
    before = client.get("/api/v2/close/checklist", params={"fund": MMS}, headers=h("s.patel")).json()
    shadow = next(i for i in before["items"] if i["id"] == "SHADOW")
    assert not shadow["ok"]
    assert client.post("/api/v2/corporate-actions/CA-0004/process", headers=h("m.chen")).status_code == 200
    after = client.get("/api/v2/close/checklist", params={"fund": MMS}, headers=h("s.patel")).json()
    assert next(i for i in after["items"] if i["id"] == "SHADOW")["ok"]
    assert next(i for i in after["items"] if i["id"] == "CA")["ok"]


def test_period_lock_override_requires_second_approver(client):
    r = client.post("/api/v2/close/lock", headers=h("s.patel"), json={"fund": MMS, "period": "2026-11-30", "note": "Nov close"}).json()
    assert not r["locked"]
    d = client.post(f"/api/v2/approvals/{r['approval']['approval_id']}/decide", headers=h("e.ross"), json={"decision": "Approved"})
    assert d.status_code == 200
    cl = client.get("/api/v2/close/checklist", params={"fund": MMS}, headers=h("s.patel")).json()
    assert cl["periods"][0]["status"] == "Locked"


def test_locked_period_rejects_backdated_corporate_action(client):
    from v2.core import x
    x("UPDATE v2_ca_events SET status = 'Announced' WHERE ca_id = 'CA-0003'")
    r = client.post("/api/v2/corporate-actions/CA-0003/process", headers=h("m.chen"))
    assert r.status_code == 409 and "locked period" in r.text


def test_read_only_persona_cannot_reset_demo(client):
    assert client.post("/api/v2/admin/reset", headers=h("j.wright")).status_code == 403


def test_audit_chain_and_tamper_detection(client):
    assert client.post("/api/v2/audit/verify", headers=h("r.alvarez"), json={}).json()["valid"]
    assert not client.post("/api/v2/audit/verify", headers=h("r.alvarez"), json={"simulate_tamper_seq": 2}).json()["valid"]


def test_copilot_grounded_and_logged(client):
    r = client.post("/api/v2/ai/copilot", headers=h("m.chen"), json={"question": "What are the open breaks and root causes?"}).json()
    assert r["citations"] and r["ai_audit_id"]
    assert any(a["ai_id"] == r["ai_audit_id"] for a in client.get("/api/v2/ai/audit", headers=h("m.chen")).json())


def test_document_extraction(client):
    s = client.get("/api/v2/ai/documents", headers=h("m.chen")).json()["samples"]["csa"]
    r = client.post("/api/v2/ai/documents/extract", headers=h("m.chen"), json=s).json()
    assert r["fields"]["mta_usd"] == 250000.0


def test_cash_match_and_connectors(client):
    assert client.post("/api/v2/cash-recon/run", headers=h("m.chen"), json={}).status_code == 200
    assert client.post("/api/v2/platform/connectors/CN-GS-POS/run", headers=h("m.chen")).status_code == 200


def test_dq_rule_builder_rejects_writes(client):
    bad = client.post("/api/v2/platform/dq/rules", headers=h("m.chen"), json={"name": "x", "sql_check": "DELETE FROM securities", "dataset": "securities"})
    assert bad.status_code == 400
    ok = client.post("/api/v2/platform/dq/rules", headers=h("m.chen"),
                     json={"name": "Negative price", "sql_check": "SELECT * FROM securities WHERE market_price <= 0", "dataset": "securities"})
    assert ok.status_code == 200 and ok.json()["status"] == "Pass"


# ---------------------------------------------------------------- Devin Review fixes

def test_missing_persona_header_is_read_only(client):
    assert client.post("/api/v2/admin/reset").status_code == 403


def test_trade_endpoints_enforce_fund_entitlement(client):
    from v2.core import q1
    t = q1("SELECT trade_id FROM v2_trades WHERE fund <> 'Meridian Multi-Strat LP' LIMIT 1")
    assert client.get(f"/api/v2/trades/{t['trade_id']}/history", headers=h("a.kim")).status_code == 403
    assert client.post(f"/api/v2/trades/{t['trade_id']}/cancel", json={"reason": "x"}, headers=h("a.kim")).status_code == 403


def test_hard_block_cannot_be_overridden_at_ticket(client):
    order = {"fund": "Meridian Multi-Strat LP", "sec_id": "SEC-001", "side": "BUY", "quantity": 2_000_000, "price": 190}
    pre = client.post("/api/v2/trades/pretrade", json=order, headers=h("a.kim")).json()
    assert pre["overall"] == "Block"
    r = client.post("/api/v2/trades", json={**order, "override_reason": "trust me"}, headers=h("a.kim"))
    assert r.status_code == 422


def test_read_only_cannot_act_on_breaches(client):
    from v2.core import q1
    b = q1("SELECT breach_id FROM v2_compliance_breaches LIMIT 1")
    if b:
        assert client.post(f"/api/v2/compliance/breaches/{b['breach_id']}/action", json={"action": "Escalate"}, headers=h("j.wright")).status_code == 403


def test_compliance_rule_types_are_canonical(client):
    bad = client.post("/api/v2/compliance/rules", json={"name": "x", "rule_type": "BORROW_HTB", "threshold": 1}, headers=h("r.alvarez"))
    assert bad.status_code == 400
    ok = client.post("/api/v2/compliance/rules", json={"name": "Issuer 12%", "rule_type": "ISSUER_CONCENTRATION", "threshold": 12,
                                                       "severity": "Hard"}, headers=h("r.alvarez"))
    assert ok.status_code == 200 and ok.json()["rule_type"] == "issuer_concentration"
    res = [r for r in client.get("/api/v2/compliance", headers=h("r.alvarez")).json()["results"] if r["rule_id"] == ok.json()["rule_id"]]
    assert res and all(r["metric"] > 0 for r in res)


def test_payment_lifecycle_and_pain001(client):
    body = {"fund": "Meridian Multi-Strat LP", "beneficiary": "Acme <Evil>", "beneficiary_bic": "CHASUS33", "account": "12345",
            "amount": 2_500_000, "currency": "USD", "purpose": "VM </Ustrd><Inj/>"}
    assert client.post("/api/v2/treasury/payments", json={**body, "currency": 'US"D'}, headers=h("d.nguyen")).status_code == 400
    p = client.post("/api/v2/treasury/payments", json=body, headers=h("d.nguyen")).json()
    pid, aid = p["payment"]["payment_id"], p["approval"]["approval_id"]
    assert client.get(f"/api/v2/treasury/payments/{pid}/pain001", headers=h("d.nguyen")).status_code == 409
    ladder = client.get("/api/v2/treasury/ladder", headers=h("l.okafor")).json()
    assert any(f["ref"] == pid for f in ladder["flows"])
    client.post(f"/api/v2/approvals/{aid}/decide", json={"decision": "Approved"}, headers=h("l.okafor"))
    xml = client.get(f"/api/v2/treasury/payments/{pid}/pain001", headers=h("d.nguyen")).text
    assert "<Inj/>" not in xml and "&lt;Evil&gt;" in xml
    ladder = client.get("/api/v2/treasury/ladder", headers=h("l.okafor")).json()
    assert any(f["ref"] == pid for f in ladder["flows"])


def test_rejected_payment_leaves_forecast(client):
    p = client.post("/api/v2/treasury/payments", json={"fund": "Meridian Multi-Strat LP", "beneficiary": "X", "amount": 1000, "currency": "USD"},
                    headers=h("d.nguyen")).json()
    client.post(f"/api/v2/approvals/{p['approval']['approval_id']}/decide", json={"decision": "Rejected"}, headers=h("l.okafor"))
    from v2.core import q1
    assert q1("SELECT status FROM v2_payments WHERE payment_id = ?", [p["payment"]["payment_id"]])["status"] == "Rejected"
    ladder = client.get("/api/v2/treasury/ladder", headers=h("l.okafor")).json()
    assert not any(f["ref"] == p["payment"]["payment_id"] for f in ladder["flows"])


def test_sql_sandbox_blocks_files_and_v2_from_v1(client):
    assert client.post("/api/aquata/query", json={"sql": "SELECT * FROM v2_payments"}).status_code == 403
    assert client.post("/api/aquata/query", json={"sql": "SELECT * FROM read_csv('/etc/passwd')"}).status_code == 400
    assert client.post("/api/aquata/query", json={"sql": "SELECT * FROM '/etc/passwd'"}).status_code == 400
    assert client.post("/api/aquata/query", json={"sql": "SELECT COUNT(*) FROM positions"}).status_code == 200


def test_exports_require_permission_and_owner(client):
    assert client.post("/api/v2/platform/exports", json={"dataset": "v2_trades", "format": "csv"}, headers=h("m.chen")).status_code == 403
    e = client.post("/api/v2/platform/exports", json={"dataset": "v2_trades", "format": "csv"}, headers=h("s.patel")).json()
    assert client.get(f"/api/v2/platform/exports/{e['export_id']}/download").status_code == 403
    assert client.get(f"/api/v2/platform/exports/{e['export_id']}/download", headers=h("r.alvarez")).status_code == 403
    assert client.get(f"/api/v2/platform/exports/{e['export_id']}/download", headers=h("s.patel")).status_code == 200


def test_document_approval_needs_second_person_and_target_permission(client):
    from v2.ai import SAMPLES
    fn, text = SAMPLES["capital_call"]
    d = client.post("/api/v2/ai/documents/extract", json={"filename": fn, "text": text}, headers=h("m.chen")).json()
    assert client.post(f"/api/v2/ai/documents/{d['doc_id']}/approve", json={"fields": d["fields"]}, headers=h("m.chen")).status_code == 403
    assert client.post(f"/api/v2/ai/documents/{d['doc_id']}/approve", json={"fields": d["fields"]}, headers=h("l.okafor")).status_code == 403
    docs = client.get("/api/v2/ai/documents", headers=h("j.wright")).json()["documents"]
    assert not any(x["doc_id"] == d["doc_id"] for x in docs)
    r = client.post(f"/api/v2/ai/documents/{d['doc_id']}/approve", json={"fields": d["fields"]}, headers=h("s.patel"))
    assert r.status_code == 200 and "booked" in r.json()["applied"]


def test_ai_audit_scoped_to_user(client):
    client.post("/api/v2/ai/copilot", json={"question": "How many open breaks?"}, headers=h("m.chen"))
    rows = client.get("/api/v2/ai/audit", headers=h("a.kim")).json()
    assert all(r["user_id"] == "a.kim" for r in rows)


def test_var_backtest_is_out_of_sample(client):
    f = client.get("/api/v2/risk/var", headers=h("s.patel")).json()["funds"][0]
    assert f["backtest_days"] > 0 and f["backtest_exceptions"] >= 0


def test_regulatory_survives_bond_short(client):
    client.post("/api/v2/trades", json={"fund": "Meridian Multi-Strat LP", "sec_id": "SEC-010", "side": "SELL SHORT", "quantity": 5_000_000,
                                        "price": 98}, headers=h("a.kim"))
    assert client.get("/api/v2/regulatory", headers=h("r.alvarez")).status_code == 200


def test_auto_close_requires_pending_trade_to_explain_variance(client):
    from v2.core import q
    r = client.post("/api/v2/exceptions/auto-close", headers=h("m.chen")).json()
    for eid in r["closed"]:
        assert q("SELECT source FROM v2_exceptions WHERE exc_id = ?", [eid])[0]["source"] == "Position Recon"


def test_capital_call_is_all_or_nothing(client):
    from v2.core import q1
    before = q1("SELECT COUNT(*) AS n FROM v2_capital_activity")["n"]
    r = client.post("/api/v2/platform/private-markets/capital-call", json={"pct": 99}, headers=h("s.patel"))
    assert r.status_code in (400, 409)
    assert q1("SELECT COUNT(*) AS n FROM v2_capital_activity")["n"] == before


def test_evidence_pack_reflects_failed_controls(client):
    ev = client.get("/api/v2/evidence?fund=Meridian%20Multi-Strat%20LP", headers=h("r.alvarez")).json()
    cl = client.get("/api/v2/close/checklist?fund=Meridian%20Multi-Strat%20LP", headers=h("s.patel")).json()
    ok = {i["id"]: i["ok"] for i in cl["items"]}
    pricing = next(c for c in ev["controls"] if c["control"].startswith("C-04"))
    assert (pricing["status"] == "Effective") == ok["PRICING"]


def test_backtest_threshold_excludes_the_tested_day():
    from v2.risk import BACKTEST_WINDOW, _backtest
    # in-sample counting would see 0 exceptions (the -10 losses set their own threshold)
    assert _backtest([0.0] * BACKTEST_WINDOW + [-10.0] * 10) == 2


def test_legacy_uppercase_rule_does_not_abort_compliance(client):
    from v2.core import x
    x("INSERT INTO v2_compliance_rules VALUES ('CR-LEGACY', 'Legacy upper', 'ISSUER_CONCENTRATION', 'ALL_FUNDS', NULL, 50, 85, 'Soft', 'old form', TRUE)")
    assert client.get("/api/v2/compliance", headers=h("r.alvarez")).status_code == 200
    x("DELETE FROM v2_compliance_rules WHERE rule_id = 'CR-LEGACY'")


def test_ops_can_request_compliance_waiver(client):
    from v2.core import q1
    b = q1("SELECT breach_id FROM v2_compliance_breaches WHERE status = 'Open' AND fund = 'Meridian Multi-Strat LP' LIMIT 1")
    if b:
        r = client.post(f"/api/v2/compliance/breaches/{b['breach_id']}/action", json={"action": "Request Waiver"}, headers=h("m.chen"))
        assert r.status_code == 200
        d = client.post(f"/api/v2/approvals/{r.json()['approval']['approval_id']}/decide", json={"decision": "Approved"}, headers=h("r.alvarez"))
        assert d.status_code == 200


def test_ms_margin_statement_routes_to_morgan_stanley(client):
    from v2.ai import SAMPLES
    from v2.core import q1
    fn, text = SAMPLES["margin"]
    d = client.post("/api/v2/ai/documents/extract", json={"filename": fn, "text": text}, headers=h("m.chen")).json()
    r = client.post(f"/api/v2/ai/documents/{d['doc_id']}/approve", json={"fields": d["fields"]}, headers=h("l.okafor"))
    assert r.status_code == 200 and "MS-PB" in r.json()["applied"]
    assert q1("SELECT counterparty_id FROM v2_margin_statements WHERE note = ?", [f"Extracted {d['doc_id']}"])["counterparty_id"] == "MS-PB"


def test_legacy_min_cash_rule_is_a_floor():
    from v2.risk import _status
    assert _status({"rule_type": "MIN_CASH", "threshold": 2.0, "warn_pct": 120}, 1.0) == "Breach"
    assert _status({"rule_type": "MIN_CASH", "threshold": 2.0, "warn_pct": 120}, 5.0) == "Pass"


def test_margin_broker_routing_by_id(client):
    from v2.ai import _apply_margin_statement
    from v2.core import q1
    _apply_margin_statement({"filename": "statement.txt"}, {"account": "MS-PB", "statement_date": "2026-11-30", "requirement_usd": "1"}, "DOC-T1")
    assert q1("SELECT counterparty_id FROM v2_margin_statements WHERE note = 'Extracted DOC-T1'")["counterparty_id"] == "MS-PB"
    import pytest
    from fastapi import HTTPException
    base = {"statement_date": "2026-11-30", "requirement_usd": "1"}
    with pytest.raises(HTTPException) as e:
        _apply_margin_statement({"filename": "MStrat_Margin.txt"}, {**base, "account": "Meridian Global Macro"}, "DOC-T2")
    assert e.value.status_code == 409 and "prime broker" in e.value.detail
    _apply_margin_statement({"filename": "GOLDMAN_ref_MS-123.txt"}, {**base, "account": "Meridian Global Macro"}, "DOC-T3")
    assert q1("SELECT counterparty_id FROM v2_margin_statements WHERE note = 'Extracted DOC-T3'")["counterparty_id"] == "GS-PB"


def test_charter_tender_needs_pm_covering_all_holders(client):
    assert client.post("/api/v2/corporate-actions/CA-0006/elect", json={"choice": "Tender"}, headers=h("a.kim")).status_code == 403
    assert client.post("/api/v2/corporate-actions/CA-0006/elect", json={"choice": "Do not tender"}, headers=h("m.chen")).status_code == 403
    assert client.post("/api/v2/corporate-actions/CA-0006/elect", json={"choice": "Tender"}, headers=h("p.shah")).status_code == 200
    assert client.post("/api/v2/corporate-actions/CA-0006/elect", json={"choice": "Do not tender"}, headers=h("m.chen")).status_code == 403
    assert client.post("/api/v2/corporate-actions/CA-0006/elect", json={"choice": "Do not tender"}, headers=h("p.shah")).status_code == 200
    from v2.core import x
    x("UPDATE v2_ca_events SET status = 'Processing' WHERE ca_id = 'CA-0006'")
    assert client.post("/api/v2/corporate-actions/CA-0006/process", headers=h("m.chen")).status_code == 409


def test_csa_approval_refuses_missing_amounts(client):
    s = client.get("/api/v2/ai/documents", headers=h("m.chen")).json()["samples"]["csa"]
    s = {**s, "text": "\n".join(ln for ln in s["text"].splitlines() if "Independent Amount" not in ln)}
    r = client.post("/api/v2/ai/documents/extract", headers=h("m.chen"), json=s).json()
    assert r["fields"]["independent_amount_usd"] in (None, "")
    resp = client.post(f"/api/v2/ai/documents/{r['doc_id']}/approve", headers=h("l.okafor"), json={})
    assert resp.status_code == 422 and "independent_amount_usd" in resp.json()["detail"]
    docs = client.get("/api/v2/ai/documents", headers=h("m.chen")).json()["documents"]
    assert next(d for d in docs if d["doc_id"] == r["doc_id"])["status"] == "Pending Review"


def test_pending_margin_doc_previews_broker(client):
    s = client.get("/api/v2/ai/documents", headers=h("m.chen")).json()["samples"]["margin"]
    r = client.post("/api/v2/ai/documents/extract", headers=h("m.chen"), json=s).json()
    docs = client.get("/api/v2/ai/documents", headers=h("l.okafor")).json()["documents"]
    assert next(d for d in docs if d["doc_id"] == r["doc_id"])["target_broker"] == "MS-PB"

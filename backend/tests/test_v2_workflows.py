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

"""Shared primitives for the v2 platform: calendar, query helpers, identity, approvals, audit chain."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from fastapi import Header, HTTPException

from db import _DB_LOCK, get_conn

AS_OF = date(2026, 12, 1)
HISTORY_START = date(2025, 12, 1)
INCEPTION = date(2026, 1, 2)

FUNDS = ["Meridian Multi-Strat LP", "Meridian Global Macro", "Meridian Private Credit I"]
FUND_CODES = {"Meridian Multi-Strat LP": "MMS", "Meridian Global Macro": "MGM", "Meridian Private Credit I": "MPC"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_bday(d: date) -> bool:
    return d.weekday() < 5


def add_bdays(d: date, n: int) -> date:
    step = 1 if n >= 0 else -1
    remaining = abs(n)
    cur = d
    while remaining:
        cur += timedelta(days=step)
        if is_bday(cur):
            remaining -= 1
    return cur


def bdays_between(start: date, end: date) -> list[date]:
    out = []
    cur = start
    while cur <= end:
        if is_bday(cur):
            out.append(cur)
        cur += timedelta(days=1)
    return out


def parse_date(value: str | None, default: date = AS_OF) -> date:
    if not value:
        return default
    try:
        d = date.fromisoformat(value[:10])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date: {value}") from exc
    return min(max(d, HISTORY_START), AS_OF)


def q(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    with _DB_LOCK:
        cur = get_conn().execute(sql, params or [])
        if cur.description is None:
            return []
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def q1(sql: str, params: list[Any] | None = None) -> dict[str, Any] | None:
    rows = q(sql, params)
    return rows[0] if rows else None


def x(sql: str, params: list[Any] | None = None) -> None:
    with _DB_LOCK:
        get_conn().execute(sql, params or [])


def xmany(sql: str, rows: list[Any]) -> None:
    if not rows:
        return
    with _DB_LOCK:
        get_conn().executemany(sql, rows)


def next_id(table: str, col: str, prefix: str, width: int = 4) -> str:
    row = q1(f"SELECT {col} AS v FROM {table} WHERE {col} LIKE ? ORDER BY {col} DESC LIMIT 1", [f"{prefix}%"])
    n = int(row["v"][len(prefix):]) + 1 if row else 1
    return f"{prefix}{n:0{width}d}"


def rnd(v: float, d: int = 2) -> float:
    return round(float(v), d)


# ---------------------------------------------------------------- identity / RBAC

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "Ops Analyst": {"view", "demo.reset", "trade.amend", "recon.act", "ca.process", "exceptions.act", "connector.run", "dq.manage",
                    "waiver.request", "price.override.request", "doc.extract"},
    "Fund Controller": {"view", "demo.reset", "trade.amend", "recon.act", "ca.process", "exceptions.act", "nav.close", "nav.lock.approve",
                        "waiver.approve", "price.override.approve", "accounting.post", "investor.view", "dq.manage",
                        "connector.run", "doc.extract", "waiver.request", "price.override.request", "audit.export"},
    "Treasury": {"view", "demo.reset", "payment.request", "payment.approve", "margin.act", "collateral.act", "sweep.request",
                 "exceptions.act", "doc.extract"},
    "Compliance Officer": {"view", "demo.reset", "compliance.manage", "compliance.waive", "audit.export", "exceptions.act"},
    "Portfolio Manager": {"view", "demo.reset", "trade.book", "trade.amend", "locate.request"},
    "Investor Relations (Read-only)": {"view", "investor.view"},
}

USERS: list[dict[str, Any]] = [
    {"user_id": "m.chen", "name": "Maya Chen", "title": "Middle Office Lead", "role": "Ops Analyst", "funds": FUNDS},
    {"user_id": "s.patel", "name": "Sanjay Patel", "title": "Fund Controller", "role": "Fund Controller", "funds": FUNDS},
    {"user_id": "e.ross", "name": "Emma Ross", "title": "Head of Fund Accounting", "role": "Fund Controller", "funds": FUNDS},
    {"user_id": "l.okafor", "name": "Lena Okafor", "title": "Head of Treasury", "role": "Treasury", "funds": FUNDS},
    {"user_id": "d.nguyen", "name": "David Nguyen", "title": "Treasury Analyst", "role": "Treasury", "funds": FUNDS},
    {"user_id": "r.alvarez", "name": "Rosa Alvarez", "title": "Chief Compliance Officer", "role": "Compliance Officer", "funds": FUNDS},
    {"user_id": "a.kim", "name": "Alex Kim", "title": "Portfolio Manager, Multi-Strat", "role": "Portfolio Manager",
     "funds": ["Meridian Multi-Strat LP"]},
    {"user_id": "p.shah", "name": "Priya Shah", "title": "Chief Investment Officer", "role": "Portfolio Manager", "funds": FUNDS},
    {"user_id": "j.wright", "name": "James Wright", "title": "Investor Relations", "role": "Investor Relations (Read-only)",
     "funds": ["Meridian Private Credit I"]},
]
USER_MAP = {u["user_id"]: u for u in USERS}


def current_user(x_user_id: str | None = Header(default=None)) -> dict[str, Any]:
    uid = x_user_id or "j.wright"  # demo personas, not authentication: no header → least-privileged read-only persona
    user = USER_MAP.get(uid)
    if not user:
        raise HTTPException(status_code=401, detail=f"Unknown user '{uid}'")
    return {**user, "permissions": sorted(ROLE_PERMISSIONS[user["role"]])}


def require(user: dict[str, Any], perm: str) -> None:
    if perm not in ROLE_PERMISSIONS[user["role"]]:
        raise HTTPException(
            status_code=403,
            detail=f"{user['name']} ({user['role']}) lacks entitlement '{perm}'",
        )


def fund_filter(user: dict[str, Any], funds: list[str] | None = None) -> list[str]:
    allowed = [f for f in FUNDS if f in user["funds"]]
    if funds:
        allowed = [f for f in allowed if f in funds]
    return allowed


# ---------------------------------------------------------------- tamper-evident audit chain

def _hash(prev: str, payload: str) -> str:
    return hashlib.sha256(f"{prev}|{payload}".encode()).hexdigest()


def audit(actor: str, action: str, entity_type: str, entity_id: str, details: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(details, dict):
        details = json.dumps(details, sort_keys=True, default=str)
    with _DB_LOCK:
        conn = get_conn()
        row = conn.execute("SELECT seq, hash FROM v2_audit_chain ORDER BY seq DESC LIMIT 1").fetchone()
        seq = (row[0] + 1) if row else 1
        prev = row[1] if row else "GENESIS"
        ts = now_iso()
        payload = f"{seq}|{ts}|{actor}|{action}|{entity_type}|{entity_id}|{details}"
        h = _hash(prev, payload)
        conn.execute(
            "INSERT INTO v2_audit_chain VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [seq, ts, actor, action, entity_type, entity_id, details, prev, h],
        )
    _emit_event(action, entity_type, entity_id, details, actor)
    return {"seq": seq, "hash": h}


def verify_chain(tamper_seq: int | None = None) -> dict[str, Any]:
    rows = q("SELECT * FROM v2_audit_chain ORDER BY seq")
    prev = "GENESIS"
    for r in rows:
        details = r["details"] + (" [tampered]" if tamper_seq == r["seq"] else "")
        payload = f"{r['seq']}|{r['ts']}|{r['actor']}|{r['action']}|{r['entity_type']}|{r['entity_id']}|{details}"
        expected = _hash(prev, payload)
        if r["prev_hash"] != prev or r["hash"] != expected:
            return {"valid": False, "records": len(rows), "broken_at_seq": r["seq"],
                    "message": f"Hash mismatch at record #{r['seq']}: content no longer matches its sealed hash."}
        prev = r["hash"]
    return {"valid": True, "records": len(rows), "head_hash": prev, "broken_at_seq": None,
            "message": f"All {len(rows)} audit records verified; chain head {prev[:16]}…"}


# ---------------------------------------------------------------- event bus -> webhooks

WEBHOOK_EVENTS = {
    "BREAK_ESCALATED": "recon.break.escalated",
    "PERIOD_LOCKED": "nav.period.locked",
    "COMPLIANCE_BREACH": "compliance.breach.detected",
    "PAYMENT_RELEASED": "treasury.payment.released",
    "APPROVAL_DECIDED": "governance.approval.decided",
    "EXCEPTION_ESCALATED": "workflow.exception.escalated",
    "MARGIN_CALL_DISPUTED": "treasury.margin.disputed",
}

_event_hook: Callable[[str, dict[str, Any]], None] | None = None


def set_event_hook(fn: Callable[[str, dict[str, Any]], None]) -> None:
    global _event_hook
    _event_hook = fn


def _emit_event(action: str, entity_type: str, entity_id: str, details: str, actor: str) -> None:
    topic = WEBHOOK_EVENTS.get(action)
    if topic and _event_hook:
        try:
            _event_hook(topic, {"entity_type": entity_type, "entity_id": entity_id, "details": details, "actor": actor})
        except Exception:
            pass


# ---------------------------------------------------------------- maker-checker approvals

APPROVAL_RULES: dict[str, dict[str, Any]] = {
    "BREAK_WAIVER": {"approve_perm": "waiver.approve", "label": "Reconciliation break waiver"},
    "PRICE_OVERRIDE": {"approve_perm": "price.override.approve", "label": "Golden price override"},
    "PAYMENT": {"approve_perm": "payment.approve", "label": "Outgoing payment"},
    "SWEEP": {"approve_perm": "payment.approve", "label": "MMF cash sweep"},
    "PERIOD_LOCK": {"approve_perm": "nav.lock.approve", "label": "NAV period lock (override)"},
    "COMPLIANCE_WAIVER": {"approve_perm": "compliance.waive", "label": "Compliance breach waiver"},
}

_approval_handlers: dict[str, Callable[[dict[str, Any], dict[str, Any]], str]] = {}
_rejection_handlers: dict[str, Callable[[dict[str, Any], dict[str, Any]], str]] = {}


def register_approval_handler(kind: str, fn: Callable[[dict[str, Any], dict[str, Any]], str],
                              on_reject: Callable[[dict[str, Any], dict[str, Any]], str] | None = None) -> None:
    _approval_handlers[kind] = fn
    if on_reject:
        _rejection_handlers[kind] = on_reject


_SQL_FILE_ACCESS = re.compile(
    r"\b(read_\w+|\w+_scan|glob|sniff_csv|query_table|getenv|duckdb_\w+|current_setting|pragma_\w+)\s*\("
    r"|\b(from|join)\s+'"
    r"|\b(https?|s3|gcs|az|hf)://",
    re.I,
)


_SQL_LITERAL = re.compile(r"'([^']*)'")
_SQL_PATHLIKE = re.compile(r"/|\\\\|\.(csv|tsv|parquet|json|ndjson|txt|duckdb|db|gz|xlsx?)", re.I)


def assert_sandboxed_sql(sql: str) -> None:
    """Analyst SQL may only read catalog tables: no file, URL or system-function access."""
    if len(sql) > 20_000:
        raise HTTPException(status_code=400, detail="Query too long (20,000 character limit)")
    if _SQL_FILE_ACCESS.search(sql) or any(_SQL_PATHLIKE.search(m) for m in _SQL_LITERAL.findall(sql)):
        raise HTTPException(status_code=400, detail="Only governed catalog tables can be queried (file, URL and system functions are blocked)")


def request_approval(kind: str, entity_id: str, summary: str, payload: dict[str, Any], user: dict[str, Any],
                     amount_usd: float | None = None) -> dict[str, Any]:
    aid = next_id("v2_approvals", "approval_id", "APR-", 5)
    x(
        "INSERT INTO v2_approvals VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', NULL, NULL, NULL, NULL)",
        [aid, kind, entity_id, summary, json.dumps(payload, default=str), amount_usd, user["user_id"], now_iso()],
    )
    audit(user["name"], "APPROVAL_REQUESTED", kind, entity_id, {"approval_id": aid, "summary": summary})
    return q1("SELECT * FROM v2_approvals WHERE approval_id = ?", [aid]) or {}


def decide_approval(approval_id: str, decision: str, comment: str, user: dict[str, Any]) -> dict[str, Any]:
    appr = q1("SELECT * FROM v2_approvals WHERE approval_id = ?", [approval_id])
    if not appr:
        raise HTTPException(status_code=404, detail="Approval not found")
    if appr["status"] != "Pending":
        raise HTTPException(status_code=409, detail=f"Approval already {appr['status']}")
    rule = APPROVAL_RULES[appr["kind"]]
    require(user, rule["approve_perm"])
    if appr["requested_by"] == user["user_id"]:
        raise HTTPException(status_code=403, detail="Four-eyes control: the requester cannot approve their own request")
    if not q("UPDATE v2_approvals SET status = 'Deciding' WHERE approval_id = ? AND status = 'Pending' RETURNING approval_id", [approval_id]):
        raise HTTPException(status_code=409, detail="Approval is already being decided")  # claim first so concurrent decisions cannot both apply
    outcome = ""
    handler = (_approval_handlers if decision == "Approved" else _rejection_handlers if decision == "Rejected" else {}).get(appr["kind"])
    try:
        if handler:
            outcome = handler(json.loads(appr["payload"]), user)
    except Exception:
        x("UPDATE v2_approvals SET status = 'Pending' WHERE approval_id = ?", [approval_id])
        raise
    x(
        "UPDATE v2_approvals SET status = ?, decided_by = ?, decided_at = ?, comment = ?, outcome = ? WHERE approval_id = ?",
        [decision, user["user_id"], now_iso(), comment, outcome, approval_id],
    )
    audit(user["name"], "APPROVAL_DECIDED", appr["kind"], appr["entity_id"],
          {"approval_id": approval_id, "decision": decision, "comment": comment, "outcome": outcome})
    return q1("SELECT * FROM v2_approvals WHERE approval_id = ?", [approval_id]) or {}

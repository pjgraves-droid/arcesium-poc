"""Unified exception workflow (SLAs, aging, escalation, auto-close) and event notifications / webhooks."""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from .core import audit, next_id, now_iso, q, q1, rnd, set_event_hook, x

NOW = datetime(2026, 12, 1, 13, 0, tzinfo=timezone.utc)
def SEVERITY(amt: float) -> str:  # noqa: N802
    return "High" if amt > 400_000 else ("Medium" if amt > 50_000 else "Low")  # noqa: E731


def _ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _clock() -> datetime:
    # Demo clock: business "now" pinned to AS_OF 13:00 UTC, advancing with wall time since process start.
    return NOW + timedelta(seconds=time.time() - _START)


_START = time.time()


def open_exception(category: str, source: str, title: str, fund: str | None, entity_ref: str, amount_usd: float,
                   user: dict[str, Any] | None, root_cause: str | None = None, created_at: str | None = None) -> dict[str, Any]:
    existing = q1("SELECT * FROM v2_exceptions WHERE entity_ref = ? AND status <> 'Resolved'", [entity_ref])
    if existing:
        return existing
    sla = q1("SELECT * FROM v2_sla_rules WHERE category = ?", [category]) or {"sla_hours": 24, "default_owner": "m.chen"}
    created = created_at or _clock().strftime("%Y-%m-%dT%H:%M:%SZ")
    due = (_ts(created) + timedelta(hours=sla["sla_hours"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    eid = next_id("v2_exceptions", "exc_id", "EXC-", 4)
    x("INSERT INTO v2_exceptions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
      [eid, category, source, title, fund, entity_ref, rnd(amount_usd), SEVERITY(amount_usd), "Open", sla["default_owner"],
       created, due, root_cause, 0, None, None, created])
    audit(user["name"] if user else "System", "EXCEPTION_OPENED", "exception", eid, {"category": category, "ref": entity_ref, "title": title})
    return q1("SELECT * FROM v2_exceptions WHERE exc_id = ?", [eid])


def sync_from_sources() -> None:
    """Mirror open v1 reconciliation breaks and open compliance breaches into the unified queue."""
    from . import ai
    for b in q("SELECT * FROM recon_breaks WHERE status IN ('Open', 'Escalated')"):
        pred = ai.classify_break(b)
        open_exception("Position Break", "Position Recon", f"{b['break_type']}: {b['counterparty_id']} {b['ticker']}", b["fund"],
                       b["break_id"], abs(b["variance_usd"] or 0), None, pred["root_cause"],
                       created_at=(b["detected_at"] or "")[:19] + "Z" if b["detected_at"] and "T" in b["detected_at"] else None)
    for c in q("SELECT * FROM v2_compliance_breaches WHERE status IN ('Open', 'Escalated')"):
        open_exception("Compliance", "Compliance Engine", f"{c['rule_id']} breach – {c['fund']}", c["fund"], c["breach_id"], 0.0, None, "Mandate limit")


def listing(funds: list[str], status: str | None = None, category: str | None = None) -> dict[str, Any]:
    sync_from_sources()
    where, params = ["(fund IS NULL OR fund IN (" + ",".join("?" * len(funds)) + "))"], list(funds)
    if status == "active":
        where.append("status <> 'Resolved'")
    elif status:
        where.append("status = ?")
        params.append(status)
    if category:
        where.append("category = ?")
        params.append(category)
    rows = q(f"SELECT * FROM v2_exceptions WHERE {' AND '.join(where)} ORDER BY created_at DESC", params)
    now = _clock()
    buckets = {"<4h": 0, "4–24h": 0, "1–3d": 0, "3–7d": 0, ">7d": 0}
    heat: dict[str, dict[str, int]] = {}
    breached = 0
    for r in rows:
        age = (now - _ts(r["created_at"])).total_seconds() / 3600
        r["age_hours"] = rnd(age, 1)
        due = _ts(r["sla_due"])
        r["sla_remaining_hours"] = rnd((due - now).total_seconds() / 3600, 1)
        active = r["status"] != "Resolved"
        r["sla_state"] = "Met" if not active else ("Breached" if now > due else ("At risk" if (due - now) < timedelta(hours=4) else "On track"))
        if not active:
            continue
        breached += r["sla_state"] == "Breached"
        b = "<4h" if age < 4 else "4–24h" if age < 24 else "1–3d" if age < 72 else "3–7d" if age < 168 else ">7d"
        buckets[b] += 1
        heat.setdefault(r["category"], {k: 0 for k in buckets})[b] += 1
    all_rows = q("SELECT category, root_cause, status FROM v2_exceptions")
    rc: dict[str, int] = {}
    for r in all_rows:
        if r["root_cause"]:
            rc[r["root_cause"]] = rc.get(r["root_cause"], 0) + 1
    resolved = [r for r in all_rows if r["status"] == "Resolved"]
    act_rows = [r for r in rows if r["status"] != "Resolved"]
    by_cat: dict[str, int] = {}
    for r in act_rows:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + 1
    return {"rows": rows, "aging": buckets, "heatmap": heat, "sla_breached": breached,
            "at_risk": sum(1 for r in act_rows if r["sla_state"] == "At risk"), "by_category": by_cat,
            "active": sum(1 for r in rows if r["status"] != "Resolved"),
            "root_causes": sorted(({"root_cause": k, "count": v} for k, v in rc.items()), key=lambda r: -r["count"]),
            "auto_closed": q1("SELECT COUNT(*) AS n FROM v2_exceptions WHERE auto_rule IS NOT NULL")["n"],
            "stp_rate_pct": rnd(len(resolved) / len(all_rows) * 100, 1) if all_rows else 0.0,
            "sla_rules": q("SELECT * FROM v2_sla_rules ORDER BY category")}


def act(exc_id: str, action: str, note: str, assignee: str | None, root_cause: str | None, user: dict[str, Any]) -> dict[str, Any]:
    e = q1("SELECT * FROM v2_exceptions WHERE exc_id = ?", [exc_id])
    if not e:
        raise HTTPException(404, "Exception not found")
    if action == "Assign":
        x("UPDATE v2_exceptions SET assignee = ?, status = 'In Progress', updated_at = ? WHERE exc_id = ?", [assignee, now_iso(), exc_id])
    elif action == "Escalate":
        x("UPDATE v2_exceptions SET status = 'Escalated', escalation_level = escalation_level + 1, updated_at = ? WHERE exc_id = ?", [now_iso(), exc_id])
        audit(user["name"], "EXCEPTION_ESCALATED", "exception", exc_id, {"title": e["title"], "note": note})
    elif action == "Resolve":
        x("UPDATE v2_exceptions SET status = 'Resolved', resolution = ?, root_cause = COALESCE(?, root_cause), updated_at = ? WHERE exc_id = ?",
          [note or "Resolved", root_cause, now_iso(), exc_id])
        if e["source"] == "Position Recon":
            x("UPDATE recon_breaks SET status = 'Resolved', resolution_note = ?, updated_at = ? WHERE break_id = ?",
              [note or "Resolved via exception queue", now_iso(), e["entity_ref"]])
    elif action == "Set Root Cause":
        x("UPDATE v2_exceptions SET root_cause = ?, updated_at = ? WHERE exc_id = ?", [root_cause, now_iso(), exc_id])
    else:
        raise HTTPException(400, "Unknown action")
    audit(user["name"], f"EXCEPTION_{action.upper().replace(' ', '_')}", "exception", exc_id,
          {"note": note, "assignee": assignee, "root_cause": root_cause})
    return q1("SELECT * FROM v2_exceptions WHERE exc_id = ?", [exc_id])


def auto_close(user: dict[str, Any]) -> dict[str, Any]:
    """Rule: quantity breaks explained by pending settlement close once the trade settles / is within T+1."""
    closed, skipped = [], []
    for e in q("SELECT * FROM v2_exceptions WHERE status <> 'Resolved' AND root_cause = 'Timing / Settlement'"):
        if not _pending_settlement_explains(e):
            skipped.append(e["exc_id"])
            continue
        x("UPDATE v2_exceptions SET status = 'Resolved', auto_rule = 'AUTO-01 Settlement timing (pending trade covers variance)', "
          "resolution = 'Auto-closed: variance fully explained by pending settlement', updated_at = ? WHERE exc_id = ?", [now_iso(), e["exc_id"]])
        if e["source"] == "Position Recon":
            x("UPDATE recon_breaks SET status = 'Resolved', resolution_note = 'Auto-closed (AUTO-01 settlement timing)', updated_at = ? "
              "WHERE break_id = ?", [now_iso(), e["entity_ref"]])
        closed.append(e["exc_id"])
    audit(user["name"], "AUTO_CLOSE_RUN", "exception", "AUTO-01", {"closed": closed, "left_open": skipped})
    return {"closed": closed, "left_open": skipped}


def _pending_settlement_explains(e: dict[str, Any]) -> bool:
    """Only position breaks whose quantity variance equals unsettled trade quantity qualify."""
    if e["source"] != "Position Recon":
        return False
    b = q1("SELECT * FROM recon_breaks WHERE break_id = ?", [e["entity_ref"]])
    if not b:
        return False
    variance = b["internal_qty"] - b["external_qty"]
    pending = q1("""SELECT COALESCE(SUM(CASE WHEN side IN ('BUY','BUY TO COVER') THEN quantity ELSE -quantity END), 0) AS n
        FROM v2_trades WHERE fund = ? AND sec_id = ? AND status = 'Active' AND settle_status = 'Pending'""", [b["fund"], b["sec_id"]])["n"]
    return abs(variance) > 1e-9 and abs(pending - variance) <= 1e-6  # same direction and size


# ---------------------------------------------------------------- webhooks / notifications

def dispatch(topic: str, payload: dict[str, Any]) -> None:
    for wh in q("SELECT * FROM v2_webhooks WHERE active"):
        events = wh["events"].split(",")
        if "*" not in events and topic not in events:
            continue
        body = {"topic": topic, "ts": now_iso(), "data": payload}
        t0 = time.time()
        status = 202
        if wh["url"].startswith("internal://"):
            x("INSERT INTO v2_webhook_inbox VALUES (?,?,?)", [now_iso(), topic, json.dumps(body, default=str)])
        elif wh["url"] == "env://SLACK_WEBHOOK_URL":
            url = os.environ.get("SLACK_WEBHOOK_URL")
            if not url:
                status = 0
            else:
                try:
                    req = urllib.request.Request(url, data=json.dumps({"text": f"*{topic}* – {payload.get('entity_id')}: {payload.get('details')[:300]}"}).encode(),
                                                 headers={"Content-Type": "application/json"})
                    status = urllib.request.urlopen(req, timeout=4).status
                except Exception:
                    status = 500
        did = next_id("v2_webhook_deliveries", "delivery_id", "DLV-", 5)
        x("INSERT INTO v2_webhook_deliveries VALUES (?,?,?,?,?,?,?)",
          [did, wh["webhook_id"], topic, json.dumps(body, default=str), status, now_iso(), int((time.time() - t0) * 1000)])


def install() -> None:
    set_event_hook(dispatch)


def notifications(limit: int = 30) -> list[dict[str, Any]]:
    rows = q(f"SELECT * FROM v2_webhook_inbox ORDER BY received_at DESC LIMIT {int(limit)}")
    for r in rows:
        r["payload"] = json.loads(r["payload"])
    return rows

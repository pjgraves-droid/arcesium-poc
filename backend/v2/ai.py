"""AI layer: break root-cause classifier, grounded tool-using Copilot with AI audit, document extraction."""
from __future__ import annotations

import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from typing import Any

from fastapi import HTTPException

from .core import AS_OF, assert_sandboxed_sql, audit, require, next_id, now_iso, q, q1, rnd, x

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5")
FIXES = {
    "Timing / Settlement": "Variance equals a pending trade; confirm settlement date and auto-close on T+1 (rule AUTO-01).",
    "Corporate Action": "Process the linked corporate action entitlement; cash will match the custodian payment.",
    "Stale / Vendor Pricing": "Raise a price challenge with the secondary vendor and apply the golden-price waterfall.",
    "Counterparty Mark Dispute": "Request counterparty mark breakdown; open margin dispute if outside CSA tolerance.",
    "FX Rate Source": "Align FX fixing source (WM/Reuters 4pm) between internal book and counterparty.",
    "Trade Booking Error": "Amend the trade in the blotter (maker) and have a second user review the amendment.",
    "Fee / Commission": "Book the fee difference from the broker commission statement.",
    "Static Data / SSI": "Correct the SSI / static mapping and re-instruct.",
}


def _features(b: dict[str, Any]) -> dict[str, str]:
    v = abs(b.get("variance_usd") or 0)
    bucket = "<50K" if v < 5e4 else "50K-250K" if v < 2.5e5 else "250K-1M" if v < 1e6 else ">1M"
    sec = q1("SELECT asset_class, currency FROM securities WHERE sec_id = ?", [b.get("sec_id")]) or {}
    has_ca = bool(q1("SELECT 1 AS y FROM v2_ca_events WHERE sec_id = ? AND status IN ('Pending','Announced','Processed') AND ex_date >= DATE '2026-11-15'", [b.get("sec_id")]))
    pending = bool(q1("SELECT 1 AS y FROM v2_trades WHERE sec_id = ? AND fund = ? AND settle_status = 'Pending' AND trade_date < ?", [b.get("sec_id"), b.get("fund"), AS_OF]))
    region = {"USD": "US", "EUR": "EU", "GBP": "EU", "AUD": "APAC"}.get(sec.get("currency"), "US")
    bt = b.get("break_type", "")
    btype = "Quantity Mismatch" if "Quantity" in bt else "Price Variance" if "Price" in bt else "Cash / Dividend Discrepancy" if "Cash" in bt else "Missing Counterparty Position"
    return {"break_type": btype, "asset_class": sec.get("asset_class", "Equities"), "variance_bucket": bucket,
            "counterparty_id": b.get("counterparty_id", ""), "has_ca": str(has_ca), "pending_settle": str(pending), "region": region}


def classify_break(b: dict[str, Any]) -> dict[str, Any]:
    hist = q("SELECT * FROM v2_break_history")
    feats = _features(b)
    prior = Counter(h["root_cause"] for h in hist)
    cond: dict[str, Counter] = defaultdict(Counter)
    for h in hist:
        for k in feats:
            cond[h["root_cause"]][(k, str(h[k]))] += 1
    scores = {}
    for c, n in prior.items():
        s = math.log(n / len(hist))
        for k, v in feats.items():
            s += math.log((cond[c][(k, v)] + 1) / (n + 4))
        scores[c] = s
    mx = max(scores.values())
    exp = {c: math.exp(s - mx) for c, s in scores.items()}
    tot = sum(exp.values())
    ranked = sorted(((c, e / tot) for c, e in exp.items()), key=lambda t: -t[1])
    top, p = ranked[0]
    why = [f"{k.replace('_', ' ')} = {v}" for k, v in feats.items() if cond[top][(k, v)] / max(prior[top], 1) > 0.6]
    return {"root_cause": top, "confidence": rnd(p * 100, 1), "alternatives": [{"root_cause": c, "p": rnd(pp * 100, 1)} for c, pp in ranked[1:3]],
            "features": feats, "evidence": why, "suggested_fix": FIXES.get(top, "Investigate with counterparty"),
            "model": f"Naive Bayes over {len(hist)} labelled historical breaks"}


def suggestions() -> list[dict[str, Any]]:
    out = []
    for b in q("SELECT * FROM recon_breaks WHERE status IN ('Open','Escalated') ORDER BY ABS(variance_usd) DESC"):
        out.append({"break_id": b["break_id"], "ticker": b["ticker"], "fund": b["fund"], "counterparty_id": b["counterparty_id"],
                    "break_type": b["break_type"], "variance_usd": b["variance_usd"], **classify_break(b)})
    return out


def accept_suggestion(break_id: str, user: dict[str, Any]) -> dict[str, Any]:
    b = q1("SELECT * FROM recon_breaks WHERE break_id = ?", [break_id])
    pred = classify_break(b)
    x("UPDATE recon_breaks SET suggested_reason = ?, updated_at = ? WHERE break_id = ?", [f"[AI {pred['confidence']}%] {pred['root_cause']}", now_iso(), break_id])
    x("UPDATE v2_exceptions SET root_cause = ?, updated_at = ? WHERE entity_ref = ?", [pred["root_cause"], now_iso(), break_id])
    log_ai(user, "break_root_cause", f"classify {break_id}", "naive-bayes", "deterministic", ["classify_break"], json.dumps(pred), 4)
    audit(user["name"], "AI_SUGGESTION_ACCEPTED", "recon_break", break_id, {"root_cause": pred["root_cause"], "confidence": pred["confidence"]})
    return pred


def log_ai(user, feature, prompt, model, mode, tools, answer, latency_ms, tin=0, tout=0) -> str:
    aid = next_id("v2_ai_audit", "ai_id", "AI-", 5)
    x("INSERT INTO v2_ai_audit VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
      [aid, now_iso(), user["user_id"], feature, prompt[:2000], model, mode, json.dumps(tools), answer[:4000], latency_ms, tin, tout])
    return aid


# ---------------------------------------------------------------- Copilot tools

READONLY = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|copy|pragma|install|load|export|call|set)\b", re.I)


def tool_sql(sql: str) -> dict[str, Any]:
    s = sql.strip().rstrip(";")
    if not re.match(r"^(select|with)\b", s, re.I) or READONLY.search(s) or ";" in s:
        return {"error": "Only single read-only SELECT statements are allowed"}
    try:
        assert_sandboxed_sql(s)
    except HTTPException as e:
        return {"error": e.detail}
    try:
        rows = q(f"SELECT * FROM ({s}) t LIMIT 50")
        return {"sql": s, "rows": [{k: (v if isinstance(v, (int, float, str, type(None))) else str(v)) for k, v in r.items()} for r in rows]}
    except Exception as e:  # noqa: BLE001
        return {"sql": s, "error": str(e)}


def _tools_impl(name: str, args: dict[str, Any], user: dict[str, Any]) -> Any:
    from . import accounting as A, risk as R, treasury as T, workflow as W
    funds = [f for f in user["funds"]]
    if name == "query_sql":
        return tool_sql(args.get("sql", ""))
    if name == "get_nav":
        return [R_ for R_ in [A.perf_stats(f) for f in funds]]
    if name == "get_breaks":
        return suggestions()
    if name == "get_compliance":
        return [r for r in R.run_post_trade(record=False) if r["status"] != "Pass"]
    if name == "get_cash_ladder":
        lad = T.cash_ladder(funds)
        return {k: lad[k] for k in ("opening_usd", "min_projected_usd", "sweepable_usd", "sweep_pickup_usd_pa", "ladder")}
    if name == "get_margin":
        return [{k: r[k] for k in ("counterparty_id", "replicated_usd", "reported_usd", "difference_usd", "statement_note", "collateral_posted_usd")} for r in T.margin_replication()]
    if name == "get_exceptions":
        lst = W.listing(funds, "active")
        return {"active": lst["active"], "sla_breached": lst["sla_breached"], "aging": lst["aging"], "top": lst["rows"][:8]}
    if name == "get_risk":
        v = R.var_report(funds)
        return [{k: f[k] for k in ("fund", "hist_var_99_usd", "var_99_pct_nav", "es_975_usd")} for f in v["funds"]]
    return {"error": f"unknown tool {name}"}


TOOL_SPECS = [
    {"name": "query_sql", "description": "Run a read-only DuckDB SELECT over the governed catalog (tables: securities, positions, recon_breaks, v2_trades, v2_ca_events, v2_capital_activity, v2_investors, v2_exceptions, v2_compliance_breaches, v2_cash_ledger, v2_bank_statement, v2_margin_calls, v2_payments, v2_price_history).",
     "input_schema": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}},
    {"name": "get_nav", "description": "NAV and performance (MTD/QTD/YTD, vol, Sharpe, IRR) per fund", "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_breaks", "description": "Open reconciliation breaks with AI root cause, confidence and suggested fix", "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_compliance", "description": "Compliance rules currently in Warning or Breach", "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_cash_ladder", "description": "Projected cash ladder T+0..T+10 and sweepable cash", "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_margin", "description": "Margin replication vs counterparty-reported requirement", "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_exceptions", "description": "Unified exception queue with SLA status and aging", "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_risk", "description": "Historical VaR 99% and expected shortfall by fund", "input_schema": {"type": "object", "properties": {}}},
]

ROUTES = [
    (r"break|recon|mismatch|root cause", ["get_breaks"]), (r"complian|breach|limit|restricted", ["get_compliance"]),
    (r"cash|ladder|sweep|liquidity", ["get_cash_ladder"]), (r"margin|collateral|call", ["get_margin"]),
    (r"exception|sla|queue|aging|overdue", ["get_exceptions"]), (r"var|risk|stress|shortfall", ["get_risk"]),
    (r"nav|perform|return|ytd|sharpe|irr", ["get_nav"]),
]


def _fmt_money(v: float) -> str:
    return f"${v / 1e6:,.2f}m" if abs(v) >= 1e6 else f"${v:,.0f}"


def _deterministic_answer(question: str, results: dict[str, Any]) -> tuple[str, list[str]]:
    lines, cites = [], []
    for name, res in results.items():
        if name == "get_breaks":
            lines.append(f"**{len(res)} open breaks**, ranked by variance:")
            for b in res[:5]:
                cites.append(b["break_id"])
                lines.append(f"- `{b['break_id']}` {b['ticker']} ({b['counterparty_id']}) {_fmt_money(b['variance_usd'] or 0)} → **{b['root_cause']}** "
                             f"({b['confidence']}%). Fix: {b['suggested_fix']}")
        elif name == "get_compliance":
            lines.append(f"**{len(res)} rules need attention:**")
            for r in res:
                cites.append(r["rule_id"])
                lines.append(f"- `{r['rule_id']}` {r['name']} – {r['fund']}: {r['metric']}{r['unit']} vs {r['threshold']}{r['unit']} → **{r['status']}** ({r['detail']})")
        elif name == "get_cash_ladder":
            lines.append(f"Opening cash {_fmt_money(res['opening_usd'])}; projected low {_fmt_money(res['min_projected_usd'])} over T+10. "
                         f"Sweepable above buffer: **{_fmt_money(res['sweepable_usd'])}** (≈{_fmt_money(res['sweep_pickup_usd_pa'])}/yr pickup in MMF).")
        elif name == "get_margin":
            for r in res:
                if r["difference_usd"]:
                    cites.append(r["counterparty_id"])
                    lines.append(f"- {r['counterparty_id']}: replicated {_fmt_money(r['replicated_usd'])} vs reported {_fmt_money(r['reported_usd'])} "
                                 f"(Δ {_fmt_money(r['difference_usd'])}) – {r['statement_note']}")
        elif name == "get_exceptions":
            lines.append(f"**{res['active']} active exceptions**, {res['sla_breached']} past SLA. Aging: " + ", ".join(f"{k}: {v}" for k, v in res["aging"].items()))
            for e in res["top"][:5]:
                cites.append(e["exc_id"])
                lines.append(f"- `{e['exc_id']}` {e['title']} – {e['status']}, owner {e['assignee']}")
        elif name == "get_risk":
            for f in res:
                lines.append(f"- {f['fund']}: 1-day 99% VaR {_fmt_money(f['hist_var_99_usd'])} ({f['var_99_pct_nav']}% NAV), ES {_fmt_money(f['es_975_usd'])}")
        elif name == "get_nav":
            for f in res:
                lines.append(f"- {f['fund']}: NAV {_fmt_money(f['nav_usd'])}, MTD {f['mtd_pct']}%, YTD {f['ytd_pct']}%, Sharpe {f['sharpe']}")
        elif name == "query_sql":
            lines.append(f"Query returned {len(res.get('rows', []))} rows.")
    return "\n".join(lines) or "I couldn't map that question to a platform tool. Try asking about breaks, compliance, cash, margin, exceptions, risk or NAV.", cites


def copilot(question: str, user: dict[str, Any]) -> dict[str, Any]:
    t0 = time.time()
    key = os.environ.get("ANTHROPIC_API_KEY")
    trace: list[dict[str, Any]] = []
    if key:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=key)
            msgs: list[dict[str, Any]] = [{"role": "user", "content": question}]
            system = ("You are the Meridian Ops Copilot inside an investment operations platform (as-of 2026-12-01). Always ground answers in tool results; "
                      "cite record IDs (break IDs, rule IDs, exception IDs) in backticks; be concise and use bullet points; never invent numbers. "
                      f"The user is {user['name']} ({user['role']}), entitled to funds: {', '.join(user['funds'])}.")
            tin = tout = 0
            for _ in range(5):
                resp = client.messages.create(model=MODEL, max_tokens=1200, system=system, tools=TOOL_SPECS, messages=msgs)
                tin += resp.usage.input_tokens
                tout += resp.usage.output_tokens
                if resp.stop_reason != "tool_use":
                    answer = "".join(b.text for b in resp.content if b.type == "text")
                    break
                msgs.append({"role": "assistant", "content": resp.content})
                results = []
                for b in resp.content:
                    if b.type == "tool_use":
                        out = _tools_impl(b.name, b.input, user)
                        trace.append({"tool": b.name, "input": b.input, "rows": len(out) if isinstance(out, list) else None,
                                      "sql": out.get("sql") if isinstance(out, dict) else None})
                        results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out, default=str)[:12000]})
                msgs.append({"role": "user", "content": results})
            else:
                answer = "Tool budget exhausted."
            cites = sorted(set(re.findall(r"`([A-Z]{2,4}-[\w-]+)`", answer)))
            lat = int((time.time() - t0) * 1000)
            aid = log_ai(user, "copilot", question, MODEL, "llm+tools", trace, answer, lat, tin, tout)
            return {"answer": answer, "mode": "Claude (tool use)", "model": MODEL, "tools": trace, "citations": cites, "ai_audit_id": aid, "latency_ms": lat}
        except Exception as e:  # noqa: BLE001
            trace.append({"tool": "llm", "error": str(e)[:200]})
    ql = question.lower()
    picked = [t for pat, ts in ROUTES if re.search(pat, ql) for t in ts] or ["get_exceptions", "get_compliance"]
    results = {}
    for t in dict.fromkeys(picked):
        results[t] = _tools_impl(t, {}, user)
        trace.append({"tool": t, "input": {}, "rows": len(results[t]) if isinstance(results[t], list) else None})
    m = re.search(r"```sql\s*(.+?)```|^sql:\s*(.+)$", question, re.S | re.I | re.M)
    if m:
        sql = (m.group(1) or m.group(2)).strip()
        results["query_sql"] = tool_sql(sql)
        trace.append({"tool": "query_sql", "input": {"sql": sql}, "sql": sql})
    answer, cites = _deterministic_answer(question, results)
    lat = int((time.time() - t0) * 1000)
    aid = log_ai(user, "copilot", question, "deterministic-router", "grounded tools (no LLM key)", trace, answer, lat)
    return {"answer": answer, "mode": "Grounded tool router (set ANTHROPIC_API_KEY for Claude)", "model": "deterministic", "tools": trace,
            "citations": cites, "ai_audit_id": aid, "latency_ms": lat}


def ai_audit(user_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    where, params = ("WHERE user_id = ?", [user_id]) if user_id else ("", [])
    rows = q(f"SELECT * FROM v2_ai_audit {where} ORDER BY ts DESC LIMIT {int(limit)}", params)
    for r in rows:
        r["tools"] = json.loads(r["tools"] or "[]")
    return rows


# ---------------------------------------------------------------- document extraction

SAMPLES = {
    "csa": ("CSA_GS_Meridian_2026.txt", "ISDA 2002 MASTER AGREEMENT – CREDIT SUPPORT ANNEX\nParty A: Goldman Sachs International\nParty B: Meridian Multi-Strat LP\n"
            "Threshold (Party B): USD 0\nMinimum Transfer Amount: USD 250,000\nIndependent Amount: USD 5,000,000\nValuation Agent: Party A\n"
            "Notification Time: 1:00 p.m. New York time\nEligible Collateral: (a) Cash in USD – 0% haircut; (b) US Treasuries – 2% haircut; "
            "(c) G10 sovereign debt – 4% haircut\nGoverning Law: New York"),
    "capital_call": ("Apex_Capital_Call_Notice_7.txt", "CAPITAL CALL NOTICE No. 7\nFund: Meridian Private Credit I\nInvestor: Coastal Superannuation Fund\n"
                     "Commitment: USD 30,000,000\nCall Amount: USD 3,000,000\nPercentage of Commitment: 10.0%\nDue Date: 15 December 2026\n"
                     "Purpose: Funding of Northstar Infrastructure delayed-draw term loan\nWire to: State Street Bank, ABA 011000028, Acct 110-77452"),
    "margin": ("MS_Margin_Statement_20261130.txt", "MORGAN STANLEY PRIME BROKERAGE – DAILY MARGIN STATEMENT\nAccount: Meridian Global Macro\n"
               "Statement Date: 30-Nov-2026\nHouse Requirement: USD 25,063,698.37\nCollateral Held: USD 48,800,000.00\nExcess / (Deficit): USD 23,736,301.63\n"
               "Add-ons: Short liquidity add-on BHP USD 180,000"),
    "confirm": ("Confirm_TRS_GS_0615.txt", "TRADE CONFIRMATION – TOTAL RETURN SWAP\nTrade Date: 15 June 2026\nCounterparty: Goldman Sachs International\n"
                "Notional: USD 24,000,000\nReference: Meridian Tech Basket\nFinancing Leg: SOFR + 65bp\nReset: Monthly\nMaturity: 15 June 2027"),
}

PATTERNS = {
    "csa": {"counterparty": r"Party A:\s*(.+)", "threshold_usd": r"Threshold[^:]*:\s*USD\s*([\d,]+)", "mta_usd": r"Minimum Transfer Amount:\s*USD\s*([\d,]+)",
            "independent_amount_usd": r"Independent Amount:\s*USD\s*([\d,]+)", "valuation_agent": r"Valuation Agent:\s*(.+)",
            "notification_time": r"Notification Time:\s*(.+)", "governing_law": r"Governing Law:\s*(.+)", "eligible_collateral": r"Eligible Collateral:\s*(.+)"},
    "capital_call": {"fund": r"Fund:\s*(.+)", "investor": r"Investor:\s*(.+)", "commitment_usd": r"Commitment:\s*USD\s*([\d,]+)",
                     "call_amount_usd": r"Call Amount:\s*USD\s*([\d,]+)", "pct_of_commitment": r"Percentage of Commitment:\s*([\d.]+)%",
                     "due_date": r"Due Date:\s*(.+)", "purpose": r"Purpose:\s*(.+)", "wire_instructions": r"Wire to:\s*(.+)"},
    "margin": {"account": r"Account:\s*(.+)", "statement_date": r"Statement Date:\s*(.+)", "requirement_usd": r"House Requirement:\s*USD\s*([\d,.]+)",
               "collateral_held_usd": r"Collateral Held:\s*USD\s*([\d,.]+)", "excess_usd": r"Excess / \(Deficit\):\s*USD\s*([\d,.]+)", "add_ons": r"Add-ons:\s*(.+)"},
    "confirm": {"trade_date": r"Trade Date:\s*(.+)", "counterparty": r"Counterparty:\s*(.+)", "notional_usd": r"Notional:\s*USD\s*([\d,]+)",
                "reference": r"Reference:\s*(.+)", "financing_leg": r"Financing Leg:\s*(.+)", "reset": r"Reset:\s*(.+)", "maturity": r"Maturity:\s*(.+)"},
}


def detect_type(text: str) -> str:
    t = text.upper()
    if "CREDIT SUPPORT" in t or "CSA" in t:
        return "csa"
    if "CAPITAL CALL" in t:
        return "capital_call"
    if "MARGIN STATEMENT" in t:
        return "margin"
    return "confirm"


def extract(filename: str, text: str, user: dict[str, Any]) -> dict[str, Any]:
    t0 = time.time()
    dtype = detect_type(text)
    fields: dict[str, Any] = {}
    mode = "Rules + pattern extraction"
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        try:
            import anthropic
            resp = anthropic.Anthropic(api_key=key).messages.create(
                model=MODEL, max_tokens=800,
                messages=[{"role": "user", "content": f"Extract these fields as a flat JSON object (numbers without commas, null if absent): "
                                                      f"{list(PATTERNS[dtype])}. Return ONLY JSON.\n\nDOCUMENT:\n{text[:12000]}"}])
            raw = "".join(b.text for b in resp.content if b.type == "text")
            fields = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
            mode = f"Claude ({MODEL})"
        except Exception:  # noqa: BLE001
            fields = {}
    if not fields:
        for k, pat in PATTERNS[dtype].items():
            m = re.search(pat, text, re.I)
            v = m.group(1).strip() if m else None
            if v and k.endswith(("_usd",)):
                v = float(v.replace(",", ""))
            elif v and k.startswith("pct"):
                v = float(v)
            fields[k] = v
    conf = {k: (96 if v not in (None, "") else 0) for k, v in fields.items()}
    did = next_id("v2_documents", "doc_id", "DOC-", 4)
    target = {"csa": "v2_csa_terms", "capital_call": "v2_capital_activity", "margin": "v2_margin_statements", "confirm": "v2_trades (confirm match)"}[dtype]
    x("INSERT INTO v2_documents VALUES (?,?,?,?,?,?,?,?,?)", [did, dtype, filename, user["user_id"], now_iso(), json.dumps(fields), "Pending Review", mode, target])
    lat = int((time.time() - t0) * 1000)
    log_ai(user, "doc_extraction", filename, MODEL if key else "pattern-extractor", mode, [], json.dumps(fields), lat)
    audit(user["name"], "DOC_EXTRACTED", "document", did, {"type": dtype, "fields": len(fields)})
    return {"doc_id": did, "doc_type": dtype, "fields": fields, "confidence": conf, "mode": mode, "target": target}


def approve_doc(doc_id: str, fields: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
    d = q1("SELECT * FROM v2_documents WHERE doc_id = ?", [doc_id])
    if not d:
        raise HTTPException(404, "Document not found")
    if d["status"] != "Pending Review":
        raise HTTPException(409, f"Document already {d['status']}")
    require(user, DOC_APPROVE_PERM[d["doc_type"]])
    if d["uploaded_by"] == user["user_id"]:
        raise HTTPException(403, "Four-eyes control: the person who extracted a document cannot approve it")
    fields = json.loads(d["extracted"] or "{}")  # approve exactly what was extracted and reviewed, never approver-supplied values
    if not q("UPDATE v2_documents SET status = 'Applying' WHERE doc_id = ? AND status = 'Pending Review' RETURNING doc_id", [doc_id]):
        raise HTTPException(409, "Document is already being approved")  # claim first so one upload is applied once
    try:
        applied = _apply_doc(d, fields, doc_id, user)
    except Exception:
        x("UPDATE v2_documents SET status = 'Pending Review' WHERE doc_id = ?", [doc_id])
        raise
    x("UPDATE v2_documents SET extracted = ?, status = 'Approved' WHERE doc_id = ?", [json.dumps(fields), doc_id])
    audit(user["name"], "DOC_APPROVED", "document", doc_id, {"applied": applied})
    return {"doc_id": doc_id, "applied": applied}


def _apply_doc(d: dict[str, Any], fields: dict[str, Any], doc_id: str, user: dict[str, Any]) -> str:
    if d["doc_type"] == "csa":
        cp = "GS-PB" if "Goldman" in (fields.get("counterparty") or "") else "MS-PB"
        missing = [k for k in ("threshold_usd", "mta_usd", "independent_amount_usd") if fields.get(k) in (None, "")]
        if missing:
            raise HTTPException(422, f"CSA terms not extracted: {', '.join(missing)} – re-extract rather than default to zero")
        x("UPDATE v2_csa_terms SET threshold_usd = ?, mta_usd = ?, independent_amount_usd = ?, notification_time = ?, source = ? WHERE counterparty_id = ?",
          [float(fields.get("threshold_usd") or 0), float(fields.get("mta_usd") or 0), float(fields.get("independent_amount_usd") or 0),
           fields.get("notification_time"), f"Extracted {doc_id}", cp])
        applied = f"CSA terms updated for {cp}"
    elif d["doc_type"] == "capital_call":
        applied = _apply_capital_call(fields)
    elif d["doc_type"] == "margin":
        applied = _apply_margin_statement(d, fields, doc_id)
    else:
        applied = _apply_confirm(fields, user)
    return applied



DOC_APPROVE_PERM = {"csa": "collateral.act", "capital_call": "nav.close", "margin": "margin.act", "confirm": "recon.act"}


def _num(v: Any) -> float:
    return float(str(v).replace(",", "")) if v not in (None, "") else 0.0


def _date(v: Any, fmts: tuple[str, ...]) -> Any:
    from datetime import datetime as _dt
    for f in fmts:
        try:
            return _dt.strptime(str(v).strip(), f).date()
        except ValueError:
            continue
    raise HTTPException(400, f"Unrecognised date '{v}'")


def _apply_capital_call(fields: dict[str, Any]) -> str:
    from .dataplat import private_markets
    lp = next((l_ for l_ in private_markets()["lps"] if l_["name"] == fields.get("investor")), None)
    if not lp:
        raise HTTPException(409, f"No Private Credit I investor named '{fields.get('investor')}'")
    amt = _num(fields.get("call_amount_usd"))
    if amt <= 0 or amt > lp["unfunded_usd"]:
        raise HTTPException(409, f"Call of {amt:,.0f} exceeds {lp['name']}'s unfunded commitment ({lp['unfunded_usd']:,.0f})")
    pct = fields.get("pct_of_commitment")
    if pct not in (None, "") and abs(amt / lp["commitment_usd"] * 100 - _num(pct)) > 0.05:
        raise HTTPException(409, "Call amount is inconsistent with the stated percentage of commitment")
    from .posttrade import locked_through
    due = _date(fields.get("due_date"), ("%d %B %Y", "%Y-%m-%d", "%d-%b-%Y"))
    lock = locked_through("Meridian Private Credit I")
    if lock and due <= lock:
        raise HTTPException(409, f"Due date {due} falls in a locked period (locked through {lock})")
    aid = next_id("v2_capital_activity", "activity_id", "CAP-", 4)
    x("INSERT INTO v2_capital_activity VALUES (?,?,?,?,?,?,?,?)", [aid, lp["investor_id"], "Meridian Private Credit I", "Capital Call",
                                                                    due, amt, "Pending", fields.get("purpose")])
    return f"Capital call {aid} booked (pending)"


def _margin_broker(d: dict[str, Any], fields: dict[str, Any]) -> str:
    src = f"{d['filename']} {fields.get('account') or ''}".upper()
    acct = str(fields.get("account") or "").upper()
    funds = {u.upper() for u in (q1("SELECT string_agg(DISTINCT fund, '|') AS f FROM v2_accounts") or {}).get("f", "").split("|")}
    src = acct if acct and acct not in funds else src  # the reviewed account identifies the broker; the filename is only a fallback
    ms, gs = "MORGAN" in src, "GOLDMAN" in src  # broker names outrank ID tokens; anything ambiguous is refused
    if ms == gs:
        ms, gs = bool(re.search(r"\bMS[-_]", src)), bool(re.search(r"\bGS[-_]", src))
    if ms == gs:
        raise HTTPException(409, "Cannot identify a single prime broker on this statement")
    return "MS-PB" if ms else "GS-PB"


def _apply_margin_statement(d: dict[str, Any], fields: dict[str, Any], doc_id: str) -> str:
    cp = _margin_broker(d, fields)
    m = re.search(r"USD\s*([\d,.]+)", str(fields.get("add_ons") or ""))
    x("INSERT INTO v2_margin_statements VALUES (?,?,?,?,?)",
      [cp, _date(fields.get("statement_date"), ("%d-%b-%Y", "%Y-%m-%d", "%d %B %Y")), _num(fields.get("requirement_usd")),
       _num(m.group(1)) if m else 0.0, f"Extracted {doc_id}"])
    return f"{cp} margin statement loaded for replication"


def _apply_confirm(fields: dict[str, Any], user: dict[str, Any]) -> str:
    notional = _num(fields.get("notional_usd"))
    cp = "GS-PB" if "GOLDMAN" in str(fields.get("counterparty") or "").upper() else "MS-PB"
    td = _date(fields.get("trade_date"), ("%d %B %Y", "%Y-%m-%d", "%d-%b-%Y")) if fields.get("trade_date") else None
    cands = q("""SELECT trade_id, fund, ABS(quantity * price * fx_rate) AS n FROM v2_trades
        WHERE counterparty_id = ? AND status = 'Active' AND fund IN (SELECT UNNEST(?)) AND (? IS NULL OR trade_date = ?)""", [cp, user["funds"], td, td])
    t = min((c for c in cands if notional and abs(c["n"] - notional) <= notional * 0.01), key=lambda c: abs(c["n"] - notional), default=None)
    if not t:
        raise HTTPException(409, f"No booked {cp} trade matches notional {notional:,.0f} – confirm left unmatched")
    x("UPDATE v2_trades SET confirm_status = 'Matched' WHERE trade_id = ?", [t["trade_id"]])
    return f"Confirm matched to {t['trade_id']}"


def documents(user_id: str | None = None) -> list[dict[str, Any]]:
    where, params = ("WHERE uploaded_by = ?", [user_id]) if user_id else ("", [])
    rows = q(f"SELECT * FROM v2_documents {where} ORDER BY uploaded_at DESC", params)
    for r in rows:
        r["extracted"] = json.loads(r["extracted"] or "{}")
        if r["doc_type"] == "margin" and r["status"] == "Pending Review":
            try:
                r["target_broker"] = _margin_broker(r, r["extracted"])
            except HTTPException:
                r["target_broker"] = "Unidentified – approval will be refused"
    return rows

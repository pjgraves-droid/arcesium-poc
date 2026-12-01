"""Event-driven book of record: IBOR, tax lots, multi-basis GL, NAV, investor allocations, performance."""
from __future__ import annotations

import threading
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from .core import AS_OF, FUNDS, INCEPTION, bdays_between, q, rnd

_LOCK = threading.RLock()
_VERSION = [0]
_CACHE: dict[Any, Any] = {}

BASES = {
    "US GAAP": {"method": "FIFO", "desc": "ASC 946 investment company – fair value through P&L, FIFO relief"},
    "Tax": {"method": "HIFO", "desc": "US federal tax – realization basis, HIFO relief, §1256 MTM for listed derivatives/futures"},
    "IFRS 9": {"method": "FIFO", "desc": "IFRS 9 – FVTPL for trading book, amortised cost for held-to-collect private credit"},
}
AMORTISED_COST_ASSETS = {"Private Markets"}
SEC_1256 = {"Derivatives"}

ACCOUNTS = {
    "1000": ("Cash & Equivalents", "Asset"), "1100": ("Investments at Cost", "Asset"),
    "1150": ("Unrealized Appreciation / (Depreciation)", "Asset"), "1200": ("Income Receivable", "Asset"),
    "2000": ("Management Fees Payable", "Liability"), "2100": ("Incentive Allocation Payable", "Liability"),
    "3000": ("Partners' Capital", "Equity"), "4000": ("Realized Gain / (Loss)", "Income"),
    "4100": ("Change in Unrealized Gain / (Loss)", "Income"), "4200": ("Dividend Income", "Income"),
    "4300": ("Interest Income", "Income"), "5000": ("Management Fee Expense", "Expense"),
    "5100": ("Administration & Audit Expense", "Expense"), "5200": ("Financing & Stock Borrow Cost", "Expense"),
    "5300": ("Commissions & Transaction Costs", "Expense"), "5400": ("Incentive Allocation", "Expense"),
}


def bump() -> None:
    with _LOCK:
        _VERSION[0] += 1
        _CACHE.clear()


def _cached(key: Any, fn):
    with _LOCK:
        k = (key, _VERSION[0])
        if k not in _CACHE:
            _CACHE[k] = fn()
        return _CACHE[k]


# ---------------------------------------------------------------- reference data

def ref() -> dict[str, Any]:
    def build():
        secs = {r["sec_id"]: r for r in q("""SELECT s.*, e.issuer_id, e.sector, e.country, e.coupon_pct, e.maturity, e.duration,
            e.adv, e.beta, e.esg_rating, e.carbon_intensity, e.thermal_coal_pct, e.controversy
            FROM securities s LEFT JOIN v2_sec_ext e USING (sec_id)""")}
        px: dict[str, dict[date, float]] = defaultdict(dict)
        for r in q("SELECT sec_id, price_date, close FROM v2_price_history ORDER BY price_date"):
            px[r["sec_id"]][r["price_date"]] = r["close"]
        for sid, s in secs.items():
            px[sid][AS_OF] = s["market_price"]
        fx: dict[str, dict[date, float]] = defaultdict(dict)
        for r in q("SELECT ccy, rate_date, usd_rate FROM v2_fx_history"):
            fx[r["ccy"]][r["rate_date"]] = r["usd_rate"]
        fin = {(r["fund"], r["sec_id"]): r["financing_bps"] for r in q("SELECT fund, sec_id, financing_bps FROM positions")}
        return {"secs": secs, "px": px, "fx": fx, "fin": fin}
    return _cached("ref", build)


def price(sid: str, d: date) -> float:
    s = ref()["px"][sid]
    for _ in range(10):
        if d in s:
            return s[d]
        d -= timedelta(days=1)
    return s[min(s)] if s else 0.0


def fxr(ccy: str, d: date) -> float:
    if ccy == "USD":
        return 1.0
    s = ref()["fx"][ccy]
    for _ in range(10):
        if d in s:
            return s[d]
        d -= timedelta(days=1)
    return 1.0


def trades(include_cancelled: bool = False) -> list[dict[str, Any]]:
    where = "" if include_cancelled else "WHERE status <> 'Cancelled'"
    return q(f"SELECT * FROM v2_trades {where} ORDER BY trade_date, created_at, trade_id")


def signed_qty(t: dict[str, Any]) -> float:
    return t["quantity"] if t["side"] in ("BUY", "BUY TO COVER") else -t["quantity"]


# ---------------------------------------------------------------- IBOR positions

def positions(as_of: date = AS_OF, funds: list[str] | None = None) -> list[dict[str, Any]]:
    r = ref()
    book: dict[tuple, dict[str, Any]] = {}
    for t in trades():
        if t["trade_date"] > as_of or (funds and t["fund"] not in funds):
            continue
        k = (t["fund"], t["strategy"], t["counterparty_id"], t["sec_id"])
        p = book.setdefault(k, {"qty": 0.0, "settled": 0.0, "sod": 0.0, "intraday": 0.0, "cost": 0.0, "n": 0, "failed": 0.0})
        sq = signed_qty(t)
        p["qty"] += sq
        p["n"] += 1
        if t["trade_date"] < as_of:
            p["sod"] += sq
        else:
            p["intraday"] += sq
        if t["settle_status"] == "Settled" or (t["settle_status"] == "Pending" and t["settle_date"] <= as_of and as_of < AS_OF):
            p["settled"] += sq
        if t["settle_status"] == "Failed":
            p["failed"] += sq
    lots = {(lt["fund"], lt["sec_id"]): lt for lt in open_lot_summary(as_of)}
    out = []
    prev_d = bdays_between(as_of - timedelta(days=7), as_of)[-2]
    for (fund, strat, cp, sid), p in book.items():
        if abs(p["qty"]) < 1e-9 and abs(p["intraday"]) < 1e-9:
            continue
        s = r["secs"][sid]
        pxn, pxp = price(sid, as_of), price(sid, prev_d)
        fxn, fxp = fxr(s["currency"], as_of), fxr(s["currency"], prev_d)
        mv = p["qty"] * pxn * fxn
        lot = lots.get((fund, sid))
        avg_cost = lot["avg_cost"] if lot else 0.0
        out.append({
            "fund": fund, "strategy": strat, "counterparty_id": cp, "sec_id": sid, "ticker": s["ticker"], "name": s["name"],
            "asset_class": s["asset_class"], "sub_class": s["sub_class"], "sector": s["sector"], "currency": s["currency"],
            "quantity": p["qty"], "sod_quantity": p["sod"], "intraday_quantity": p["intraday"], "settled_quantity": p["settled"],
            "pending_quantity": p["qty"] - p["settled"], "failed_quantity": p["failed"], "trade_count": p["n"],
            "price": pxn, "prev_price": pxp, "fx_rate": fxn, "avg_cost": rnd(avg_cost, 4),
            "market_value_usd": rnd(mv), "daily_pnl_usd": rnd(p["sod"] * (pxn * fxn - pxp * fxp)),
            "unrealized_pnl_usd": rnd(lot["unrealized_usd"] if lot else 0.0),
            "issuer_id": s["issuer_id"], "financing_bps": r["fin"].get((fund, sid), 0),
        })
    return sorted(out, key=lambda x_: (x_["fund"], -abs(x_["market_value_usd"])))


# ---------------------------------------------------------------- tax lots

def _relieve(open_lots: list[dict[str, Any]], method: str, sign: float) -> list[dict[str, Any]]:
    if method == "FIFO":
        return sorted(open_lots, key=lambda l: (l["open_date"], l["lot_id"]))
    if method == "LIFO":
        return sorted(open_lots, key=lambda l: (l["open_date"], l["lot_id"]), reverse=True)
    # HIFO: highest cost first for longs, lowest first for shorts (maximise realised loss)
    return sorted(open_lots, key=lambda l: -l["cost_px_usd"] * sign)


def run_lots(method: str = "FIFO", as_of: date = AS_OF, funds: list[str] | None = None) -> dict[str, Any]:
    def build():
        r = ref()
        open_: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
        realized: list[dict[str, Any]] = []
        n = 0
        for t in trades():
            if t["trade_date"] > as_of:
                continue
            k = (t["fund"], t["sec_id"])
            sq = signed_qty(t)
            px_usd = t["price"] * t["fx_rate"]
            remaining = sq
            for lot in _relieve([l for l in open_[k] if l["qty"] * sq < 0], method, 1 if sq < 0 else -1):
                if abs(remaining) < 1e-9 or remaining * lot["qty"] >= 0:
                    break
                close_qty = min(abs(remaining), abs(lot["qty"])) * (1 if lot["qty"] > 0 else -1)
                pnl = close_qty * (px_usd - lot["cost_px_usd"])
                held = (t["trade_date"] - lot["open_date"]).days
                realized.append({"fund": t["fund"], "sec_id": t["sec_id"], "lot_id": lot["lot_id"], "close_trade": t["trade_id"],
                                 "open_date": lot["open_date"], "close_date": t["trade_date"], "quantity": close_qty,
                                 "cost_px_usd": lot["cost_px_usd"], "close_px_usd": px_usd, "realized_usd": pnl,
                                 "holding_days": held, "term": "Long-term" if held > 365 else "Short-term"})
                lot["qty"] -= close_qty
                remaining += close_qty
            open_[k] = [l for l in open_[k] if abs(l["qty"]) > 1e-9]
            if abs(remaining) > 1e-9:
                n += 1
                open_[k].append({"lot_id": f"LOT-{n:04d}", "fund": t["fund"], "sec_id": t["sec_id"], "open_trade": t["trade_id"],
                                 "open_date": t["trade_date"], "qty": remaining, "orig_qty": remaining, "cost_px_usd": px_usd,
                                 "cost_px_local": t["price"]})
        lots = []
        for (fund, sid), ls in open_.items():
            s = r["secs"][sid]
            mpx = price(sid, as_of) * fxr(s["currency"], as_of)
            for l in ls:
                held = (as_of - l["open_date"]).days
                lots.append({**l, "ticker": s["ticker"], "asset_class": s["asset_class"], "currency": s["currency"],
                             "market_px_usd": mpx, "cost_usd": l["qty"] * l["cost_px_usd"], "market_value_usd": l["qty"] * mpx,
                             "unrealized_usd": l["qty"] * (mpx - l["cost_px_usd"]), "holding_days": held,
                             "term": "Long-term" if held > 365 else "Short-term"})
        return {"lots": lots, "realized": realized}
    res = _cached(("lots", method, as_of), build)
    if funds:
        return {"lots": [l for l in res["lots"] if l["fund"] in funds], "realized": [x_ for x_ in res["realized"] if x_["fund"] in funds]}
    return res


def open_lot_summary(as_of: date = AS_OF, method: str = "FIFO") -> list[dict[str, Any]]:
    agg: dict[tuple, dict[str, float]] = defaultdict(lambda: {"qty": 0.0, "cost": 0.0, "unrl": 0.0, "local": 0.0})
    for l in run_lots(method, as_of)["lots"]:
        a = agg[(l["fund"], l["sec_id"])]
        a["qty"] += l["qty"]
        a["cost"] += l["cost_usd"]
        a["unrl"] += l["unrealized_usd"]
        a["local"] += l["qty"] * l["cost_px_local"]
    return [{"fund": f, "sec_id": s, "quantity": a["qty"], "avg_cost": a["local"] / a["qty"] if a["qty"] else 0.0,
             "cost_usd": a["cost"], "unrealized_usd": a["unrl"]} for (f, s), a in agg.items()]


def lot_method_comparison(as_of: date = AS_OF, funds: list[str] | None = None) -> list[dict[str, Any]]:
    out = []
    for m in ["FIFO", "LIFO", "HIFO"]:
        res = run_lots(m, as_of, funds)
        rl = sum(x_["realized_usd"] for x_ in res["realized"])
        st = sum(x_["realized_usd"] for x_ in res["realized"] if x_["term"] == "Short-term")
        un = sum(l["unrealized_usd"] for l in res["lots"])
        out.append({"method": m, "realized_usd": rnd(rl), "short_term_usd": rnd(st), "long_term_usd": rnd(rl - st),
                    "unrealized_usd": rnd(un), "total_pnl_usd": rnd(rl + un), "open_lots": len(res["lots"]),
                    "est_tax_usd": rnd(max(0.0, st) * 0.37 + max(0.0, rl - st) * 0.20)})
    return out


# ---------------------------------------------------------------- daily fund engine

def _ca_income_events() -> list[dict[str, Any]]:
    return q("SELECT * FROM v2_ca_events WHERE status = 'Processed' AND event_type = 'Cash Dividend'")


def engine() -> dict[str, Any]:
    """Daily NAV, cash, accruals, investor allocation and per-security P&L, inception → AS_OF."""
    def build():
        r = ref()
        days = bdays_between(INCEPTION, AS_OF)
        all_trades = trades()
        by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
        for t in all_trades:
            by_day[t["trade_date"]].append(t)
        caps = q("SELECT a.*, i.mgmt_fee_pct, i.incentive_fee_pct, i.name, i.share_class, i.feeder FROM v2_capital_activity a "
                 "JOIN v2_investors i USING (investor_id) WHERE a.status = 'Settled' OR a.effective_date <= ? ORDER BY effective_date",
                 [AS_OF])
        caps = [c for c in caps if c["effective_date"] <= AS_OF]
        flows_by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
        for c in caps:
            d = c["effective_date"]
            while d not in set(days) and d <= AS_OF:
                d += timedelta(days=1)
            flows_by_day[d].append(c)
        borrow_bps = {b["sec_id"]: b["fee_bps"] for b in q("SELECT sec_id, fee_bps FROM v2_borrow")}
        divs = _ca_income_events()
        div_by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
        for dv in divs:
            div_by_day[dv["ex_date"]].append(dv)
        out: dict[str, Any] = {}
        for fund in FUNDS:
            qty: dict[str, float] = defaultdict(float)
            cash = 0.0
            fees_payable = 0.0
            series: list[dict[str, Any]] = []
            nav_rows, pnl_rows, gl = [], [], []
            prev_mv_px: dict[str, float] = {}
            prev_day = None
            prev_gav = 0.0
            incentive_prev = 0.0
            for d in days:
                cal = (d - prev_day).days if prev_day else 1
                # 1. capital flows (subscriptions at start of day, redemptions at end)
                flow = 0.0
                for c in flows_by_day.get(d, []):
                    if c["fund"] != fund:
                        continue
                    amt = c["amount_usd"]
                    flow += amt
                    cash += amt
                    gl.append((d, "CAP", c["activity_id"], [("1000", amt), ("3000", -amt)], f"{c['activity_type']} – {c['name']}"))
                    if amt > 0:
                        series.append({"series_id": f"{c['investor_id']}-{d.strftime('%y%m')}", "investor_id": c["investor_id"],
                                       "name": c["name"], "share_class": c["share_class"], "feeder": c["feeder"],
                                       "mgmt": c["mgmt_fee_pct"], "inc": c["incentive_fee_pct"], "cap": amt, "hwm": amt,
                                       "contrib": amt, "redeemed": 0.0, "mgmt_cum": 0.0, "pnl_cum": 0.0, "inc_acc": 0.0, "start": d})
                    else:
                        own = [s_ for s_ in series if s_["investor_id"] == c["investor_id"] and s_["cap"] > 0]
                        tot = sum(s_["cap"] - s_["inc_acc"] for s_ in own) or 1.0
                        for s_ in own:
                            share = (s_["cap"] - s_["inc_acc"]) / tot
                            s_["cap"] += amt * share
                            s_["hwm"] += amt * share
                            s_["redeemed"] += -amt * share
                # 2. trades
                day_pnl_sec: dict[str, float] = defaultdict(float)
                for t in by_day.get(d, []):
                    if t["fund"] != fund:
                        continue
                    s = r["secs"][t["sec_id"]]
                    sq = signed_qty(t)
                    notional = sq * t["price"] * t["fx_rate"]
                    cash -= notional + t["commission"]
                    qty[t["sec_id"]] += sq
                    mpx = price(t["sec_id"], d) * fxr(s["currency"], d)
                    day_pnl_sec[t["sec_id"]] += sq * (mpx - t["price"] * t["fx_rate"])
                    prev_mv_px.setdefault(t["sec_id"], mpx)
                    gl.append((d, "TRD", t["trade_id"], [("1100", notional), ("1000", -notional)],
                               f"{t['side']} {t['quantity']:,.0f} {s['ticker']} @ {t['price']:,.4f}"))
                    if t["commission"]:
                        gl.append((d, "TRD", t["trade_id"], [("5300", t["commission"]), ("1000", -t["commission"])], f"Commission {s['ticker']}"))
                # 3. market moves on SOD holdings
                mv = 0.0
                gross = 0.0
                for sid, qn in qty.items():
                    s = r["secs"][sid]
                    mpx = price(sid, d) * fxr(s["currency"], d)
                    mv += qn * mpx
                    gross += abs(qn * mpx)
                    if sid in prev_mv_px:
                        traded_today = sum(signed_qty(t) for t in by_day.get(d, []) if t["fund"] == fund and t["sec_id"] == sid)
                        day_pnl_sec[sid] += (qn - traded_today) * (mpx - prev_mv_px[sid])
                    prev_mv_px[sid] = mpx
                # 4. income: dividends (incl. manufactured on shorts) + coupon accrual
                income_div = 0.0
                for dv in div_by_day.get(d, []):
                    q_rec = qty.get(dv["sec_id"], 0.0)
                    if not q_rec:
                        continue
                    s = r["secs"][dv["sec_id"]]
                    gross_amt = q_rec * dv["rate"] * fxr(dv["currency"], d)
                    net = gross_amt * (1 - (dv["withholding_pct"] or 0) / 100) if q_rec > 0 else gross_amt
                    income_div += net
                    day_pnl_sec[dv["sec_id"]] += net
                    gl.append((d, "CA", dv["ca_id"], [("1200", net), ("4200", -net)], dv["description"]))
                income_int = 0.0
                for sid, qn in qty.items():
                    s = r["secs"][sid]
                    if s["asset_class"] in ("Fixed Income", "Private Markets") and s["coupon_pct"]:
                        acc = qn * s["coupon_pct"] / 365.0 * cal * fxr(s["currency"], d)
                        income_int += acc
                        day_pnl_sec[sid] += acc
                cash += income_div + income_int
                # 5. expenses: admin/audit, PB debit/credit interest, stock borrow on shorts
                gav_pre = mv + cash
                exp_admin = max(gav_pre, 0) * 0.0005 / 365 * cal + 150_000 / 365 * cal
                fin_rate = 0.053 if fund != "Meridian Private Credit I" else 0.0
                cash_int = cash * (0.0405 if cash > 0 else fin_rate) / 365 * cal
                borrow = sum(abs(qn * price(sid, d) * fxr(r["secs"][sid]["currency"], d)) * borrow_bps.get(sid, 30) / 1e4 / 365 * cal
                             for sid, qn in qty.items() if qn < 0)
                exp_fin = borrow - min(cash_int, 0.0)
                income_int += max(cash_int, 0.0)
                cash += max(cash_int, 0.0) + min(cash_int, 0.0) - borrow - exp_admin
                # 6. allocate P&L to investor series, accrue management fee (paid quarterly) and incentive vs HWM
                gav = mv + cash
                pnl_today = gav - prev_gav - flow
                alloc_base = sum(max(s_["cap"], 0) for s_ in series) or 1.0
                mgmt_today = 0.0
                for s_ in series:
                    if s_["cap"] <= 0:
                        continue
                    share = s_["cap"] / alloc_base
                    s_["cap"] += pnl_today * share
                    s_["pnl_cum"] += pnl_today * share
                    fee = s_["cap"] * s_["mgmt"] / 100 / 365 * cal
                    s_["cap"] -= fee
                    s_["mgmt_cum"] += fee
                    mgmt_today += fee
                    s_["inc_acc"] = max(0.0, s_["cap"] - s_["hwm"]) * s_["inc"] / 100
                fees_payable += mgmt_today
                if d.month in (3, 6, 9) and (d + timedelta(days=3)).month != d.month and fees_payable:
                    cash -= fees_payable
                    gl.append((d, "FEE", f"MGMT-{d.isoformat()}", [("2000", fees_payable), ("1000", -fees_payable)], "Quarterly management fee paid"))
                    fees_payable = 0.0
                incentive = sum(s_["inc_acc"] for s_ in series)
                nav = mv + cash - fees_payable - incentive
                if income_int:
                    gl.append((d, "ACR", f"INT-{d.isoformat()}", [("1200", income_int), ("4300", -income_int)], "Interest accrual (coupons, cash credit interest)"))
                gl.append((d, "ACR", f"EXP-{d.isoformat()}", [("5100", exp_admin), ("1000", -exp_admin)], "Admin & audit accrual"))
                if exp_fin:
                    gl.append((d, "ACR", f"FIN-{d.isoformat()}", [("5200", exp_fin), ("1000", -exp_fin)], "PB debit interest / stock borrow accrual"))
                gl.append((d, "ACR", f"MGT-{d.isoformat()}", [("5000", mgmt_today), ("2000", -mgmt_today)], "Management fee accrual"))
                if incentive != incentive_prev:
                    dlt = incentive - incentive_prev
                    gl.append((d, "ACR", f"INC-{d.isoformat()}", [("5400", dlt), ("2100", -dlt)], "Incentive allocation accrual (HWM)"))
                incentive_prev = incentive
                prev_gav = mv + cash
                nav_rows.append({"date": d, "nav": nav, "gav": gav, "mv": mv, "gross": gross, "cash": cash, "flow": flow,
                                 "income": income_div + income_int, "expenses": exp_admin + exp_fin, "mgmt_fee": mgmt_today,
                                 "fees_payable": fees_payable, "incentive": incentive, "pnl": pnl_today})
                pnl_rows.append((d, dict(day_pnl_sec)))
                prev_day = d
            out[fund] = {"nav": nav_rows, "pnl": pnl_rows, "series": series, "gl": gl, "qty": dict(qty)}
        return out
    return _cached("engine", build)


def nav_on(fund: str, d: date) -> dict[str, Any] | None:
    rows = [r_ for r_ in engine()[fund]["nav"] if r_["date"] <= d]
    return rows[-1] if rows else None


def nav_series(funds: list[str] | None = None) -> list[dict[str, Any]]:
    eng = engine()
    funds = funds or FUNDS
    by_date: dict[date, dict[str, Any]] = {}
    for f in funds:
        for r_ in eng[f]["nav"]:
            row = by_date.setdefault(r_["date"], {"date": r_["date"].isoformat(), "total": 0.0})
            row[f] = rnd(r_["nav"])
            row["total"] = rnd(row["total"] + r_["nav"])
    return [by_date[k] for k in sorted(by_date)]


# ---------------------------------------------------------------- GL / trial balance

def journal(fund: str, basis: str = "US GAAP", start: date | None = None, end: date = AS_OF) -> list[dict[str, Any]]:
    eng = engine()[fund]
    rows = []
    for d, src, ref_id, legs, desc in eng["gl"]:
        if d > end or (start and d < start):
            continue
        rows.append({"date": d.isoformat(), "source": src, "ref": ref_id, "description": desc,
                     "legs": [{"account": a, "name": ACCOUNTS[a][0], "debit": rnd(v) if v > 0 else 0.0,
                               "credit": rnd(-v) if v < 0 else 0.0} for a, v in legs]})
    # realized & unrealized per basis at period end
    method = BASES[basis]["method"]
    lots = run_lots(method, end, [fund])
    for rl in lots["realized"]:
        if rl["close_date"] > end or (start and rl["close_date"] < start):
            continue
        v = rl["realized_usd"]
        rows.append({"date": rl["close_date"].isoformat(), "source": "LOT", "ref": f"{rl['close_trade']}/{rl['lot_id']}",
                     "description": f"Realized {rl['term'].lower()} on {rl['sec_id']} ({method})",
                     "legs": [{"account": "1100", "name": ACCOUNTS["1100"][0], "debit": rnd(v) if v > 0 else 0.0, "credit": rnd(-v) if v < 0 else 0.0},
                              {"account": "4000", "name": ACCOUNTS["4000"][0], "debit": rnd(-v) if v < 0 else 0.0, "credit": rnd(v) if v > 0 else 0.0}]})
    unrl = _basis_unrealized(fund, basis, end)
    rows.append({"date": end.isoformat(), "source": "MTM", "ref": f"MTM-{end.isoformat()}", "description": f"Mark-to-market ({basis})",
                 "legs": [{"account": "1150", "name": ACCOUNTS["1150"][0], "debit": rnd(unrl) if unrl > 0 else 0.0, "credit": rnd(-unrl) if unrl < 0 else 0.0},
                          {"account": "4100", "name": ACCOUNTS["4100"][0], "debit": rnd(-unrl) if unrl < 0 else 0.0, "credit": rnd(unrl) if unrl > 0 else 0.0}]})
    return sorted(rows, key=lambda r_: r_["date"], reverse=True)


def _basis_unrealized(fund: str, basis: str, end: date) -> float:
    lots = run_lots(BASES[basis]["method"], end, [fund])["lots"]
    tot = 0.0
    for l in lots:
        if basis == "Tax" and l["asset_class"] not in SEC_1256:
            continue
        if basis == "IFRS 9" and l["asset_class"] in AMORTISED_COST_ASSETS:
            continue
        tot += l["unrealized_usd"]
    return tot


def trial_balance(fund: str, basis: str = "US GAAP", end: date = AS_OF) -> dict[str, Any]:
    bal: dict[str, float] = defaultdict(float)
    for je in journal(fund, basis, None, end):
        for leg in je["legs"]:
            bal[leg["account"]] += leg["debit"] - leg["credit"]
    # income receivable is swept to cash on receipt in this POC
    bal["1000"] += bal.pop("1200", 0.0)
    rows = [{"account": a, "name": ACCOUNTS[a][0], "type": ACCOUNTS[a][1], "debit": rnd(v) if v > 0 else 0.0,
             "credit": rnd(-v) if v < 0 else 0.0} for a, v in sorted(bal.items()) if abs(v) > 0.005]
    dr = sum(r_["debit"] for r_ in rows)
    cr = sum(r_["credit"] for r_ in rows)
    equity = -sum(v for a, v in bal.items() if ACCOUNTS[a][1] in ("Equity", "Income", "Expense"))
    return {"fund": fund, "basis": basis, "basis_description": BASES[basis]["desc"], "lot_method": BASES[basis]["method"],
            "as_of": end.isoformat(), "rows": rows, "total_debit": rnd(dr), "total_credit": rnd(cr),
            "balanced": abs(dr - cr) < 1.0, "net_assets": rnd(equity)}


def book_tax_differences(fund: str, end: date = AS_OF) -> list[dict[str, Any]]:
    out = []
    for b in BASES:
        tb = trial_balance(fund, b, end)
        out.append({"basis": b, "net_assets": tb["net_assets"], "lot_method": tb["lot_method"],
                    "unrealized": rnd(_basis_unrealized(fund, b, end)),
                    "realized": rnd(sum(x_["realized_usd"] for x_ in run_lots(BASES[b]["method"], end, [fund])["realized"]))})
    return out


# ---------------------------------------------------------------- investor allocations

def capital_accounts(fund: str, start: date | None = None) -> list[dict[str, Any]]:
    eng = engine()[fund]
    inv: dict[str, dict[str, Any]] = {}
    nav_total = eng["nav"][-1]["nav"] if eng["nav"] else 1.0
    for s_ in eng["series"]:
        a = inv.setdefault(s_["investor_id"], {"investor_id": s_["investor_id"], "name": s_["name"], "share_class": s_["share_class"],
                                               "feeder": s_["feeder"], "contributions": 0.0, "redemptions": 0.0, "gross_pnl": 0.0,
                                               "mgmt_fees": 0.0, "incentive_accrued": 0.0, "ending_capital": 0.0, "series": []})
        a["contributions"] += s_["contrib"]
        a["redemptions"] += s_["redeemed"]
        a["gross_pnl"] += s_["pnl_cum"]
        a["mgmt_fees"] += s_["mgmt_cum"]
        a["incentive_accrued"] += s_["inc_acc"]
        a["ending_capital"] += s_["cap"] - s_["inc_acc"]
        a["series"].append({"series_id": s_["series_id"], "start": s_["start"].isoformat(), "hwm": rnd(s_["hwm"]),
                            "capital": rnd(s_["cap"] - s_["inc_acc"]), "above_hwm": s_["cap"] > s_["hwm"]})
    out = []
    for a in inv.values():
        net_contrib = a["contributions"] - a["redemptions"]
        a.update({k: rnd(v) for k, v in a.items() if isinstance(v, float)})
        a["ownership_pct"] = rnd(a["ending_capital"] / nav_total * 100, 3)
        a["net_return_pct"] = rnd((a["ending_capital"] - net_contrib) / a["contributions"] * 100, 2) if a["contributions"] else 0.0
        out.append(a)
    return sorted(out, key=lambda x_: -x_["ending_capital"])


def feeder_lookthrough() -> list[dict[str, Any]]:
    accts = capital_accounts("Meridian Multi-Strat LP")
    total = sum(a["ending_capital"] for a in accts) or 1.0
    feeders: dict[str, dict[str, Any]] = {}
    for a in accts:
        f = feeders.setdefault(a["feeder"], {"feeder": a["feeder"], "capital": 0.0, "investors": 0})
        f["capital"] += a["ending_capital"]
        f["investors"] += 1
    pos = positions(AS_OF, ["Meridian Multi-Strat LP"])
    by_ac: dict[str, float] = defaultdict(float)
    for p in pos:
        by_ac[p["asset_class"]] += p["market_value_usd"]
    out = []
    for f in feeders.values():
        own = f["capital"] / total
        out.append({**f, "capital": rnd(f["capital"]), "ownership_pct": rnd(own * 100, 2),
                    "lookthrough": {k: rnd(v * own) for k, v in by_ac.items()}})
    return out


# ---------------------------------------------------------------- performance & attribution

def returns(fund: str) -> list[dict[str, Any]]:
    rows = engine()[fund]["nav"]
    out, cum = [], 1.0
    for prev, cur in zip(rows, rows[1:]):
        base = prev["nav"] + cur["flow"]
        r_ = (cur["nav"] - prev["nav"] - cur["flow"]) / base if base else 0.0
        cum *= 1 + r_
        out.append({"date": cur["date"], "ret": r_, "cum": cum - 1})
    return out


def perf_stats(fund: str) -> dict[str, Any]:
    rs = returns(fund)
    if not rs:
        return {}
    import statistics

    def period(start: date) -> float:
        c = 1.0
        for r_ in rs:
            if r_["date"] >= start:
                c *= 1 + r_["ret"]
        return (c - 1) * 100

    daily = [r_["ret"] for r_ in rs]
    vol = statistics.pstdev(daily) * (252 ** 0.5) * 100
    peak, mdd, lvl = 1.0, 0.0, 1.0
    for r_ in daily:
        lvl *= 1 + r_
        peak = max(peak, lvl)
        mdd = min(mdd, lvl / peak - 1)
    ytd = rs[-1]["cum"] * 100
    ann = ((1 + ytd / 100) ** (252 / len(rs)) - 1) * 100
    flows = [(r_["date"], -r_["flow"]) for r_ in engine()[fund]["nav"] if r_["flow"]]
    flows.append((AS_OF, engine()[fund]["nav"][-1]["nav"]))
    return {"fund": fund, "mtd_pct": rnd(period(date(AS_OF.year, AS_OF.month, 1)), 2), "qtd_pct": rnd(period(date(2026, 10, 1)), 2),
            "ytd_pct": rnd(ytd, 2), "ann_return_pct": rnd(ann, 2), "ann_vol_pct": rnd(vol, 2),
            "sharpe": rnd((ann - 4.3) / vol, 2) if vol else 0.0, "max_drawdown_pct": rnd(mdd * 100, 2),
            "irr_pct": rnd(xirr(flows) * 100, 2), "nav_usd": rnd(engine()[fund]["nav"][-1]["nav"])}


def xirr(flows: list[tuple[date, float]]) -> float:
    if not flows:
        return 0.0
    t0 = flows[0][0]

    def npv(rate: float) -> float:
        return sum(cf / (1 + rate) ** ((d - t0).days / 365) for d, cf in flows)
    lo, hi = -0.95, 5.0
    if npv(lo) * npv(hi) > 0:
        return 0.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def attribution(fund: str, start: date = date(2026, 1, 1), end: date = AS_OF) -> dict[str, Any]:
    eng = engine()[fund]
    r = ref()
    navs = [n for n in eng["nav"] if start <= n["date"] <= end]
    avg_nav = sum(n["nav"] for n in navs) / len(navs) if navs else 1.0
    by_sec: dict[str, float] = defaultdict(float)
    for d, m in eng["pnl"]:
        if start <= d <= end:
            for sid, v in m.items():
                by_sec[sid] += v
    strat = {(p["sec_id"]): p["strategy"] for p in positions(end, [fund])}
    by_sector: dict[str, dict[str, float]] = defaultdict(lambda: {"pnl": 0.0, "mv": 0.0})
    by_strategy: dict[str, float] = defaultdict(float)
    contributors = []
    pos_mv = {p["sec_id"]: p["market_value_usd"] for p in positions(end, [fund])}
    gross = sum(abs(v) for v in pos_mv.values()) or 1.0
    for sid, v in by_sec.items():
        s = r["secs"][sid]
        sector = s["sector"] if s["asset_class"] not in ("Fixed Income",) else ("Sovereign" if s["sector"] == "Sovereign" else "Credit")
        if s["asset_class"] in ("Private Markets",):
            sector = "Credit"
        by_sector[sector]["pnl"] += v
        by_sector[sector]["mv"] += abs(pos_mv.get(sid, 0.0))
        by_strategy[strat.get(sid, "Closed positions")] += v
        contributors.append({"sec_id": sid, "ticker": s["ticker"], "name": s["name"], "pnl_usd": rnd(v),
                             "contribution_bps": rnd(v / avg_nav * 1e4, 1)})
    bench = {b["sector"]: b for b in q("""SELECT sector, weight, FIRST(level ORDER BY level_date) AS l0, LAST(level ORDER BY level_date) AS l1
        FROM v2_benchmark WHERE level_date BETWEEN ? AND ? GROUP BY sector, weight""", [start, end])}
    rb_total = sum(b["weight"] * (b["l1"] / b["l0"] - 1) for b in bench.values())
    brinson = []
    for sector, v in by_sector.items():
        wp = v["mv"] / gross
        rp = v["pnl"] / v["mv"] if v["mv"] else 0.0
        b = bench.get(sector)
        wb = b["weight"] if b else 0.0
        rb = (b["l1"] / b["l0"] - 1) if b else 0.0
        brinson.append({"sector": sector, "port_weight_pct": rnd(wp * 100, 2), "bench_weight_pct": rnd(wb * 100, 2),
                        "port_return_pct": rnd(rp * 100, 2), "bench_return_pct": rnd(rb * 100, 2),
                        "allocation_bps": rnd((wp - wb) * (rb - rb_total) * 1e4, 1), "selection_bps": rnd(wb * (rp - rb) * 1e4, 1),
                        "interaction_bps": rnd((wp - wb) * (rp - rb) * 1e4, 1), "pnl_usd": rnd(v["pnl"])})
    contributors.sort(key=lambda c: -c["pnl_usd"])
    return {"fund": fund, "start": start.isoformat(), "end": end.isoformat(), "total_pnl_usd": rnd(sum(by_sec.values())),
            "by_strategy": [{"strategy": k, "pnl_usd": rnd(v), "contribution_bps": rnd(v / avg_nav * 1e4, 1)} for k, v in
                            sorted(by_strategy.items(), key=lambda kv: -kv[1])],
            "brinson": sorted(brinson, key=lambda b: -b["pnl_usd"]), "top": contributors[:5], "bottom": contributors[-5:][::-1]}

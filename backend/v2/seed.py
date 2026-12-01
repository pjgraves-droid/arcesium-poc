"""Deterministic seed for the v2 platform. Builds a trade-driven book that ties back to the v1 PositionService."""
from __future__ import annotations

import json
import math
import random
from datetime import date, datetime, timedelta, timezone

from .core import AS_OF, FUNDS, HISTORY_START, INCEPTION, add_bdays, bdays_between
from .schema import SCHEMA

SEED_VERSION = "v2.3"

FX_NOW = {"USD": 1.0, "EUR": 1.064, "GBP": 1.272, "AUD": 0.652}
FX_START = {"USD": 1.0, "EUR": 1.032, "GBP": 1.241, "AUD": 0.638}

# sec_id: issuer, sector, country, coupon, maturity, duration, shares_out, adv, beta, underlying, strike, expiry,
#         esg, carbon, coal_pct, controversy, annual vol
SEC_EXT = {
    "SEC-001": ("ISS-NVDA", "Technology", "US", None, None, None, 2.44e10, 2.4e8, 1.70, None, None, None, "AA", 5.2, 0, "None", 0.42),
    "SEC-002": ("ISS-MSFT", "Technology", "US", None, None, None, 7.43e9, 2.1e7, 0.92, None, None, None, "AAA", 3.1, 0, "None", 0.24),
    "SEC-003": ("ISS-ASML", "Technology", "NL", None, None, None, 3.93e8, 1.1e6, 1.30, None, None, None, "AAA", 2.4, 0, "None", 0.34),
    "SEC-004": ("ISS-JPM", "Financials", "US", None, None, None, 2.80e9, 9.0e6, 1.08, None, None, None, "A", 1.8, 0, "Moderate", 0.22),
    "SEC-005": ("ISS-BHP", "Materials", "AU", None, None, None, 5.07e9, 9.5e6, 1.02, None, None, None, "A", 212.0, 12.4, "Moderate", 0.26),
    "SEC-006": ("ISS-AAPL", "Technology", "US", None, None, None, 1.50e10, 5.4e7, 1.18, None, None, None, "A", 2.9, 0, "Minor", 0.25),
    "SEC-007": ("ISS-META", "Communication", "US", None, None, None, 2.52e9, 1.4e7, 1.28, None, None, None, "BB", 4.4, 0, "Severe", 0.36),
    "SEC-008": ("ISS-TSMC", "Technology", "TW", None, None, None, 5.19e9, 1.3e7, 1.25, None, None, None, "AA", 48.0, 0, "None", 0.33),
    "SEC-009": ("ISS-UST", "Sovereign", "US", 4.25, "2034-11-15", 7.9, None, 4.0e7, 0.0, None, None, None, "AA", 0, 0, "None", 0.065),
    "SEC-010": ("ISS-AAPL", "Technology", "US", 4.65, "2033-05-10", 6.4, None, 8.0e5, 0.10, None, None, None, "A", 2.9, 0, "Minor", 0.06),
    "SEC-011": ("ISS-CHTR", "Communication", "US", 5.75, "2031-02-15", 4.6, None, 1.5e5, 0.35, None, None, None, "BBB", 6.1, 0, "None", 0.09),
    "SEC-012": ("ISS-UKT", "Sovereign", "GB", 4.125, "2034-01-22", 7.5, None, 2.5e7, 0.0, None, None, None, "AA", 0, 0, "None", 0.07),
    "SEC-013": ("ISS-SPX", "Index Derivatives", "US", None, None, None, None, 6.0e5, 9.5, "SPX", 6200.0, "2026-12-18", None, 0, 0, "None", 1.10),
    "SEC-014": ("ISS-CDX", "Credit Indices", "US", 1.0, "2029-12-20", 4.4, None, 5.0e6, 0.15, None, None, None, None, 0, 0, "None", 0.03),
    "SEC-015": ("ISS-FX", "FX", "US", None, "2027-02-26", None, None, 5.0e8, 0.0, "EURUSD", None, None, None, 0, 0, "None", 0.075),
    "SEC-016": ("ISS-TRS", "Technology", "US", None, "2027-06-15", None, None, 1.0e6, 1.35, "Tech Basket", None, None, None, 0, 0, "None", 0.30),
    "SEC-017": ("ISS-APEX", "Software (Private)", "US", 10.10, "2030-09-30", 0.25, None, 0.0, 0.20, None, None, None, "BBB", 3.0, 0, "None", 0.03),
    "SEC-018": ("ISS-NSTAR", "Infrastructure (Private)", "US", 12.50, "2031-06-30", 3.1, None, 0.0, 0.15, None, None, None, "A", 35.0, 0, "None", 0.03),
}

ISSUERS = {
    "ISS-NVDA": ("549300S4KLFTLO7GSQ80", "NVIDIA Corporation", "US"),
    "ISS-MSFT": ("INR2EJN1ERAN0W5ZP974", "Microsoft Corporation", "US"),
    "ISS-ASML": ("724500Y6DUVHQD6OXN27", "ASML Holding N.V.", "NL"),
    "ISS-JPM": ("8I5DZWZKVSZI1NUHU748", "JPMorgan Chase & Co.", "US"),
    "ISS-BHP": ("WZE1WSENV6JSZFK0JC28", "BHP Group Limited", "AU"),
    "ISS-AAPL": ("HWUPKR0MPOU8FGXBT394", "Apple Inc.", "US"),
    "ISS-META": ("BQ4BKCS1HXDV9HN80Z93", "Meta Platforms, Inc.", "US"),
    "ISS-TSMC": ("5493001W1PCVSOX2RU71", "Taiwan Semiconductor Manufacturing Co.", "TW"),
    "ISS-UST": ("254900HROIFWPRGM1V77", "United States Treasury", "US"),
    "ISS-CHTR": ("549300ZT8CTFEF6JUS26", "Charter Communications Operating LLC", "US"),
    "ISS-UKT": ("2138004XUK7FGVKXOA31", "UK Debt Management Office", "GB"),
    "ISS-SPX": ("5493008KOQE4CQ7EW765", "Cboe Options Exchange (SPX)", "US"),
    "ISS-CDX": ("549300MARKITCDXIG043", "IHS Markit CDX NA IG", "US"),
    "ISS-FX": ("MS-PB-FXFWD", "Morgan Stanley & Co. (FX Forward)", "US"),
    "ISS-TRS": ("GS-PB-TRS", "Goldman Sachs International (TRS)", "GB"),
    "ISS-APEX": ("APEXCLOUDHOLDCO00001", "Apex Cloud Holdings LLC", "US"),
    "ISS-NSTAR": ("NORTHSTARINFRA000001", "Northstar Infrastructure Partners", "US"),
}

COUNTERPARTY_ENTITIES = {
    "GS-PB": ("W22LROWP2IHZNBB6K528", "Goldman Sachs & Co. LLC", "ENT-GS"),
    "MS-PB": ("9R7GPTSO7KV3UQJZQ078", "Morgan Stanley & Co. LLC", "ENT-MS"),
    "JPM-CLR": ("ZBUT11V806EZRVTWT807", "J.P. Morgan Securities LLC", "ENT-JPMC"),
    "STT-CUST": ("571474TGEMMWANRLN572", "State Street Bank and Trust Company", "ENT-STT"),
}


def _bridge(rng: random.Random, dates: list[date], anchors: dict[date, float], vol: float) -> dict[date, float]:
    """Brownian bridge in log space through anchor points."""
    n = len(dates)
    sigma = vol / math.sqrt(252)
    w = [0.0]
    for _ in range(n - 1):
        w.append(w[-1] + rng.gauss(0, sigma))
    idx = {d: i for i, d in enumerate(dates)}
    pts = sorted((idx[d], math.log(p)) for d, p in anchors.items() if d in idx)
    out = {}
    for i, d in enumerate(dates):
        if i <= pts[0][0]:
            a_i, a_v = pts[0]
            out[d] = math.exp(a_v + (w[i] - w[a_i]))
            continue
        if i >= pts[-1][0]:
            a_i, a_v = pts[-1]
            out[d] = math.exp(a_v + (w[i] - w[a_i]))
            continue
        for (i0, v0), (i1, v1) in zip(pts, pts[1:]):
            if i0 <= i <= i1:
                t = (i - i0) / (i1 - i0) if i1 > i0 else 0
                base = v0 + t * (v1 - v0)
                noise = (w[i] - w[i0]) - t * (w[i1] - w[i0])
                out[d] = math.exp(base + noise)
                break
    return out


def _iso(d: date, hh: int = 18) -> str:
    return datetime(d.year, d.month, d.day, hh, 0, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _settle(trade_date: date, asset_class: str, ccy: str) -> date:
    if asset_class == "Private Markets":
        return add_bdays(trade_date, 5)
    if asset_class == "Equities" and ccy == "USD":
        return add_bdays(trade_date, 1)
    if asset_class == "Fixed Income":
        return add_bdays(trade_date, 1)
    return add_bdays(trade_date, 2)


def seed_v2(conn) -> None:
    conn.execute(SCHEMA)
    row = conn.execute("SELECT v FROM v2_meta WHERE k = 'seed_version'").fetchone()
    if row and row[0] == SEED_VERSION:
        return
    tables = [r[0] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_name LIKE 'v2_%'").fetchall()]
    for t in tables:
        conn.execute(f"DELETE FROM {t}")
    rng = random.Random(20261201)

    secs = {r[0]: r for r in conn.execute(
        "SELECT sec_id, ticker, name, asset_class, sub_class, currency, market_price, prev_close FROM securities").fetchall()}
    positions = conn.execute(
        "SELECT position_id, fund, strategy, counterparty_id, sec_id, quantity, avg_cost, fx_rate FROM positions ORDER BY position_id"
    ).fetchall()

    days = bdays_between(HISTORY_START, AS_OF)
    t_minus_1 = days[-2]

    # ---------------------------------------------------------------- sec ext + entities
    for sid, e in SEC_EXT.items():
        conn.execute("INSERT INTO v2_sec_ext VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     [sid, e[0], e[1], e[2], e[3], e[4], e[5], e[6], e[7], e[8], e[9], e[10], e[11], e[12], e[13], e[14], e[15]])
    ent_rows = [("ENT-MERIDIAN", "5493MERIDIANCAP00001", "Meridian Capital Management LP", "Investment Manager", "US-DE", None, "ENT-MERIDIAN")]
    for fund, lei in zip(FUNDS, ["5493MERIDIANMMS00001", "5493MERIDIANMGM00001", "5493MERIDIANMPC00001"]):
        ent_rows.append((f"ENT-{fund.split()[1].upper()[:5]}", lei, fund, "Fund", "KY" if "Multi" in fund else "US-DE", "ENT-MERIDIAN", "ENT-MERIDIAN"))
    for cp, (lei, name, eid) in COUNTERPARTY_ENTITIES.items():
        parent = {"ENT-GS": "ENT-GSG", "ENT-MS": "ENT-MSG", "ENT-JPMC": "ENT-JPMCG", "ENT-STT": "ENT-STTG"}[eid]
        ent_rows.append((eid, lei, name, "Counterparty", "US", parent, parent))
    ent_rows += [
        ("ENT-GSG", "784F5XWPLTWKTBV3E584", "The Goldman Sachs Group, Inc.", "Counterparty Parent", "US", None, "ENT-GSG"),
        ("ENT-MSG", "IGJSJL3JD5P30I6NJZ34", "Morgan Stanley", "Counterparty Parent", "US", None, "ENT-MSG"),
        ("ENT-JPMCG", "8I5DZWZKVSZI1NUHU748", "JPMorgan Chase & Co.", "Counterparty Parent", "US", None, "ENT-JPMCG"),
        ("ENT-STTG", "549300ZFEEJ2IP5VME73", "State Street Corporation", "Counterparty Parent", "US", None, "ENT-STTG"),
        ("ENT-CITCO", "549300CITCOFUNDSVC01", "Citco Fund Services (Cayman) Ltd", "Administrator", "KY", None, "ENT-CITCO"),
    ]
    for iss, (lei, name, ctry) in ISSUERS.items():
        parent = "ENT-JPMCG" if iss == "ISS-JPM" else iss
        ent_rows.append((iss, lei, name, "Issuer", ctry, None if parent == iss else parent, parent))
    conn.executemany("INSERT INTO v2_entities VALUES (?,?,?,?,?,?,?)", ent_rows)

    # ---------------------------------------------------------------- fund structure
    conn.executemany("INSERT INTO v2_fund_structure VALUES (?,?,?,?,?,?,?,?)", [
        ("FS-MMS", "Meridian Multi-Strat LP", "Master", None, 100.0, "Cayman Islands", "Citco Fund Services", "USD"),
        ("FS-MMS-OFF", "Meridian Multi-Strat Offshore Ltd", "Feeder", "Meridian Multi-Strat LP", 0.0, "Cayman Islands", "Citco Fund Services", "USD"),
        ("FS-MMS-ON", "Meridian Multi-Strat Onshore LP", "Feeder", "Meridian Multi-Strat LP", 0.0, "Delaware", "Citco Fund Services", "USD"),
        ("FS-MGM", "Meridian Global Macro", "Standalone", None, 100.0, "Delaware", "SS&C GlobeOp", "USD"),
        ("FS-MPC", "Meridian Private Credit I", "Closed-end", None, 100.0, "Delaware", "State Street Alternatives", "USD"),
    ])

    # ---------------------------------------------------------------- trade plan per position
    plan = []
    for i, p in enumerate(positions):
        pos_id, fund, strat, cp, sid, qty, avg_cost, fx = p
        mid = add_bdays(date(2026, 4, 1), 12 * i % 90)
        plan.append({"pos": p, "mid": mid})
    shorts = [
        ("Meridian Global Macro", "Macro Equity Hedges", "MS-PB", "SEC-004", -60_000, 236.40),
        ("Meridian Global Macro", "Macro Equity Hedges", "MS-PB", "SEC-005", -600_000, 40.85),
    ]

    # ---------------------------------------------------------------- price history (bridged)
    hist_rows = []
    price_hist: dict[str, dict[date, float]] = {}
    for sid, s in secs.items():
        _, _, _, ac, _, ccy, mkt, prev = s
        vol = SEC_EXT[sid][16]
        anchors = {t_minus_1: prev}
        for pl in plan:
            if pl["pos"][4] == sid:
                anchors[pl["mid"]] = pl["pos"][6]
        if ac == "Private Markets":
            series = {}
            for d in days[:-1]:
                q = (d.month - 1) // 3
                series[d] = prev * (1 + 0.004 * (q - 3)) if d < date(2026, 10, 1) else prev
        else:
            series = _bridge(rng, days[:-1], anchors, vol)
        series[AS_OF] = mkt
        price_hist[sid] = series
        for d, v in series.items():
            hist_rows.append((sid, d, round(v, 6)))
    conn.executemany("INSERT INTO v2_price_history VALUES (?,?,?)", hist_rows)

    fx_hist: dict[str, dict[date, float]] = {"USD": {d: 1.0 for d in days}}
    fx_rows = []
    for ccy in ["EUR", "GBP", "AUD"]:
        series = _bridge(rng, days, {days[0]: FX_START[ccy], AS_OF: FX_NOW[ccy]}, 0.08)
        series[AS_OF] = FX_NOW[ccy]
        fx_hist[ccy] = series
    for ccy, series in fx_hist.items():
        for d, v in series.items():
            fx_rows.append((ccy, d, round(v, 6)))
    conn.executemany("INSERT INTO v2_fx_history VALUES (?,?,?)", fx_rows)

    def px(sid: str, d: date) -> float:
        s = price_hist[sid]
        while d not in s:
            d -= timedelta(days=1)
        return s[d]

    # benchmark sectors
    bench = {"Technology": (0.30, 0.22), "Financials": (0.14, 0.11), "Materials": (0.06, 0.04), "Communication": (0.10, 0.18),
             "Sovereign": (0.20, 0.03), "Credit": (0.20, 0.05)}
    b_rows = []
    for sector, (wt, ytd) in bench.items():
        series = _bridge(rng, days, {days[0]: 100.0, AS_OF: 100.0 * (1 + ytd)}, 0.18 if sector not in ("Sovereign", "Credit") else 0.05)
        for d, v in series.items():
            b_rows.append((sector, d, round(v, 4), wt))
    conn.executemany("INSERT INTO v2_benchmark VALUES (?,?,?,?)", b_rows)

    # ---------------------------------------------------------------- trades
    trades = []
    traders = {"Meridian Multi-Strat LP": "A. Kim", "Meridian Global Macro": "T. Barrett", "Meridian Private Credit I": "C. Osei"}
    tid = [0]

    def add_trade(fund, strat, cp, sid, side, qty_abs, price, d, fx, status="Settled", source="OMS (FIX 4.4)", note="", confirm="Matched"):
        tid[0] += 1
        _, _, _, ac, _, ccy, _, _ = secs[sid]
        sd = _settle(d, ac, ccy)
        st = status
        if status == "Settled" and sd >= AS_OF:
            st = "Pending"
        commission = round(qty_abs * price * fx * (0.0004 if ac == "Equities" else 0.0001), 2)
        trades.append([f"T-{tid[0]:05d}", 1, "Active", fund, strat, cp, sid, side, float(qty_abs), round(price, 6), fx,
                       commission, d, sd, st, traders[fund], source, confirm, _iso(d, 17), _iso(d, 17), note])

    for pl in plan:
        pos_id, fund, strat, cp, sid, qty, avg_cost, _fx = pl["pos"]
        ccy = secs[sid][5]
        mid = pl["mid"]
        lot_dates = [add_bdays(mid, -18), mid, add_bdays(mid, 21)]
        weights = [0.4, 0.35, 0.25]
        fixed = []
        if pos_id == "POS-101":
            fixed.append((12_500.0, round(px(sid, t_minus_1) * 1.001, 4), t_minus_1, "Pending", "Late allocation – block NVDA-1130"))
        rem_qty = qty - sum(f[0] for f in fixed)
        qtys = [round(rem_qty * w) for w in weights]
        qtys[-1] = rem_qty - sum(qtys[:-1])
        raw = [px(sid, d) * (1 + rng.uniform(-0.004, 0.004)) for d in lot_dates]
        target_total = avg_cost * qty - sum(f[0] * f[1] for f in fixed)
        k = target_total / sum(qn * pr for qn, pr in zip(qtys, raw))
        prices = [r * k for r in raw]
        # realised round-trip (earliest lot, relieved first under FIFO)
        if pos_id in ("POS-102", "POS-104", "POS-106", "POS-107", "POS-108", "POS-202", "POS-204", "POS-109", "POS-201"):
            extra = round(qty * (0.15 if pos_id != "POS-201" else 25_000 / qty))
            if pos_id == "POS-201":
                extra = 25_000
            d0 = add_bdays(lot_dates[0], -15)
            if pos_id == "POS-201":
                ds = t_minus_1
            else:
                window = [d for d in days if add_bdays(lot_dates[0], 5) <= d <= add_bdays(t_minus_1, -10)]
                ds = max(window, key=lambda d: px(sid, d) * (1 if qty > 0 else -1)) if window else add_bdays(t_minus_1, -10)
            add_trade(fund, strat, cp, sid, "BUY", extra, px(sid, d0) * k, d0, round(fx_hist[ccy][d0] if d0 in fx_hist[ccy] else FX_NOW[ccy], 6))
            pending_note = "Repo settlement – clearing ahead of internal" if pos_id == "POS-201" else ""
            add_trade(fund, strat, cp, sid, "SELL", extra, px(sid, ds) * (1 + rng.uniform(-0.003, 0.003)), ds,
                      round(fx_hist[ccy].get(ds, FX_NOW[ccy]), 6), note=pending_note)
        for qn, pr, d in zip(qtys, prices, lot_dates):
            add_trade(fund, strat, cp, sid, "BUY", qn, pr, d, round(fx_hist[ccy].get(d, FX_NOW[ccy]), 6))
        for fq, fp, fd, fst, fnote in fixed:
            add_trade(fund, strat, cp, sid, "BUY", fq, fp, fd, 1.0, status=fst, note=fnote, confirm="Unmatched")
    for fund, strat, cp, sid, q_, pr in shorts:
        ccy = secs[sid][5]
        for d, frac in [(date(2026, 10, 7), 0.5), (date(2026, 10, 21), 0.3), (date(2026, 11, 4), 0.2)]:
            add_trade(fund, strat, cp, sid, "SELL SHORT", abs(q_) * frac, pr * (1 + rng.uniform(-0.01, 0.01)), d,
                      round(fx_hist[ccy].get(d, FX_NOW[ccy]), 6))
    # failed settlements (re-tagged in place)
    for t in trades:
        if t[6] == "SEC-003" and t[7] == "BUY" and t[13] < AS_OF:
            pass
    asml_fail_day = date(2026, 11, 24)
    add_trade("Meridian Multi-Strat LP", "Long/Short Equity", "MS-PB", "SEC-003", "BUY", 1_200, 709.80, asml_fail_day, 1.061,
              note="Fail: counterparty short of securities at Euroclear", confirm="Matched")
    trades[-1][14] = "Failed"
    add_trade("Meridian Multi-Strat LP", "Long/Short Equity", "MS-PB", "SEC-003", "SELL", 1_200, 711.20, add_bdays(asml_fail_day, 1), 1.061,
              note="Offsetting allocation (flat)", confirm="Matched")
    trades[-1][14] = "Failed"
    gilt_d = date(2026, 11, 26)
    add_trade("Meridian Global Macro", "Rates Relative Value", "JPM-CLR", "SEC-012", "BUY", 15_000, 97.72, gilt_d, 1.268,
              note="Fail: SSI mismatch – CREST participant ID", confirm="Alleged")
    trades[-1][14] = "Failed"
    add_trade("Meridian Global Macro", "Rates Relative Value", "JPM-CLR", "SEC-012", "SELL", 15_000, 97.80, add_bdays(gilt_d, 2), 1.270,
              note="Offsetting switch leg", confirm="Matched")
    trades[-1][14] = "Failed"
    # intraday trades (T+0)
    add_trade("Meridian Multi-Strat LP", "Long/Short Equity", "GS-PB", "SEC-001", "BUY", 25_000, 142.31, AS_OF, 1.0, source="OMS (FIX 4.4)", confirm="Pending")
    add_trade("Meridian Multi-Strat LP", "Long/Short Equity", "GS-PB", "SEC-006", "SELL", 20_000, 233.92, AS_OF, 1.0, source="OMS (FIX 4.4)", confirm="Pending")
    add_trade("Meridian Global Macro", "Rates Relative Value", "JPM-CLR", "SEC-009", "BUY", 50_000, 99.09, AS_OF, 1.0, source="Tradeweb", confirm="Pending")
    conn.executemany("INSERT INTO v2_trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", trades)
    hist = []
    for t in trades:
        snap = dict(zip(["trade_id", "version", "status", "fund", "strategy", "counterparty_id", "sec_id", "side", "quantity",
                         "price", "fx_rate", "commission", "trade_date", "settle_date", "settle_status", "trader", "source",
                         "confirm_status", "created_at", "updated_at", "note"], t))
        hist.append((t[0], 1, "NEW", json.dumps(snap, default=str), snap["trader"], snap["created_at"]))
    # bitemporal amendment: NVDA lot quantity corrected after the fact
    nv = next(t for t in trades if t[6] == "SEC-001" and t[7] == "BUY" and t[12] < date(2026, 11, 1))
    orig = dict(zip(["trade_id", "version", "status", "fund", "strategy", "counterparty_id", "sec_id", "side", "quantity", "price",
                     "fx_rate", "commission", "trade_date", "settle_date", "settle_status", "trader", "source", "confirm_status",
                     "created_at", "updated_at", "note"], nv))
    hist[[h[0] for h in hist].index(nv[0])] = (nv[0], 1, "NEW", json.dumps({**orig, "quantity": orig["quantity"] + 8_000}, default=str),
                                                orig["trader"], orig["created_at"])
    hist.append((nv[0], 2, "AMEND", json.dumps({**orig, "version": 2}, default=str), "M. Chen", _iso(t_minus_1 - timedelta(days=3), 9)))
    conn.execute("UPDATE v2_trades SET version = 2, note = 'Amended: allocation quantity corrected (-8,000)' WHERE trade_id = ?", [nv[0]])
    conn.executemany("INSERT INTO v2_trade_history VALUES (?,?,?,?,?,?)", hist)

    # ---------------------------------------------------------------- investors + capital
    investors = [
        ("INV-101", "Aurora Sovereign Wealth Fund", "Sovereign Wealth", "Meridian Multi-Strat LP", "Meridian Multi-Strat Offshore Ltd", "Class A", "USD", 2.0, 20.0, None, "UAE"),
        ("INV-102", "Pacific Teachers Pension Plan", "Pension", "Meridian Multi-Strat LP", "Meridian Multi-Strat Offshore Ltd", "Class B (Founders)", "USD", 1.5, 15.0, None, "Canada"),
        ("INV-103", "Harbourview Family Office", "Family Office", "Meridian Multi-Strat LP", "Meridian Multi-Strat Onshore LP", "Class A", "USD", 2.0, 20.0, None, "US"),
        ("INV-104", "Kestrel University Endowment", "Endowment", "Meridian Multi-Strat LP", "Meridian Multi-Strat Onshore LP", "Class A", "USD", 2.0, 20.0, None, "US"),
        ("INV-105", "Northbridge Insurance AG", "Insurance", "Meridian Multi-Strat LP", "Meridian Multi-Strat Offshore Ltd", "Class E (EUR Hedged)", "EUR", 2.0, 20.0, None, "Switzerland"),
        ("INV-106", "Summit Fund of Funds", "Fund of Funds", "Meridian Multi-Strat LP", "Meridian Multi-Strat Offshore Ltd", "Class A", "USD", 2.0, 20.0, None, "Cayman"),
        ("INV-201", "Aurora Sovereign Wealth Fund", "Sovereign Wealth", "Meridian Global Macro", None, "Class A", "USD", 2.0, 20.0, None, "UAE"),
        ("INV-202", "Coastal Superannuation Fund", "Superannuation", "Meridian Global Macro", None, "Class A", "USD", 1.75, 17.5, None, "Australia"),
        ("INV-203", "Ridgeline Capital Partners", "Fund of Funds", "Meridian Global Macro", None, "Class A", "USD", 2.0, 20.0, None, "US"),
        ("INV-204", "Granite Charitable Foundation", "Foundation", "Meridian Global Macro", None, "Class G (GBP Hedged)", "GBP", 2.0, 20.0, None, "UK"),
        ("INV-301", "Pacific Teachers Pension Plan", "Pension", "Meridian Private Credit I", None, "LP Interest", "USD", 1.25, 15.0, 50_000_000.0, "Canada"),
        ("INV-302", "Coastal Superannuation Fund", "Superannuation", "Meridian Private Credit I", None, "LP Interest", "USD", 1.25, 15.0, 30_000_000.0, "Australia"),
        ("INV-303", "Harbourview Family Office", "Family Office", "Meridian Private Credit I", None, "LP Interest", "USD", 1.25, 15.0, 20_000_000.0, "US"),
    ]
    conn.executemany("INSERT INTO v2_investors VALUES (?,?,?,?,?,?,?,?,?,?,?)", investors)
    cap = [
        ("INV-101", "Subscription", INCEPTION, 90e6), ("INV-102", "Subscription", INCEPTION, 80e6),
        ("INV-103", "Subscription", INCEPTION, 35e6), ("INV-104", "Subscription", INCEPTION, 45e6),
        ("INV-105", "Subscription", INCEPTION, 60e6), ("INV-106", "Subscription", INCEPTION, 30e6),
        ("INV-104", "Subscription", date(2026, 6, 1), 15e6), ("INV-106", "Redemption", date(2026, 9, 30), -10e6),
        ("INV-201", "Subscription", INCEPTION, 100e6), ("INV-202", "Subscription", INCEPTION, 80e6),
        ("INV-203", "Subscription", INCEPTION, 50e6), ("INV-204", "Subscription", INCEPTION, 40e6),
        ("INV-202", "Subscription", date(2026, 12, 1), 12e6), ("INV-203", "Redemption", date(2026, 12, 31), -8e6),
    ]
    for inv, frac_date, frac in [(None, INCEPTION, 0.40), (None, date(2026, 4, 1), 0.25), (None, date(2026, 8, 3), 0.20)]:
        for iid, c in [("INV-301", 50e6), ("INV-302", 30e6), ("INV-303", 20e6)]:
            cap.append((iid, "Capital Call", frac_date, c * frac))
    for iid, c in [("INV-301", 50e6), ("INV-302", 30e6), ("INV-303", 20e6)]:
        cap.append((iid, "Distribution", date(2026, 10, 15), -c * 0.03))
    cap_rows = []
    for n, (iid, typ, d, amt) in enumerate(cap, start=1):
        fund = next(i[3] for i in investors if i[0] == iid)
        status = "Settled" if d <= AS_OF else "Pending"
        note = "Dealing day notice received" if status == "Pending" else ""
        cap_rows.append((f"CAP-{n:04d}", iid, fund, typ, d, amt, status, note))
    conn.executemany("INSERT INTO v2_capital_activity VALUES (?,?,?,?,?,?,?,?)", cap_rows)

    # ---------------------------------------------------------------- corporate actions
    src = lambda a, b, c: json.dumps([{"vendor": "Bloomberg", "value": a}, {"vendor": "Refinitiv", "value": b}, {"vendor": "DTCC/SIX", "value": c}])  # noqa: E731
    ca = [
        ("CA-0001", "SEC-004", "Cash Dividend", "JPM quarterly dividend USD 1.25", date(2026, 10, 6), date(2026, 10, 6), date(2026, 10, 31), 1.25, None, "USD", "Processed", False, None, None, src("1.25", "1.25", "1.25"), "Golden (3/3 agree)", 0.0),
        ("CA-0002", "SEC-002", "Cash Dividend", "MSFT quarterly dividend USD 0.83", date(2026, 11, 19), date(2026, 11, 19), date(2026, 12, 10), 0.83, None, "USD", "Processed", False, None, None, src("0.83", "0.83", "0.83"), "Golden (3/3 agree)", 0.0),
        ("CA-0003", "SEC-006", "Cash Dividend", "AAPL quarterly dividend USD 0.26", date(2026, 11, 9), date(2026, 11, 9), date(2026, 11, 12), 0.26, None, "USD", "Processed", False, None, None, src("0.26", "0.26", "0.26"), "Golden (3/3 agree)", 0.0),
        ("CA-0004", "SEC-005", "Cash Dividend", "BHP interim dividend AUD 0.3667 (fully franked)", date(2026, 11, 27), date(2026, 11, 27), date(2026, 12, 1), 0.3667, None, "AUD", "Pending", False, None, None, src("0.3667", "0.3667", "0.3700"), "Golden (2/3 agree – SIX variance)", 0.0),
        ("CA-0005", "SEC-003", "Stock Split", "ASML 3-for-1 forward stock split", date(2026, 12, 8), date(2026, 12, 7), date(2026, 12, 8), None, 3.0, "EUR", "Scheduled", False, None, None, src("3:1", "3:1", "3:1"), "Golden (3/3 agree)", 0.0),
        ("CA-0006", "SEC-011", "Tender Offer", "Charter 5.75% 2031 – issuer tender at 96.50 + 3.00 early premium", date(2026, 12, 5), date(2026, 12, 4), date(2026, 12, 9), 99.50, None, "USD", "Election Required", True, date(2026, 12, 5), None, src("99.50", "99.50", "99.50"), "Golden (3/3 agree)", 0.0),
        ("CA-0007", "SEC-009", "Coupon", "UST 4.25% semi-annual coupon", date(2026, 11, 14), date(2026, 11, 14), date(2026, 11, 16), 2.125, None, "USD", "Processed", False, None, None, src("2.125", "2.125", "2.125"), "Golden (3/3 agree)", 0.0),
        ("CA-0008", "SEC-010", "Coupon", "Apple 4.65% 2033 semi-annual coupon", date(2026, 11, 9), date(2026, 11, 9), date(2026, 11, 10), 2.325, None, "USD", "Processed", False, None, None, src("2.325", "2.325", "2.325"), "Golden (3/3 agree)", 0.0),
        ("CA-0009", "SEC-018", "PIK Interest", "Northstar mezz – 2.0% PIK capitalisation", date(2026, 12, 31), date(2026, 12, 31), date(2026, 12, 31), 2.0, None, "USD", "Scheduled", False, None, None, src("2.0%", "n/a", "n/a"), "Single source (agent notice)", 0.0),
        ("CA-0010", "SEC-008", "Cash Dividend", "TSM ADR quarterly dividend USD 0.70 (21% TW withholding)", date(2026, 12, 11), date(2026, 12, 11), date(2027, 1, 8), 0.70, None, "USD", "Announced", False, None, None, src("0.70", "0.70", "0.70"), "Golden (3/3 agree)", 21.0),
    ]
    conn.executemany("INSERT INTO v2_ca_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", ca)

    # ---------------------------------------------------------------- accounts / cash recon
    accts = [
        ("ACC-MMS-GS", "Meridian Multi-Strat LP", "Goldman Sachs Prime", "ENT-GS", "Prime Brokerage", "USD", "Active"),
        ("ACC-MMS-MS", "Meridian Multi-Strat LP", "Morgan Stanley Prime", "ENT-MS", "Prime Brokerage", "USD", "Active"),
        ("ACC-MMS-JPM", "Meridian Multi-Strat LP", "J.P. Morgan Clearing", "ENT-JPMC", "Clearing / Margin", "USD", "Active"),
        ("ACC-MMS-AUD", "Meridian Multi-Strat LP", "J.P. Morgan Clearing", "ENT-JPMC", "Cash (AUD)", "AUD", "Active"),
        ("ACC-MGM-JPM", "Meridian Global Macro", "J.P. Morgan Clearing", "ENT-JPMC", "Clearing / Margin", "USD", "Active"),
        ("ACC-MGM-MS", "Meridian Global Macro", "Morgan Stanley Prime", "ENT-MS", "Prime Brokerage", "USD", "Active"),
        ("ACC-MGM-GS", "Meridian Global Macro", "Goldman Sachs Prime", "ENT-GS", "Prime Brokerage", "USD", "Active"),
        ("ACC-MPC-STT", "Meridian Private Credit I", "State Street Custody", "ENT-STT", "Custody", "USD", "Active"),
        ("ACC-MPC-OPS", "Meridian Private Credit I", "State Street Custody", "ENT-STT", "Operating (Capital Calls)", "USD", "Active"),
    ]
    conn.executemany("INSERT INTO v2_accounts VALUES (?,?,?,?,?,?,?)", accts)
    led, stm = [], []
    n = [0, 0]

    def L(fund, acct, d, amt, ccy, cat, ref, desc, status="Expected"):
        n[0] += 1
        led.append((f"CL-{n[0]:05d}", fund, acct, d, amt, ccy, cat, ref, desc, status))
        return f"CL-{n[0]:05d}"

    def S(acct, d, amt, ccy, ref, narr):
        n[1] += 1
        stm.append([f"ST-{n[1]:05d}", acct, d, amt, ccy, ref, narr, None, "Unmatched", None, None])

    d1, d2, d3 = date(2026, 11, 26), date(2026, 11, 27), date(2026, 11, 30)
    L("Meridian Multi-Strat LP", "ACC-MMS-GS", d1, -1_842_310.50, "USD", "Trade Settlement", "T-NVDA-1125", "BUY NVDA 13,000 @ 141.72")
    S("ACC-MMS-GS", d1, -1_842_310.50, "USD", "GSCO25112601", "DVP PURCH NVIDIA CORP")
    L("Meridian Multi-Strat LP", "ACC-MMS-GS", d2, 4_118_220.00, "USD", "Trade Settlement", "T-AAPL-1126", "SELL AAPL 17,600 @ 233.99")
    S("ACC-MMS-GS", d2, 4_118_220.00, "USD", "GSCO25112702", "DVP SALE APPLE INC")
    L("Meridian Multi-Strat LP", "ACC-MMS-GS", d2, -48_210.33, "USD", "Financing", "FIN-NOV-GS", "November debit financing accrual")
    S("ACC-MMS-GS", d2, -48_209.97, "USD", "GSCO-FIN-1127", "INT CHARGE NOV")
    a = L("Meridian Multi-Strat LP", "ACC-MMS-MS", d3, -612_400.00, "USD", "Trade Settlement", "T-JPM-1127A", "BUY JPM 2,500 (alloc 1/3)")
    b = L("Meridian Multi-Strat LP", "ACC-MMS-MS", d3, -489_920.00, "USD", "Trade Settlement", "T-JPM-1127B", "BUY JPM 2,000 (alloc 2/3)")
    c = L("Meridian Multi-Strat LP", "ACC-MMS-MS", d3, -367_440.00, "USD", "Trade Settlement", "T-JPM-1127C", "BUY JPM 1,500 (alloc 3/3)")
    S("ACC-MMS-MS", d3, -1_469_760.00, "USD", "MSCO-NET-1130", "NET DVP SETTLEMENT JPMORGAN CHASE 3 TRADES")
    L("Meridian Multi-Strat LP", "ACC-MMS-JPM", d3, -2_250_000.00, "USD", "Margin", "MC-JPM-1130", "Variation margin call – SPX options")
    S("ACC-MMS-JPM", d3, -2_250_000.00, "USD", "JPMS-VM-1130", "VARIATION MARGIN OUT")
    L("Meridian Multi-Strat LP", "ACC-MMS-GS", d3, -18_400.00, "USD", "Fees", "COMM-NOV", "Execution commissions Nov")
    S("ACC-MMS-GS", d3, -19_150.00, "USD", "GSCO-COMM-1130", "COMMISSION + SEC FEE")
    S("ACC-MMS-AUD", AS_OF, 227_377.00, "AUD", "JPMS-DIV-BHP", "DIV BHP GROUP LTD INTERIM 0.3667 X 620000")
    L("Meridian Global Macro", "ACC-MGM-JPM", d1, 1_381_250.00, "USD", "Coupon", "CPN-UST-1116", "UST 4.25% coupon (aged)")
    S("ACC-MGM-JPM", date(2026, 11, 16), 1_381_250.00, "USD", "JPMS-CPN-1116", "CPN US TREASURY 4.25 11/34")
    L("Meridian Global Macro", "ACC-MGM-MS", d2, -412_000.00, "USD", "Securities Lending", "SBL-NOV", "Stock borrow fees – JPM/BHP shorts")
    S("ACC-MGM-MS", d2, -412_000.00, "USD", "MSCO-SBL-1127", "STOCK BORROW FEES NOV")
    L("Meridian Global Macro", "ACC-MGM-MS", d3, 2_412_800.00, "USD", "Trade Settlement", "T-UST-1130", "SELL UST10Y 25,000 – repo leg")
    L("Meridian Private Credit I", "ACC-MPC-STT", d3, 412_500.00, "USD", "Interest", "INT-APEX-Q4", "Apex TL-B quarterly interest")
    S("ACC-MPC-STT", d3, 412_500.00, "USD", "STT-INT-APEX", "INTEREST APEX CLOUD TLB")
    L("Meridian Private Credit I", "ACC-MPC-OPS", d2, -95_000.00, "USD", "Fees", "ADMIN-Q4", "Administrator fee Q4")
    S("ACC-MPC-OPS", d2, -95_000.00, "USD", "STT-FEE-ADM", "ADMIN FEE STATE STREET ALT")
    S("ACC-MPC-OPS", d3, -3_250.00, "USD", "STT-WIRE-FEE", "WIRE FEES NOV")
    conn.executemany("INSERT INTO v2_cash_ledger VALUES (?,?,?,?,?,?,?,?,?,?)", led)
    conn.executemany("INSERT INTO v2_bank_statement VALUES (?,?,?,?,?,?,?,?,?,?,?)", stm)

    # ---------------------------------------------------------------- SSIs / derivative events
    conn.executemany("INSERT INTO v2_ssi VALUES (?,?,?,?,?,?,?,?,?)", [
        ("SSI-001", "GS-PB", "Equities", "USD", "GSCOUS33XXX", "DTC 0005 / 044-55821", "DTCYUS33", "Verified", date(2026, 10, 2)),
        ("SSI-002", "MS-PB", "Equities", "USD", "MSNYUS33XXX", "DTC 0015 / 038-11902", "DTCYUS33", "Verified", date(2026, 9, 15)),
        ("SSI-003", "MS-PB", "Equities", "EUR", "MSLNGB2XXXX", "Euroclear 21547", "MGTCBEBE", "Verified", date(2026, 8, 20)),
        ("SSI-004", "JPM-CLR", "Fixed Income", "USD", "CHASUS33XXX", "FED 021000021 / 7781", "FRNYUS33", "Verified", date(2026, 11, 3)),
        ("SSI-005", "JPM-CLR", "Fixed Income", "GBP", "CHASGB2LXXX", "CREST 3HJAA", "CRSTGB22", "Mismatch", date(2026, 5, 12)),
        ("SSI-006", "JPM-CLR", "Equities", "AUD", "CHASAU2XXXX", "CHESS 20183", "XASXAU2S", "Verified", date(2026, 7, 1)),
        ("SSI-007", "STT-CUST", "Private Markets", "USD", "SBOSUS33XXX", "Acct 110-77452", "Physical", "Verified", date(2026, 6, 30)),
        ("SSI-008", "GS-PB", "Derivatives", "USD", "GSCOUS33XXX", "OTC Collateral 5502", "N/A", "Pending Callback", date(2026, 11, 28)),
    ])
    conn.executemany("INSERT INTO v2_deriv_events VALUES (?,?,?,?,?,?,?)", [
        ("DE-001", "SEC-013", "Expiry / Exercise", date(2026, 12, 18), "SPX Dec-26 6200C expiry – auto-exercise if ITM (cash-settled AM)", 0.0, "Upcoming"),
        ("DE-002", "SEC-014", "Quarterly Coupon", date(2026, 12, 21), "CDX IG S43 quarterly premium (100bp running) – IMM date", -1_050_000.0, "Upcoming"),
        ("DE-003", "SEC-016", "Equity Reset", date(2026, 12, 15), "TRS monthly reset – performance leg settlement + SOFR+65 financing", 1_020_000.0, "Upcoming"),
        ("DE-004", "SEC-015", "Maturity / Fixing", date(2027, 2, 26), "EUR/USD 3M forward maturity – delivery of EUR 25m", 0.0, "Upcoming"),
        ("DE-005", "SEC-016", "Equity Reset", date(2026, 11, 16), "TRS monthly reset (Nov) – settled", 640_250.0, "Settled"),
        ("DE-006", "SEC-014", "Index Roll", date(2027, 3, 20), "CDX IG roll S43 → S45 (on-the-run)", 0.0, "Planned"),
    ])

    # ---------------------------------------------------------------- treasury reference
    conn.executemany("INSERT INTO v2_margin_statements VALUES (?,?,?,?,?)", [
        ("GS-PB", date(2026, 11, 30), 0.0, 2_150_000.0, "Concentration add-on applied to NVDA (>20% of GMV)"),
        ("MS-PB", date(2026, 11, 30), 0.0, 180_000.0, "Short liquidity add-on BHP"),
        ("JPM-CLR", date(2026, 11, 30), 0.0, -1_420_000.0, "Cross-margin offset CDX/UST recognised"),
        ("STT-CUST", date(2026, 11, 30), 0.0, 0.0, "Custody – no margin"),
    ])
    conn.executemany("INSERT INTO v2_csa_terms VALUES (?,?,?,?,?,?,?,?)", [
        ("GS-PB", "ISDA 2002 / CSA (NY law)", 0.0, 250_000.0, 5_000_000.0, "Goldman Sachs", "13:00 NY", "Seeded"),
        ("MS-PB", "ISDA 2002 / CSA (NY law)", 0.0, 500_000.0, 2_500_000.0, "Morgan Stanley", "12:00 NY", "Seeded"),
        ("JPM-CLR", "FIA Cleared Derivatives Addendum", 0.0, 100_000.0, 0.0, "CCP / FCM", "10:00 NY", "Seeded"),
        ("STT-CUST", "Global Custody Agreement", 0.0, 0.0, 0.0, "n/a", "n/a", "Seeded"),
    ])
    sched = []
    for cp, hc in [("GS-PB", (0, 2, 4, 15, None)), ("MS-PB", (0, 2, 5, 18, None)), ("JPM-CLR", (0, 1.5, 3, None, None)), ("STT-CUST", (None, None, None, None, None))]:
        for at, h in zip(["Cash (USD)", "US Treasuries", "G10 Sovereign (non-USD)", "Equities (Large Cap)", "IG Corporate"], hc):
            sched.append((cp, at, h is not None, h if h is not None else 100.0))
        sched.append((cp, "IG Corporate", cp in ("GS-PB", "MS-PB"), 8.0 if cp in ("GS-PB", "MS-PB") else 100.0))
    sched = [s for s in sched if not (s[1] == "IG Corporate" and s[3] == 100.0 and s[0] in ("GS-PB", "MS-PB"))]
    conn.executemany("INSERT INTO v2_collateral_schedule VALUES (?,?,?,?)", sched)
    conn.executemany("INSERT INTO v2_borrow VALUES (?,?,?,?,?,?,?)", [
        ("SEC-001", 8_500_000, 25, 430, False, 12.0, "Low"), ("SEC-002", 6_000_000, 25, 430, False, 8.0, "Low"),
        ("SEC-003", 450_000, 45, 300, False, 22.0, "Low"), ("SEC-004", 2_200_000, 30, 425, False, 15.0, "Low"),
        ("SEC-005", 900_000, 185, 270, True, 78.0, "Elevated"), ("SEC-006", 9_000_000, 25, 430, False, 6.0, "Low"),
        ("SEC-007", 1_800_000, 40, 415, False, 19.0, "Low"), ("SEC-008", 600_000, 95, 360, False, 41.0, "Moderate"),
    ])
    conn.executemany("INSERT INTO v2_locates VALUES (?,?,?,?,?,?,?,?,?,?)", [
        ("LOC-0001", "SEC-005", "Meridian Global Macro", 600_000, "a.kim", "Approved", 600_000, 185, _iso(date(2026, 10, 6), 13), "MS-PB"),
        ("LOC-0002", "SEC-004", "Meridian Global Macro", 60_000, "a.kim", "Approved", 60_000, 30, _iso(date(2026, 10, 6), 13), "MS-PB"),
        ("LOC-0003", "SEC-008", "Meridian Multi-Strat LP", 250_000, "a.kim", "Partial", 180_000, 95, _iso(date(2026, 11, 28), 14), "GS-PB"),
    ])
    conn.executemany("INSERT INTO v2_hedges VALUES (?,?,?,?,?,?,?,?)", [
        ("SC-MMS-E", "Meridian Multi-Strat LP", "Class E (EUR Hedged)", "EUR", 61_800_000.0, 1.0, date(2026, 12, 31), "INV-105"),
        ("SC-MGM-G", "Meridian Global Macro", "Class G (GBP Hedged)", "GBP", 38_400_000.0, 1.0, date(2026, 12, 31), "INV-204"),
    ])
    conn.executemany("INSERT INTO v2_payments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("PAY-0001", "Meridian Multi-Strat LP", "Citco Fund Services (Cayman)", "CITCKYKYXXX", "KY12 CITC 0000 4455 21", 182_500.0, "USD", "Q4 administration fee", date(2026, 11, 20), "Released", "d.nguyen", "l.okafor", _iso(date(2026, 11, 19), 15), None),
        ("PAY-0002", "Meridian Global Macro", "Ridgeline Capital Partners", "CHASUS33XXX", "US33 0021 0000 7781 4410", 8_000_000.0, "USD", "Redemption proceeds (31-Dec dealing)", date(2026, 12, 31), "Draft", "d.nguyen", None, _iso(date(2026, 11, 30), 10), None),
    ])

    # ---------------------------------------------------------------- compliance
    conn.executemany("INSERT INTO v2_compliance_rules VALUES (?,?,?,?,?,?,?,?,?,?)", [
        ("CR-001", "Single issuer concentration", "issuer_concentration", "ALL_FUNDS", None, 15.0, 90.0, "Hard", "No single issuer (look-through equity + debt via entity master) > 15% of fund NAV.", True),
        ("CR-002", "Firm-wide issuer aggregation", "firm_issuer", "FIRM", None, 12.0, 85.0, "Soft", "Aggregated exposure to any issuer across all Meridian funds ≤ 12% of firm AUM.", True),
        ("CR-003", "Technology sector cap", "sector_concentration", "Meridian Multi-Strat LP", "Technology", 55.0, 90.0, "Hard", "Technology sector exposure (incl. synthetic TRS) ≤ 55% of NAV per IMA schedule 2.", True),
        ("CR-004", "Gross leverage", "gross_leverage", "ALL_FUNDS", None, 2.0, 90.0, "Hard", "Gross market exposure ≤ 2.0x NAV (prospectus §7.3).", True),
        ("CR-005", "Restricted list", "restricted_list", "ALL_FUNDS", None, 0.0, 100.0, "Hard", "No new purchases of securities on the firm restricted / watch list.", True),
        ("CR-006", "Prime broker concentration", "counterparty_concentration", "ALL_FUNDS", None, 65.0, 90.0, "Soft", "No single prime broker / FCM to hold > 60% of fund gross exposure.", True),
        ("CR-007", "5-day liquidity floor", "liquidity_floor", "Meridian Multi-Strat LP", None, 70.0, 110.0, "Soft", "≥ 70% of NAV liquidatable within 5 business days at 20% ADV.", True),
        ("CR-008", "Thermal coal exclusion (ESG)", "esg_exclusion", "Meridian Multi-Strat LP", "thermal_coal_pct", 10.0, 100.0, "Soft", "Exclude issuers with > 10% revenue from thermal coal (Art. 8 SFDR commitment).", True),
        ("CR-009", "Single borrower limit", "issuer_concentration", "Meridian Private Credit I", None, 60.0, 90.0, "Hard", "Private credit single-borrower exposure ≤ 60% of committed capital deployment.", True),
        ("CR-010", "Short exposure cap", "short_exposure", "Meridian Global Macro", None, 25.0, 90.0, "Soft", "Gross short exposure ≤ 25% of NAV.", True),
        ("CR-011", "Minimum cash buffer", "min_cash", "ALL_FUNDS", None, 2.0, 100.0, "Soft", "Unencumbered cash ≥ 2% of NAV.", True),
    ])
    conn.executemany("INSERT INTO v2_restricted_list VALUES (?,?,?,?,?)", [
        ("SEC-007", "Wall-crossed: deal team in possession of MNPI (project LANTERN)", "No new buys", "r.alvarez", _iso(date(2026, 11, 28), 9)),
        ("SEC-011", "Issuer tender – firm acting as dealer-manager affiliate", "Watch list", "r.alvarez", _iso(date(2026, 11, 20), 9)),
    ])

    # ---------------------------------------------------------------- bitemporal price records
    bt = []
    corrections = {
        ("SEC-011", t_minus_1): (95.10, "Markit", "EOD composite later corrected – stale quote excluded"),
        ("SEC-017", t_minus_1): (99.50, "Internal DCF", "Valuation committee restated discount rate +50bp"),
        ("SEC-016", add_bdays(t_minus_1, -1)): (103.10, "Counterparty Mark", "Counterparty re-struck basket after dividend adjustment"),
    }
    for sid in secs:
        for d in days[-11:-1]:
            final = round(price_hist[sid][d], 4)
            if (sid, d) in corrections:
                orig, srcn, reason = corrections[(sid, d)]
                bt.append((sid, d, orig, _iso(d, 22), srcn, "Original EOD load"))
                bt.append((sid, d, final, _iso(d + timedelta(days=2) if d.weekday() < 4 else d + timedelta(days=3), 10), srcn, reason))
            else:
                bt.append((sid, d, final, _iso(d, 22), "EOD", "Original EOD load"))
    conn.executemany("INSERT INTO v2_bt_prices VALUES (?,?,?,?,?,?)", bt)

    # ---------------------------------------------------------------- connectors + runs
    connectors = [
        ("CN-GS-POS", "Goldman Sachs Prime – EOD positions", "Goldman Sachs", "GS-PB", "SFTP (PGP)", "CSV (GS Custom v3)", "external_feeds", "Daily 21:30 ET", "22:30 ET", "Healthy", None, "m.chen"),
        ("CN-MS-POS", "Morgan Stanley Prime – positions API", "Morgan Stanley", "MS-PB", "REST API (OAuth2)", "JSON (Matrix v2)", "external_feeds", "Hourly", "60 min", "Degraded", None, "m.chen"),
        ("CN-JPM-POS", "J.P. Morgan Clearing – positions", "J.P. Morgan", "JPM-CLR", "SFTP", "Pipe-delimited (Athena)", "external_feeds", "Daily 20:00 ET", "21:00 ET", "Healthy", None, "m.chen"),
        ("CN-STT-535", "State Street – custody holdings", "State Street", "STT-CUST", "SWIFT FIN", "MT535", "external_feeds", "Daily 19:00 ET", "20:00 ET", "Healthy", None, "m.chen"),
        ("CN-BBG-PX", "Bloomberg BVAL – pricing", "Bloomberg", None, "Data License API", "BVAL Per Security", "v2_vendor_prices", "Every 15 min", "30 min", "Healthy", None, "s.patel"),
        ("CN-CITCO-NAV", "Citco – administrator NAV", "Citco", None, "SFTP", "XLSX → CSV", "v2_admin_nav", "Daily 07:00 ET (T+1)", "09:00 ET", "Healthy", None, "s.patel"),
        ("CN-BANK-053", "Bank statements – camt.053", "Multi-bank", None, "SWIFT / EBICS", "ISO 20022 camt.053", "v2_bank_statement", "Intraday", "2h", "Healthy", None, "l.okafor"),
    ]
    conn.executemany("INSERT INTO v2_connectors VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", connectors)
    runs = []
    rn = 0
    for back in range(14, 0, -1):
        d = add_bdays(AS_OF, -back)
        for c in connectors:
            rn += 1
            rows_in = {"CN-BBG-PX": 18, "CN-CITCO-NAV": 3, "CN-BANK-053": 14}.get(c[0], 6)
            status, msg, rej = "Success", "Loaded and validated", 0
            if c[0] == "CN-MS-POS" and back == 1:
                status, msg = "Failed", "HTTP 401 – OAuth token expired; auto-retry succeeded 00:42"
            elif c[0] == "CN-JPM-POS" and back == 4:
                status, msg, rej = "Partial", "1 row rejected: unknown security identifier 'CDXIG43-5Y'", 1
            elif c[0] == "CN-CITCO-NAV" and back == 2:
                status, msg = "Late", "File arrived 09:47 ET (SLA 09:00 ET)"
            runs.append((f"RUN-{rn:05d}", c[0], _iso(d, 22), rng.randint(380, 4200), rows_in, rows_in - rej, rej, status, msg))
    conn.executemany("INSERT INTO v2_ingestion_runs VALUES (?,?,?,?,?,?,?,?,?)", runs)
    maps = {
        "CN-GS-POS": [("ACCT_NAME", "fund", "lookup(account→fund)"), ("SEDOL_OR_ISIN", "sec_id", "xref(ISIN→sec_id)"),
                      ("SETTLED_QTY", "ext_quantity", "to_decimal"), ("CLOSE_PX", "ext_price", "to_decimal"),
                      ("CCY", "currency", "upper"), ("ACCR_DIV", "ext_cash_impact_usd", "fx_to_usd")],
        "CN-MS-POS": [("accountName", "fund", "lookup(account→fund)"), ("cusip", "sec_id", "xref(CUSIP→sec_id)"),
                      ("quantity.settled", "ext_quantity", "jsonpath"), ("price.close", "ext_price", "jsonpath"),
                      ("cashImpact.usd", "ext_cash_impact_usd", "jsonpath")],
        "CN-JPM-POS": [("FUND_CD", "fund", "lookup(code→fund)"), ("SEC_ID", "sec_id", "xref(ticker→sec_id)"),
                       ("QTY", "ext_quantity", "to_decimal"), ("MKT_PX", "ext_price", "to_decimal")],
        "CN-STT-535": [(":97A::SAFE//", "account", "swift_tag"), (":35B:ISIN", "sec_id", "xref(ISIN→sec_id)"),
                       (":93B::AGGR//UNIT/", "ext_quantity", "swift_qty"), (":90B::MRKT//ACTU/", "ext_price", "swift_price")],
        "CN-BBG-PX": [("ID_ISIN", "sec_id", "xref(ISIN→sec_id)"), ("PX_LAST", "price", "to_decimal"), ("LAST_UPDATE_DT", "price_ts", "to_timestamp")],
        "CN-CITCO-NAV": [("Fund Name", "fund", "lookup(name→fund)"), ("NAV Date", "nav_date", "to_date"), ("Net Assets", "admin_nav", "to_decimal")],
        "CN-BANK-053": [("Ntry/Amt", "amount", "signed(CdtDbtInd)"), ("Ntry/ValDt", "value_date", "to_date"), ("NtryDtls/RmtInf", "narrative", "trim")],
    }
    conn.executemany("INSERT INTO v2_mappings VALUES (?,?,?,?)", [(k, *m) for k, v in maps.items() for m in v])

    # ---------------------------------------------------------------- vendor prices + waterfall
    vp = []
    for sid, s in secs.items():
        ac, mkt = s[3], s[6]
        srcs = {"Equities": ["Bloomberg BVAL", "Refinitiv", "ICE Data"], "Fixed Income": ["ICE Data", "Bloomberg BVAL", "Markit"],
                "Derivatives": ["Counterparty Mark", "Markit", "Bloomberg BVAL"], "Private Markets": ["Internal Valuation", "Third-Party Valuation"]}[ac]
        for i, sname in enumerate(srcs):
            dev = 0 if i == 0 else rng.uniform(-0.003, 0.003)
            if sid == "SEC-011" and sname == "Markit":
                dev = 0.0185
            if sid == "SEC-016" and sname == "Markit":
                dev = -0.0122
            if sid == "SEC-003" and sname == "Refinitiv":
                dev = -0.009
            ts = _iso(AS_OF, 21) if not (sid in ("SEC-011", "SEC-017") and i == 0) else _iso(date(2026, 11, 28), 21)
            vp.append((sid, sname, round(mkt * (1 + dev), 4), ts))
    conn.executemany("INSERT INTO v2_vendor_prices VALUES (?,?,?,?)", vp)
    conn.executemany("INSERT INTO v2_price_waterfall VALUES (?,?,?)", [
        ("Equities", 1, "Bloomberg BVAL"), ("Equities", 2, "Refinitiv"), ("Equities", 3, "ICE Data"),
        ("Fixed Income", 1, "ICE Data"), ("Fixed Income", 2, "Bloomberg BVAL"), ("Fixed Income", 3, "Markit"),
        ("Derivatives", 1, "Counterparty Mark"), ("Derivatives", 2, "Markit"), ("Derivatives", 3, "Bloomberg BVAL"),
        ("Private Markets", 1, "Internal Valuation"), ("Private Markets", 2, "Third-Party Valuation"),
    ])
    conn.executemany("INSERT INTO v2_price_challenges VALUES (?,?,?,?,?,?,?,?,?)", [
        ("PCH-0001", "SEC-011", "Markit", round(secs["SEC-011"][6] * 1.0185, 4), secs["SEC-011"][6], "Composite includes stale dealer runs; requesting re-strike", "Sent to vendor", "s.patel", _iso(date(2026, 11, 30), 14)),
        ("PCH-0002", "SEC-016", "Counterparty Mark", 104.25, 103.40, "Basket dividend adjustment not reflected", "Vendor responded – under review", "m.chen", _iso(date(2026, 11, 27), 11)),
    ])

    # ---------------------------------------------------------------- DQ rules / runs / contracts
    dq = [
        ("DQV-001", "Positions reference valid securities", "v2_trades", "Integrity", "Critical",
         "SELECT * FROM v2_trades t LEFT JOIN securities s ON t.sec_id = s.sec_id WHERE s.sec_id IS NULL", "Every trade must reference a Security Master record.", "Data Governance", True, "system"),
        ("DQV-002", "Settlement date ≥ trade date", "v2_trades", "Validity", "High",
         "SELECT * FROM v2_trades WHERE settle_date < trade_date", "Settlement can never precede execution.", "Middle Office", True, "system"),
        ("DQV-003", "Failed settlements older than 3 days", "v2_trades", "Timeliness", "High",
         "SELECT * FROM v2_trades WHERE settle_status = 'Failed' AND settle_date < DATE '2026-11-27'", "Escalate settlement fails ageing beyond T+3 (CSDR penalties accruing).", "Middle Office", True, "system"),
        ("DQV-004", "Vendor price dispersion > 1%", "v2_vendor_prices", "Accuracy", "Medium",
         "SELECT v.sec_id, v.source, v.price, s.market_price FROM v2_vendor_prices v JOIN securities s USING (sec_id) WHERE ABS(v.price / s.market_price - 1) > 0.01", "Secondary vendor deviates from golden price by more than 1%.", "Pricing", True, "system"),
        ("DQV-005", "Bank statement lines unmatched", "v2_bank_statement", "Completeness", "Medium",
         "SELECT * FROM v2_bank_statement WHERE match_status = 'Unmatched'", "Cash movements without a matching internal ledger entry.", "Treasury Ops", True, "system"),
        ("DQV-006", "Missing LEI on counterparties/issuers", "v2_entities", "Completeness", "Low",
         "SELECT * FROM v2_entities WHERE lei IS NULL OR LENGTH(lei) <> 20", "All legal entities must carry a 20-character ISO 17442 LEI.", "Data Governance", True, "system"),
    ]
    conn.executemany("INSERT INTO v2_dq_rules VALUES (?,?,?,?,?,?,?,?,?,?)", dq)
    dqr = []
    for back in range(20, 0, -1):
        d = add_bdays(AS_OF, -back)
        for r in dq:
            total = 120
            failed = max(0, int(rng.gauss({"DQV-003": 1.5, "DQV-004": 3, "DQV-005": 2.5, "DQV-006": 4}.get(r[0], 0.2), 1)))
            dqr.append((f"DQR-{d.isoformat()}", r[0], _iso(d, 23), failed, total, "Fail" if failed else "Pass"))
    conn.executemany("INSERT INTO v2_dq_runs VALUES (?,?,?,?,?,?)", dqr)
    conn.executemany("INSERT INTO v2_data_contracts VALUES (?,?,?,?,?,?,?)", [
        ("securities", "Data Governance", "Security Master (Bloomberg/ICE)", 24, _iso(AS_OF, 7), "3.2.0", "IBOR, Pricing, Risk, Compliance"),
        ("v2_trades", "Middle Office", "OMS (FIX 4.4), Tradeweb", 0.25, _iso(AS_OF, 13), "2.1.0", "IBOR, GL, Recs, Treasury"),
        ("external_feeds", "Recon Ops", "PB/Custodian connectors", 2, _iso(AS_OF, 2), "1.4.0", "Reconciliations"),
        ("v2_vendor_prices", "Pricing", "Bloomberg, ICE, Markit, Refinitiv", 0.5, _iso(AS_OF, 12), "1.1.0", "Golden pricing, NAV"),
        ("v2_admin_nav", "Fund Accounting", "Citco, SS&C GlobeOp, State Street", 26, _iso(date(2026, 11, 30), 9), "1.0.0", "NAV close"),
        ("v2_bank_statement", "Treasury Ops", "camt.053 multi-bank", 2, _iso(AS_OF, 11), "1.0.0", "Cash recs, cash ladder"),
        ("v2_fx_history", "Pricing", "WM/Reuters 4pm London", 24, _iso(date(2026, 11, 30), 16), "1.0.0", "NAV, Risk"),
    ])

    # ---------------------------------------------------------------- PM deals / cashflows
    conn.executemany("INSERT INTO v2_pm_deals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("DL-APEX", "SEC-017", "Apex Cloud Holdings LLC", "Software", 50_000_000.0, 45_000_000.0, 575, 1.0, 0.0, date(2030, 9, 30), "B+ (4)", 48.0, 5.1, "Compliant"),
        ("DL-NSTAR", "SEC-018", "Northstar Infrastructure Partners", "Infrastructure", 35_000_000.0, 32_000_000.0, 0, 0.0, 2.0, date(2031, 6, 30), "BB- (3)", 62.0, 6.4, "Watch – leverage 6.4x vs 6.5x covenant"),
    ])
    cfs = [
        ("DL-APEX", date(2026, 1, 15), "Drawdown", -30e6), ("DL-APEX", date(2026, 4, 10), "Drawdown", -15e6),
        ("DL-APEX", date(2026, 3, 31), "Interest", 0.62e6), ("DL-APEX", date(2026, 6, 30), "Interest", 1.10e6),
        ("DL-APEX", date(2026, 9, 30), "Interest", 1.14e6), ("DL-NSTAR", date(2026, 2, 2), "Drawdown", -20e6),
        ("DL-NSTAR", date(2026, 8, 5), "Drawdown", -12e6), ("DL-NSTAR", date(2026, 6, 30), "Interest", 0.52e6),
        ("DL-NSTAR", date(2026, 9, 30), "Interest", 0.84e6), ("DL-APEX", date(2026, 11, 30), "Interest", 0.4125e6),
    ]
    conn.executemany("INSERT INTO v2_pm_cashflows VALUES (?,?,?,?,?)", [(f"PCF-{i:03d}", *c) for i, c in enumerate(cfs, 1)])

    # ---------------------------------------------------------------- AI training set
    bh = []
    causes = [
        ("Quantity Mismatch", "Equities", "Timing / Settlement", 0.55, True, False),
        ("Quantity Mismatch", "Fixed Income", "Timing / Settlement", 0.50, True, False),
        ("Quantity Mismatch", "Equities", "Trade Booking Error", 0.25, False, False),
        ("Price Variance", "Derivatives", "Counterparty Mark Dispute", 0.6, False, False),
        ("Price Variance", "Fixed Income", "Stale / Vendor Pricing", 0.6, False, False),
        ("Price Variance", "Equities", "FX Rate Source", 0.45, False, False),
        ("Price Variance", "Equities", "Stale / Vendor Pricing", 0.35, False, False),
        ("Cash / Dividend Discrepancy", "Equities", "Corporate Action", 0.8, False, True),
        ("Cash / Dividend Discrepancy", "Fixed Income", "Corporate Action", 0.5, False, True),
        ("Cash / Dividend Discrepancy", "Equities", "Fee / Commission", 0.2, False, False),
        ("Missing Counterparty Position", "Equities", "Static Data / SSI", 0.5, False, False),
        ("Missing Counterparty Position", "Derivatives", "Trade Booking Error", 0.5, False, False),
    ]
    k = 0
    for bt_, ac, cause, w, pend, hasca in causes:
        for _ in range(int(w * 30)):
            k += 1
            region = rng.choice(["US", "US", "EU", "APAC"]) if ac == "Equities" else "US"
            if cause == "FX Rate Source":
                region = rng.choice(["EU", "APAC"])
            bucket = rng.choice(["<50K", "50K-250K", "250K-1M", ">1M"])
            bh.append((f"BH-{k:04d}", bt_, ac, bucket, rng.choice(list(COUNTERPARTY_ENTITIES)),
                       hasca if rng.random() > 0.1 else not hasca, pend if rng.random() > 0.15 else not pend, region, cause))
    conn.executemany("INSERT INTO v2_break_history VALUES (?,?,?,?,?,?,?,?,?)", bh)

    # ---------------------------------------------------------------- workflow config + seeded exceptions
    conn.executemany("INSERT INTO v2_sla_rules VALUES (?,?,?,?,?)", [
        ("Position Break", 24, 48, "m.chen", "#ops-recs"), ("Cash Break", 24, 48, "d.nguyen", "#treasury-ops"),
        ("NAV Break", 8, 12, "s.patel", "#fund-accounting"), ("Pricing", 12, 24, "s.patel", "#pricing"),
        ("Corporate Action", 24, 48, "m.chen", "#ops-ca"), ("Settlement Fail", 24, 72, "m.chen", "#ops-settlements"),
        ("Margin Dispute", 4, 8, "l.okafor", "#treasury-ops"), ("Compliance", 24, 24, "r.alvarez", "#compliance"),
        ("Data Quality", 48, 72, "s.patel", "#data-governance"),
    ])
    exc = []
    cats = ["Position Break", "Cash Break", "Pricing", "Corporate Action", "Settlement Fail", "Data Quality", "NAV Break", "Margin Dispute"]
    rc = {"Position Break": ["Timing / Settlement", "Trade Booking Error"], "Cash Break": ["Fee / Commission", "Timing / Settlement"],
          "Pricing": ["Stale / Vendor Pricing"], "Corporate Action": ["Corporate Action"], "Settlement Fail": ["Static Data / SSI", "Counterparty Short"],
          "Data Quality": ["Static Data / SSI"], "NAV Break": ["Stale / Vendor Pricing"], "Margin Dispute": ["Counterparty Mark Dispute"]}
    owners = {"Position Break": "m.chen", "Cash Break": "d.nguyen", "Pricing": "s.patel", "Corporate Action": "m.chen",
              "Settlement Fail": "m.chen", "Data Quality": "s.patel", "NAV Break": "s.patel", "Margin Dispute": "l.okafor"}
    for i in range(42):
        cat = cats[i % len(cats)]
        age_h = rng.choice([2, 5, 9, 20, 30, 52, 80, 120, 200, 320])
        created = datetime(2026, 12, 1, 13, 0, tzinfo=timezone.utc) - timedelta(hours=age_h)
        resolved = age_h > 60 and rng.random() < 0.8 or (age_h <= 60 and rng.random() < 0.45)
        status = "Resolved" if resolved else rng.choice(["Open", "In Progress", "Open", "Escalated"])
        fund = rng.choice(FUNDS)
        amt = round(rng.choice([4_200, 18_500, 66_000, 145_000, 410_000, 1_250_000]) * rng.uniform(0.8, 1.2), 0)
        sla = {"Position Break": 24, "Cash Break": 24, "NAV Break": 8, "Pricing": 12, "Corporate Action": 24, "Settlement Fail": 24, "Margin Dispute": 4, "Data Quality": 48}[cat]
        exc.append((f"EXC-{i + 1:04d}", cat, "Historical", f"{cat}: {rng.choice(['GS-PB', 'MS-PB', 'JPM-CLR', 'STT-CUST'])} {rng.choice(['NVDA', 'UST10Y', 'BHP.AX', 'CDX-IG43', 'AAPL', 'GBP cash', 'PC-APEX'])}",
                    fund, f"HIST-{i + 1:04d}", amt, "High" if amt > 400_000 else ("Medium" if amt > 50_000 else "Low"), status,
                    owners[cat], created.strftime("%Y-%m-%dT%H:%M:%SZ"), (created + timedelta(hours=sla)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    rng.choice(rc[cat]), 1 if status == "Escalated" else 0, "Resolved with counterparty" if resolved else None,
                    "Auto-closed: settled T+1" if resolved and cat == "Position Break" and rng.random() < 0.5 else None,
                    created.strftime("%Y-%m-%dT%H:%M:%SZ")))
    conn.executemany("INSERT INTO v2_exceptions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", exc)

    conn.executemany("INSERT INTO v2_webhooks VALUES (?,?,?,?,?,?,?)", [
        ("WH-001", "Ops Copilot inbox (built-in receiver)", "internal://webhook-inbox", "*", True, "s.patel", _iso(date(2026, 11, 2), 9)),
        ("WH-002", "Slack #ops-escalations", "env://SLACK_WEBHOOK_URL", "recon.break.escalated,workflow.exception.escalated,treasury.margin.disputed", True, "m.chen", _iso(date(2026, 11, 2), 9)),
        ("WH-003", "Investor portal sync", "internal://webhook-inbox", "nav.period.locked", True, "s.patel", _iso(date(2026, 11, 5), 9)),
    ])
    conn.executemany("INSERT INTO v2_close_periods VALUES (?,?,?,?,?,?)", [
        (f, d, "Locked", "e.ross", _iso(add_bdays(d, 3), 15), "Month-end close signed off")
        for f in FUNDS for d in [date(2026, 9, 30), date(2026, 10, 30)]
    ])
    conn.execute("INSERT OR REPLACE INTO v2_meta VALUES ('seed_version', ?)", [SEED_VERSION])
    conn.execute("INSERT OR REPLACE INTO v2_meta VALUES ('seeded_at', ?)", [datetime.now(timezone.utc).isoformat()])

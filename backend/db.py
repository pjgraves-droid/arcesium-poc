from __future__ import annotations

import csv
import io
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

DB_PATH = Path(os.environ.get("MERIDIAN_DB_PATH") or os.environ.get("ARCESIUM_DB_PATH") or (Path(__file__).parent / "data" / "arcesium.duckdb"))
_DB_LOCK = threading.RLock()
_CONN: duckdb.DuckDBPyConnection | None = None


def get_conn() -> duckdb.DuckDBPyConnection:
    global _CONN
    with _DB_LOCK:
        if _CONN is None:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _CONN = duckdb.connect(str(DB_PATH))
            init_schema_and_seed(_CONN)
        return _CONN


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def query_dicts(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        cur = conn.execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return [dict(zip(cols, row)) for row in rows]


def init_schema_and_seed(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS securities (
            sec_id VARCHAR PRIMARY KEY,
            ticker VARCHAR NOT NULL,
            name VARCHAR NOT NULL,
            isin VARCHAR,
            cusip VARCHAR,
            asset_class VARCHAR NOT NULL,
            sub_class VARCHAR NOT NULL,
            currency VARCHAR NOT NULL,
            pricing_source VARCHAR NOT NULL,
            market_price DOUBLE NOT NULL,
            prev_close DOUBLE NOT NULL,
            price_updated_at VARCHAR NOT NULL,
            stale_flag BOOLEAN NOT NULL,
            base_haircut_pct DOUBLE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS treasury_agreements (
            counterparty_id VARCHAR PRIMARY KEY,
            counterparty_name VARCHAR NOT NULL,
            agreement_type VARCHAR NOT NULL,
            base_rate_name VARCHAR NOT NULL,
            base_rate_bps DOUBLE NOT NULL,
            equity_spread_bps DOUBLE NOT NULL,
            credit_spread_bps DOUBLE NOT NULL,
            deriv_spread_bps DOUBLE NOT NULL,
            equity_margin_pct DOUBLE NOT NULL,
            credit_margin_pct DOUBLE NOT NULL,
            deriv_margin_pct DOUBLE NOT NULL,
            cash_balance_usd DOUBLE NOT NULL,
            credit_limit_usd DOUBLE NOT NULL,
            collateral_posted_usd DOUBLE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS positions (
            position_id VARCHAR PRIMARY KEY,
            fund VARCHAR NOT NULL,
            strategy VARCHAR NOT NULL,
            counterparty_id VARCHAR NOT NULL,
            sec_id VARCHAR NOT NULL,
            quantity DOUBLE NOT NULL,
            avg_cost DOUBLE NOT NULL,
            fx_rate DOUBLE NOT NULL,
            financing_bps DOUBLE NOT NULL,
            as_of_date VARCHAR NOT NULL
        );

        CREATE TABLE IF NOT EXISTS external_feeds (
            feed_id VARCHAR PRIMARY KEY,
            source_system VARCHAR NOT NULL,
            fund VARCHAR NOT NULL,
            counterparty_id VARCHAR NOT NULL,
            sec_id VARCHAR NOT NULL,
            ext_quantity DOUBLE NOT NULL,
            ext_price DOUBLE NOT NULL,
            ext_market_value_usd DOUBLE NOT NULL,
            ext_cash_impact_usd DOUBLE NOT NULL,
            feed_timestamp VARCHAR NOT NULL
        );

        CREATE TABLE IF NOT EXISTS recon_breaks (
            break_id VARCHAR PRIMARY KEY,
            run_id VARCHAR NOT NULL,
            break_type VARCHAR NOT NULL,
            severity VARCHAR NOT NULL,
            status VARCHAR NOT NULL,
            fund VARCHAR NOT NULL,
            counterparty_id VARCHAR NOT NULL,
            sec_id VARCHAR NOT NULL,
            ticker VARCHAR NOT NULL,
            internal_qty DOUBLE NOT NULL,
            external_qty DOUBLE NOT NULL,
            internal_price DOUBLE NOT NULL,
            external_price DOUBLE NOT NULL,
            internal_mv_usd DOUBLE NOT NULL,
            external_mv_usd DOUBLE NOT NULL,
            variance_usd DOUBLE NOT NULL,
            suggested_reason VARCHAR NOT NULL,
            assigned_to VARCHAR NOT NULL,
            resolution_note VARCHAR,
            detected_at VARCHAR NOT NULL,
            updated_at VARCHAR NOT NULL
        );

        CREATE TABLE IF NOT EXISTS recon_audit_log (
            audit_id INTEGER PRIMARY KEY,
            entity_type VARCHAR NOT NULL,
            entity_id VARCHAR NOT NULL,
            action VARCHAR NOT NULL,
            actor VARCHAR NOT NULL,
            details VARCHAR NOT NULL,
            created_at VARCHAR NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dq_rules (
            rule_id VARCHAR PRIMARY KEY,
            rule_name VARCHAR NOT NULL,
            dataset VARCHAR NOT NULL,
            dimension VARCHAR NOT NULL,
            severity VARCHAR NOT NULL,
            description VARCHAR NOT NULL,
            status VARCHAR NOT NULL,
            failed_count INTEGER NOT NULL,
            total_checked INTEGER NOT NULL,
            last_run_at VARCHAR NOT NULL
        );

        CREATE TABLE IF NOT EXISTS api_connections (
            connection_id VARCHAR PRIMARY KEY,
            provider VARCHAR NOT NULL,
            category VARCHAR NOT NULL,
            description VARCHAR NOT NULL,
            base_url VARCHAR NOT NULL,
            docs_url VARCHAR NOT NULL,
            auth_method VARCHAR NOT NULL,
            health_endpoint VARCHAR NOT NULL,
            endpoints_json VARCHAR NOT NULL,
            account_or_org VARCHAR NOT NULL,
            api_key_masked VARCHAR NOT NULL,
            sync_schedule VARCHAR NOT NULL,
            enabled BOOLEAN NOT NULL,
            status VARCHAR NOT NULL,
            last_tested_at VARCHAR,
            last_sync_at VARCHAR,
            last_latency_ms INTEGER,
            records_synced INTEGER NOT NULL,
            last_status_note VARCHAR
        );
        """
    )

    sec_count = conn.execute("SELECT COUNT(*) FROM securities").fetchone()[0]
    if sec_count == 0:
        _seed_all(conn)

    conn_count = conn.execute("SELECT COUNT(*) FROM api_connections").fetchone()[0]
    if conn_count == 0:
        _seed_api_connections(conn)


def _seed_api_connections(conn: duckdb.DuckDBPyConnection) -> None:
    import json

    now = _now_iso()
    rows = [
        (
            "conn-confluence",
            "Confluence",
            "Knowledge & Runbooks",
            "Sync NAV close checklists, exception playbooks, ops runbooks, and investment committee memos via Atlassian Confluence Cloud REST API v2.",
            "https://meridian-ops.atlassian.net/wiki/api/v2",
            "https://developer.atlassian.com/cloud/confluence/rest/v2/intro/",
            "Basic Auth (Email + API Token) / OAuth 2.0 (3LO)",
            "GET /spaces?limit=1",
            json.dumps([
                {"method": "GET", "path": "/spaces", "purpose": "List ops & fund governance spaces"},
                {"method": "GET", "path": "/pages", "purpose": "Fetch NAV close & recon runbooks"},
                {"method": "POST", "path": "/pages", "purpose": "Publish automated EOD exception summaries"},
                {"method": "GET", "path": "/pages/{id}/versions", "purpose": "Audit policy & procedure revisions"},
            ]),
            "meridian-ops.atlassian.net",
            "Not configured",
            "Every 60 min",
            True,
            "Ready to Configure",
            None,
            None,
            None,
            0,
            "Official Confluence REST API v2 spec loaded. Add API token or OAuth credentials to test live.",
        ),
        (
            "conn-snowflake",
            "Snowflake",
            "Data Warehouse",
            "Execute governed analytical queries and bi-directional Aquata warehouse syncs using the Snowflake SQL REST API v2.",
            "https://meridian.ap-southeast-2.snowflakecomputing.com/api/v2",
            "https://docs.snowflake.com/en/developer-guide/sql-api/index",
            "Key-Pair JWT (RS256) / OAuth 2.0",
            "POST /statements",
            json.dumps([
                {"method": "POST", "path": "/statements", "purpose": "Submit SQL statements against Aquata schemas"},
                {"method": "GET", "path": "/statements/{statementHandle}", "purpose": "Poll async query status & fetch partitions"},
                {"method": "POST", "path": "/statements/{statementHandle}/cancel", "purpose": "Cancel long-running warehouse jobs"},
            ]),
            "MERIDIAN_PROD (WH_AQUATA_XS)",
            "Configured (****8F2A)",
            "Every 15 min",
            True,
            "Connected",
            now,
            now,
            142,
            18420,
            "Snowflake SQL API v2 handshake verified (sandbox mode). Ready for live key-pair JWT.",
        ),
        (
            "conn-spglobal",
            "S&P Global Market Intelligence",
            "Market & Credit Data",
            "Enrich Security Master with credit ratings, issuer fundamentals, private credit comps, and CUSIP/ISIN cross-references via Capital IQ GDS REST API v3.",
            "https://api-ciq.marketintelligence.spglobal.com/gdsapi/rest/v3",
            "https://www.marketplace.spglobal.com/en/solutions/api",
            "HTTP Basic Auth / OAuth 2.0 Client Credentials",
            "POST /clientservice.json",
            json.dumps([
                {"method": "POST", "path": "/clientservice.json", "purpose": "Batch GDSP / GDSHE fundamentals & ratings queries"},
                {"method": "GET", "path": "/ratings/v1/issuers", "purpose": "Pull S&P issuer & instrument credit ratings"},
                {"method": "GET", "path": "/identifiers/v1/lookup", "purpose": "Resolve CUSIP / ISIN / LEI symbology gaps"},
            ]),
            "SPGMI-ENT-4410",
            "Not configured",
            "Daily 06:00 UTC",
            True,
            "Ready to Configure",
            None,
            None,
            None,
            0,
            "Official S&P Global GDS REST v3 spec loaded. Enter Client ID/Secret or Basic credentials.",
        ),
        (
            "conn-bloomberg",
            "Bloomberg",
            "Market Data & Pricing",
            "Ingest BVAL evaluated pricing, corporate actions, and golden-source Security Master fields via the Bloomberg Data License REST API (DL REST / EAP).",
            "https://api.bloomberg.com/eap",
            "https://data.bloomberg.com/docs/dl-rest-api/",
            "OAuth 2.0 JWT Bearer (Client ID + Client Secret)",
            "GET /catalogs/",
            json.dumps([
                {"method": "GET", "path": "/catalogs/", "purpose": "Discover entitled Data License catalogs"},
                {"method": "POST", "path": "/catalogs/{catalogId}/requests/", "purpose": "Request BVAL pricing & corporate action fields"},
                {"method": "GET", "path": "/catalogs/{catalogId}/snapshots/", "purpose": "Retrieve scheduled EOD pricing snapshots"},
                {"method": "GET", "path": "/catalogs/{catalogId}/distributions/", "purpose": "Download bulk instrument reference files"},
            ]),
            "BBG-DL-90218",
            "Configured (****4C91)",
            "Intraday (15 min)",
            True,
            "Connected",
            now,
            now,
            188,
            42910,
            "Bloomberg Data License REST API catalog verified (sandbox mode). Supply EAP JWT for live feeds.",
        ),
        (
            "conn-factset",
            "FactSet",
            "Analytics & Benchmarks",
            "Pull historical prices, benchmark constituents, fundamentals, and Brinson portfolio attribution via the FactSet Content & Analytics REST APIs.",
            "https://api.factset.com",
            "https://developer.factset.com/api-catalog",
            "HTTP Basic Auth (Username-Serial + API Key) / OAuth 2.0",
            "POST /content/factset-prices/v1/prices",
            json.dumps([
                {"method": "POST", "path": "/content/factset-prices/v1/prices", "purpose": "Retrieve adjusted EOD & historical market prices"},
                {"method": "POST", "path": "/analytics/engines/pa/v3/calculations", "purpose": "Run Portfolio Analytics & Brinson attribution"},
                {"method": "POST", "path": "/content/factset-fundamentals/v2/fundamentals", "purpose": "Fetch standardized equity & credit fundamentals"},
            ]),
            "MERIDIAN-1842201",
            "Not configured",
            "Daily 22:00 UTC",
            True,
            "Ready to Configure",
            None,
            None,
            None,
            0,
            "Official FactSet REST API catalog loaded. Add Username-Serial and API key to connect.",
        ),
        (
            "conn-aws",
            "AWS",
            "Cloud & Feed Infrastructure",
            "Ingest prime broker/custodian EOD CSV drops from Amazon S3, archive immutable audit logs, and emit NAV/break events via EventBridge.",
            "https://s3.ap-southeast-2.amazonaws.com",
            "https://docs.aws.amazon.com/AmazonS3/latest/API/Welcome.html",
            "AWS Signature Version 4 (IAM Role / Access Key)",
            "GET /?list-type=2",
            json.dumps([
                {"method": "GET", "path": "/{bucket}?list-type=2", "purpose": "List prime broker EOD feed files (S3 ListObjectsV2)"},
                {"method": "GET", "path": "/{bucket}/{key}", "purpose": "Download counterparty CSV/MT940 drops (S3 GetObject)"},
                {"method": "PUT", "path": "/{bucket}/audit/{date}.parquet", "purpose": "Archive immutable reconciliation audit snapshots"},
                {"method": "POST", "path": "/ (EventBridge PutEvents)", "purpose": "Publish NAV sign-off & critical break events"},
            ]),
            "ap-southeast-2 / s3://meridian-ops-feeds",
            "Configured (****AK9X)",
            "Event-Driven (S3)",
            True,
            "Connected",
            now,
            now,
            64,
            9640,
            "AWS S3 SigV4 connector verified (sandbox mode). Configure IAM role or Access Key for live bucket.",
        ),
    ]
    conn.executemany(
        "INSERT INTO api_connections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


def _seed_all(conn: duckdb.DuckDBPyConnection) -> None:
    now = _now_iso()

    securities = [
        ("SEC-001", "NVDA", "NVIDIA Corp", "US67066G1040", "67066G104", "Equities", "US Large Cap", "USD", "Bloomberg BVAL", 142.85, 138.90, now, False, 15.0),
        ("SEC-002", "MSFT", "Microsoft Corp", "US5949181045", "594918104", "Equities", "US Large Cap", "USD", "Bloomberg BVAL", 436.20, 432.50, now, False, 15.0),
        ("SEC-003", "ASML", "ASML Holding NV", "NL0010273215", "N07059210", "Equities", "EU Tech", "EUR", "Refinitiv", 712.40, 704.10, now, False, 18.0),
        ("SEC-004", "JPM", "JPMorgan Chase & Co", "US46625H1005", "46625H100", "Equities", "US Financials", "USD", "Bloomberg BVAL", 244.60, 241.80, now, False, 15.0),
        ("SEC-005", "BHP.AX", "BHP Group Ltd", "AU000000BHP4", "Q1498M100", "Equities", "APAC Materials", "AUD", "ASX Close", 41.35, 42.10, now, False, 20.0),
        ("SEC-006", "AAPL", "Apple Inc", "US0378331005", "037833100", "Equities", "US Large Cap", "USD", "Bloomberg BVAL", 234.10, 232.95, now, False, 15.0),
        ("SEC-007", "META", "Meta Platforms Inc", "US30303M1027", "30303M102", "Equities", "US Large Cap", "USD", "Bloomberg BVAL", 608.75, 594.20, now, False, 16.0),
        ("SEC-008", "TSM", "Taiwan Semiconductor ADR", "US8740391003", "874039100", "Equities", "EM Semis", "USD", "Bloomberg BVAL", 196.40, 192.15, now, False, 20.0),
        ("SEC-009", "UST10Y", "US Treasury 4.25% 11/15/34", "US91282CLW90", "91282CLW9", "Fixed Income", "Sovereign", "USD", "Tradeweb", 99.125, 98.875, now, False, 4.0),
        ("SEC-010", "AAPL33", "Apple Inc 4.65% 05/2033", "US037833EV87", "037833EV8", "Fixed Income", "IG Corporate", "USD", "ICE Data", 101.45, 101.10, now, False, 8.0),
        ("SEC-011", "HYG-BOND", "Charter Comm 5.75% 2031", "US1248EPCD32", "1248EPCD3", "Fixed Income", "HY Corporate", "USD", "Markit", 94.80, 95.35, "2026-11-29T21:00:00Z", True, 18.0),
        ("SEC-012", "UKGILT10", "UK Gilt 4.125% 01/2034", "GB00BPCJD880", "G4527E102", "Fixed Income", "Sovereign", "GBP", "Tradeweb", 97.60, 97.90, now, False, 5.0),
        ("SEC-013", "SPX-C6200", "SPX Dec 6200 Call Option", "US78378X1072", "78378X107", "Derivatives", "Equity Option", "USD", "OPRA / Vol", 84.50, 76.20, now, False, 25.0),
        ("SEC-014", "CDX-IG43", "CDX NA IG Series 43 5Y", None, "12510C430", "Derivatives", "Credit Swap", "USD", "IHS Markit", 100.38, 100.42, now, False, 12.0),
        ("SEC-015", "EURUSD-3M", "EUR/USD 3M FX Forward", None, None, "Derivatives", "FX Forward", "USD", "WM/Reuters", 1.0642, 1.0615, now, False, 6.0),
        ("SEC-016", "TRS-TECH", "Tech Basket Total Return Swap", None, None, "Derivatives", "Equity Swap", "USD", "Counterparty Mark", 104.25, 102.80, "2026-11-30T16:00:00Z", True, 22.0),
        ("SEC-017", "PC-APEX", "Apex Cloud Senior Secured TL-B", None, "03799A101", "Private Markets", "Direct Lending", "USD", "Internal DCF", 98.75, 98.75, "2026-11-28T22:00:00Z", True, 35.0),
        ("SEC-018", "PC-VANGUARD", "Northstar Infra Mezzanine Note", None, None, "Private Markets", "Mezzanine Debt", "USD", "Third-Party Val", 102.10, 102.10, now, False, 40.0),
    ]
    conn.executemany(
        "INSERT INTO securities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        securities,
    )

    agreements = [
        ("GS-PB", "Goldman Sachs Prime", "ISDA / PB Margin", "SOFR", 455.0, 48.0, 62.0, 78.0, 15.0, 10.0, 22.0, 48_500_000.0, 450_000_000.0, 64_200_000.0),
        ("MS-PB", "Morgan Stanley Prime", "ISDA / PB Margin", "SOFR", 455.0, 34.0, 52.0, 65.0, 13.5, 9.0, 20.0, 36_200_000.0, 400_000_000.0, 48_800_000.0),
        ("JPM-CLR", "J.P. Morgan Clearing", "FIA / Cross-Margin", "SOFR", 455.0, 41.0, 44.0, 58.0, 14.0, 8.5, 18.0, 29_750_000.0, 350_000_000.0, 39_100_000.0),
        ("STT-CUST", "State Street Custody", "Global Custody", "SOFR", 455.0, 28.0, 35.0, 50.0, 100.0, 100.0, 100.0, 54_100_000.0, 300_000_000.0, 18_000_000.0),
    ]
    conn.executemany(
        "INSERT INTO treasury_agreements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        agreements,
    )

    as_of = "2026-12-01"
    positions = [
        ("POS-101", "Meridian Multi-Strat LP", "Long/Short Equity", "GS-PB", "SEC-001", 320_000, 126.40, 1.0, 503.0, as_of),
        ("POS-102", "Meridian Multi-Strat LP", "Long/Short Equity", "GS-PB", "SEC-002", 95_000, 418.10, 1.0, 503.0, as_of),
        ("POS-103", "Meridian Multi-Strat LP", "Long/Short Equity", "MS-PB", "SEC-003", 38_000, 685.00, 1.064, 489.0, as_of),
        ("POS-104", "Meridian Multi-Strat LP", "Long/Short Equity", "MS-PB", "SEC-004", 145_000, 229.50, 1.0, 489.0, as_of),
        ("POS-105", "Meridian Multi-Strat LP", "APAC Equity", "JPM-CLR", "SEC-005", 620_000, 43.20, 0.652, 496.0, as_of),
        ("POS-106", "Meridian Multi-Strat LP", "Long/Short Equity", "GS-PB", "SEC-006", 180_000, 224.00, 1.0, 503.0, as_of),
        ("POS-107", "Meridian Multi-Strat LP", "Long/Short Equity", "GS-PB", "SEC-007", 62_000, 560.00, 1.0, 503.0, as_of),
        ("POS-108", "Meridian Multi-Strat LP", "Semis Alpha", "MS-PB", "SEC-008", 165_000, 181.20, 1.0, 489.0, as_of),
        ("POS-109", "Meridian Multi-Strat LP", "Index Volatility", "JPM-CLR", "SEC-013", 120_000, 71.00, 1.0, 513.0, as_of),
        ("POS-110", "Meridian Multi-Strat LP", "Synthetic Equity", "GS-PB", "SEC-016", 240_000, 100.00, 1.0, 533.0, as_of),
        ("POS-201", "Meridian Global Macro", "Rates Relative Value", "JPM-CLR", "SEC-009", 650_000, 98.40, 1.0, 499.0, as_of),
        ("POS-202", "Meridian Global Macro", "Credit RV", "GS-PB", "SEC-010", 380_000, 100.20, 1.0, 517.0, as_of),
        ("POS-203", "Meridian Global Macro", "HY Credit", "MS-PB", "SEC-011", 275_000, 96.10, 1.0, 507.0, as_of),
        ("POS-204", "Meridian Global Macro", "Rates Relative Value", "JPM-CLR", "SEC-012", 310_000, 98.25, 1.272, 499.0, as_of),
        ("POS-205", "Meridian Global Macro", "Credit Indices", "JPM-CLR", "SEC-014", 420_000, 100.00, 1.0, 513.0, as_of),
        ("POS-206", "Meridian Global Macro", "G10 FX", "MS-PB", "SEC-015", 25_000_000, 1.0580, 1.0, 520.0, as_of),
        ("POS-301", "Meridian Private Credit I", "Direct Lending", "STT-CUST", "SEC-017", 450_000, 99.00, 1.0, 483.0, as_of),
        ("POS-302", "Meridian Private Credit I", "Infra Mezzanine", "STT-CUST", "SEC-018", 320_000, 100.00, 1.0, 490.0, as_of),
    ]
    conn.executemany(
        "INSERT INTO positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        positions,
    )

    # Build external feeds from positions, then inject realistic institutional breaks
    sec_map = {s[0]: s for s in securities}
    ext_rows = []
    for idx, p in enumerate(positions, start=1):
        pos_id, fund, _strat, cp, sec_id, qty, _cost, fx, _fin, _dt = p
        sec = sec_map[sec_id]
        price = sec[9]
        ext_qty = qty
        ext_price = price
        cash_impact = 0.0
        source = f"{cp} EOD Feed"

        # Inject 6 realistic operational breaks:
        if pos_id == "POS-101":
            # Partial fill missing from PB EOD feed
            ext_qty = qty - 12_500
        elif pos_id == "POS-103":
            # FX/Pricing vendor divergence on EU equity
            ext_price = round(price * 0.991, 2)
        elif pos_id == "POS-110":
            # OTC Total Return Swap mark discrepancy
            ext_price = 102.95
        elif pos_id == "POS-203":
            # Stale HY corporate bond price at PB vs internal
            ext_price = 96.25
        elif pos_id == "POS-105":
            # Unbooked dividend / corporate action cash discrepancy
            cash_impact = -148_250.0
        elif pos_id == "POS-201":
            # Repo / trade settlement timing difference
            ext_qty = qty + 25_000

        ext_mv = round(ext_qty * ext_price * fx, 2)
        ext_rows.append(
            (f"FEED-{idx:03d}", source, fund, cp, sec_id, ext_qty, ext_price, ext_mv, cash_impact, now)
        )

    conn.executemany(
        "INSERT INTO external_feeds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ext_rows,
    )

    run_reconciliation(conn, actor="System Scheduler (EOD Batch)")
    run_dq_checks(conn)


def _next_audit_id(conn: duckdb.DuckDBPyConnection) -> int:
    val = conn.execute("SELECT COALESCE(MAX(audit_id), 0) + 1 FROM recon_audit_log").fetchone()[0]
    return int(val)


def log_audit(
    conn: duckdb.DuckDBPyConnection,
    entity_type: str,
    entity_id: str,
    action: str,
    actor: str,
    details: str,
) -> None:
    aid = _next_audit_id(conn)
    conn.execute(
        "INSERT INTO recon_audit_log VALUES (?, ?, ?, ?, ?, ?, ?)",
        [aid, entity_type, entity_id, action, actor, details, _now_iso()],
    )


def run_reconciliation(
    conn: duckdb.DuckDBPyConnection,
    qty_tolerance: float = 0.0001,
    price_tolerance_pct: float = 0.25,
    actor: str = "Ops Analyst",
) -> dict[str, Any]:
    now = _now_iso()
    run_id = f"REC-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"

    # Preserve existing resolved/waived statuses by (fund, counterparty_id, sec_id)
    existing = conn.execute(
        "SELECT fund, counterparty_id, sec_id, status, assigned_to, resolution_note FROM recon_breaks"
    ).fetchall()
    prev_state = {(r[0], r[1], r[2]): (r[3], r[4], r[5]) for r in existing}

    rows = conn.execute(
        """
        SELECT
            p.fund,
            p.counterparty_id,
            p.sec_id,
            s.ticker,
            s.asset_class,
            p.quantity AS int_qty,
            s.market_price AS int_price,
            p.fx_rate,
            ROUND(p.quantity * s.market_price * p.fx_rate, 2) AS int_mv,
            e.ext_quantity,
            e.ext_price,
            e.ext_market_value_usd,
            e.ext_cash_impact_usd
        FROM positions p
        JOIN securities s ON p.sec_id = s.sec_id
        LEFT JOIN external_feeds e
          ON p.fund = e.fund AND p.counterparty_id = e.counterparty_id AND p.sec_id = e.sec_id
        """
    ).fetchall()

    conn.execute("DELETE FROM recon_breaks")

    matched = 0
    breaks_created = 0
    total_abs_variance = 0.0

    for r in rows:
        (
            fund, cp, sec_id, ticker, asset_class,
            int_qty, int_price, fx_rate, int_mv,
            ext_qty, ext_price, ext_mv, ext_cash
        ) = r

        if ext_qty is None:
            break_type = "Missing Counterparty Position"
            variance = -int_mv
            reason = "Trade not yet affirmed or missing in prime broker EOD file"
            ext_qty = 0.0
            ext_price = 0.0
            ext_mv = 0.0
        else:
            qty_diff = abs(int_qty - ext_qty)
            price_diff_pct = (abs(int_price - ext_price) / int_price * 100.0) if int_price else 0.0
            if qty_diff > qty_tolerance:
                break_type = "Quantity Mismatch"
                variance = round(ext_mv - int_mv, 2)
                reason = (
                    "Late partial fill / T+0 allocation timing difference vs PB EOD"
                    if ext_qty < int_qty
                    else "Unbooked repo / settlement quantity ahead at clearing broker"
                )
            elif price_diff_pct > price_tolerance_pct:
                break_type = "Price Variance"
                variance = round(ext_mv - int_mv, 2)
                reason = (
                    "OTC counterparty mark differs from internal valuation curve"
                    if asset_class == "Derivatives"
                    else "Stale / alternate vendor pricing source between internal BVAL and PB"
                )
            elif abs(ext_cash or 0.0) > 1.0:
                break_type = "Cash / Dividend Discrepancy"
                variance = round(ext_cash, 2)
                reason = "Unbooked corporate action dividend withholding or settlement cash lag"
            else:
                matched += 1
                continue

        breaks_created += 1
        abs_var = abs(variance)
        total_abs_variance += abs_var
        severity = "Critical" if abs_var >= 1_000_000 else ("High" if abs_var >= 200_000 else "Medium")

        prev = prev_state.get((fund, cp, sec_id))
        status = prev[0] if prev else "Open"
        assigned_to = prev[1] if prev else ("M. Chen (Middle Office)" if severity == "Critical" else "A. Patel (Recon Ops)")
        res_note = prev[2] if prev else None

        break_id = f"BRK-{breaks_created:04d}"
        conn.execute(
            "INSERT INTO recon_breaks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                break_id, run_id, break_type, severity, status,
                fund, cp, sec_id, ticker,
                int_qty, ext_qty, int_price, ext_price,
                int_mv, ext_mv, variance, reason,
                assigned_to, res_note, now, now,
            ],
        )

    total_checked = len(rows)
    match_rate = round((matched / total_checked) * 100.0, 1) if total_checked else 100.0
    log_audit(
        conn,
        "RECON_RUN",
        run_id,
        "RUN_COMPLETED",
        actor,
        f"Checked {total_checked} positions: {matched} matched ({match_rate}%), {breaks_created} breaks detected.",
    )
    return {
        "run_id": run_id,
        "total_checked": total_checked,
        "matched": matched,
        "breaks": breaks_created,
        "match_rate_pct": match_rate,
        "total_abs_variance_usd": round(total_abs_variance, 2),
    }


def run_dq_checks(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    now = _now_iso()
    total_sec = conn.execute("SELECT COUNT(*) FROM securities").fetchone()[0]
    total_pos = conn.execute("SELECT COUNT(*) FROM positions").fetchone()[0]

    stale_cnt = conn.execute("SELECT COUNT(*) FROM securities WHERE stale_flag = TRUE").fetchone()[0]
    missing_id_cnt = conn.execute(
        "SELECT COUNT(*) FROM securities WHERE isin IS NULL AND cusip IS NULL"
    ).fetchone()[0]
    large_move_cnt = conn.execute(
        "SELECT COUNT(*) FROM securities WHERE ABS((market_price - prev_close) / NULLIF(prev_close, 0)) > 0.08"
    ).fetchone()[0]
    neg_qty_cnt = conn.execute("SELECT COUNT(*) FROM positions WHERE quantity = 0").fetchone()[0]
    open_crit_breaks = conn.execute(
        "SELECT COUNT(*) FROM recon_breaks WHERE status = 'Open' AND severity = 'Critical'"
    ).fetchone()[0]

    rules = [
        ("DQ-001", "Pricing Freshness (<24h SLA)", "securities", "Timeliness", "High",
         "Flags securities whose last verified market price exceeds 24h SLA.",
         "Warning" if stale_cnt > 0 else "Pass", stale_cnt, total_sec, now),
        ("DQ-002", "Symbology Completeness (ISIN / CUSIP)", "securities", "Completeness", "Medium",
         "Ensures tradable instruments carry at least one standardized identifier (ISIN or CUSIP).",
         "Warning" if missing_id_cnt > 0 else "Pass", missing_id_cnt, total_sec, now),
        ("DQ-003", "Daily Price Spike Guardrail (>8% Move)", "securities", "Accuracy", "High",
         "Detects single-day price swings exceeding 8% for fat-finger or corporate action validation.",
         "Warning" if large_move_cnt > 0 else "Pass", large_move_cnt, total_sec, now),
        ("DQ-004", "Zero / Orphan Position Check", "positions", "Integrity", "Low",
         "Verifies all active book positions carry non-zero holdings and valid Security Master keys.",
         "Pass" if neg_qty_cnt == 0 else "Fail", neg_qty_cnt, total_pos, now),
        ("DQ-005", "Critical Reconciliation Break Gate", "recon_breaks", "Consistency", "Critical",
         "Blocks NAV sign-off while open Critical breaks (>$1M variance) remain unresolved.",
         "Fail" if open_crit_breaks > 0 else "Pass", open_crit_breaks, max(total_pos, 1), now),
    ]

    conn.execute("DELETE FROM dq_rules")
    conn.executemany("INSERT INTO dq_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rules)
    return query_dicts("SELECT * FROM dq_rules ORDER BY rule_id")


def ingest_counterparty_csv(conn: duckdb.DuckDBPyConnection, csv_text: str, actor: str = "Ops Analyst") -> dict[str, Any]:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    required = {"fund", "counterparty_id", "sec_id", "ext_quantity", "ext_price"}
    if not reader.fieldnames or not required.issubset(set(f.strip() for f in reader.fieldnames)):
        raise ValueError(f"CSV must include columns: {', '.join(sorted(required))}")

    now = _now_iso()
    updated = 0
    for row in reader:
        fund = row["fund"].strip()
        cp = row["counterparty_id"].strip()
        sec_id = row["sec_id"].strip()
        ext_qty = float(row["ext_quantity"])
        ext_price = float(row["ext_price"])
        ext_cash = float(row.get("ext_cash_impact_usd") or 0.0)
        source = (row.get("source_system") or f"{cp} Uploaded CSV").strip()

        pos_fx = conn.execute(
            "SELECT fx_rate FROM positions WHERE fund = ? AND counterparty_id = ? AND sec_id = ?",
            [fund, cp, sec_id],
        ).fetchone()
        fx = float(pos_fx[0]) if pos_fx else 1.0
        ext_mv = round(ext_qty * ext_price * fx, 2)

        existing = conn.execute(
            "SELECT feed_id FROM external_feeds WHERE fund = ? AND counterparty_id = ? AND sec_id = ?",
            [fund, cp, sec_id],
        ).fetchone()

        if existing:
            conn.execute(
                """
                UPDATE external_feeds
                SET source_system = ?, ext_quantity = ?, ext_price = ?, ext_market_value_usd = ?,
                    ext_cash_impact_usd = ?, feed_timestamp = ?
                WHERE feed_id = ?
                """,
                [source, ext_qty, ext_price, ext_mv, ext_cash, now, existing[0]],
            )
        else:
            cnt = conn.execute("SELECT COUNT(*) FROM external_feeds").fetchone()[0] + 1
            conn.execute(
                "INSERT INTO external_feeds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [f"FEED-{cnt:03d}", source, fund, cp, sec_id, ext_qty, ext_price, ext_mv, ext_cash, now],
            )
        updated += 1

    log_audit(conn, "FEED_INGEST", f"CSV-{updated}", "INGESTED", actor, f"Ingested {updated} counterparty feed rows via CSV.")
    recon_summary = run_reconciliation(conn, actor=actor)
    run_dq_checks(conn)
    return {"rows_ingested": updated, "reconciliation": recon_summary}

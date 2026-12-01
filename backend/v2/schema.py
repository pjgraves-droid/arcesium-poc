SCHEMA = """
CREATE TABLE IF NOT EXISTS v2_meta (k VARCHAR PRIMARY KEY, v VARCHAR);
CREATE TABLE IF NOT EXISTS v2_audit_chain (seq INTEGER PRIMARY KEY, ts VARCHAR, actor VARCHAR, action VARCHAR,
    entity_type VARCHAR, entity_id VARCHAR, details VARCHAR, prev_hash VARCHAR, hash VARCHAR);
CREATE TABLE IF NOT EXISTS v2_approvals (approval_id VARCHAR PRIMARY KEY, kind VARCHAR, entity_id VARCHAR, summary VARCHAR,
    payload VARCHAR, amount_usd DOUBLE, requested_by VARCHAR, requested_at VARCHAR, status VARCHAR, decided_by VARCHAR,
    decided_at VARCHAR, comment VARCHAR, outcome VARCHAR);
CREATE TABLE IF NOT EXISTS v2_price_history (sec_id VARCHAR, price_date DATE, close DOUBLE);
CREATE TABLE IF NOT EXISTS v2_fx_history (ccy VARCHAR, rate_date DATE, usd_rate DOUBLE);
CREATE TABLE IF NOT EXISTS v2_benchmark (sector VARCHAR, level_date DATE, level DOUBLE, weight DOUBLE);
CREATE TABLE IF NOT EXISTS v2_sec_ext (sec_id VARCHAR PRIMARY KEY, issuer_id VARCHAR, sector VARCHAR, country VARCHAR,
    coupon_pct DOUBLE, maturity DATE, duration DOUBLE, shares_outstanding DOUBLE, adv DOUBLE, beta DOUBLE,
    underlying VARCHAR, strike DOUBLE, expiry DATE, esg_rating VARCHAR, carbon_intensity DOUBLE, thermal_coal_pct DOUBLE,
    controversy VARCHAR);
CREATE TABLE IF NOT EXISTS v2_trades (trade_id VARCHAR PRIMARY KEY, version INTEGER, status VARCHAR, fund VARCHAR,
    strategy VARCHAR, counterparty_id VARCHAR, sec_id VARCHAR, side VARCHAR, quantity DOUBLE, price DOUBLE, fx_rate DOUBLE,
    commission DOUBLE, trade_date DATE, settle_date DATE, settle_status VARCHAR, trader VARCHAR, source VARCHAR,
    confirm_status VARCHAR, created_at VARCHAR, updated_at VARCHAR, note VARCHAR);
CREATE TABLE IF NOT EXISTS v2_trade_history (trade_id VARCHAR, version INTEGER, change_type VARCHAR, snapshot VARCHAR,
    changed_by VARCHAR, changed_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_fund_structure (entity_id VARCHAR PRIMARY KEY, name VARCHAR, role VARCHAR, master_fund VARCHAR,
    ownership_pct DOUBLE, domicile VARCHAR, administrator VARCHAR, base_ccy VARCHAR);
CREATE TABLE IF NOT EXISTS v2_investors (investor_id VARCHAR PRIMARY KEY, name VARCHAR, investor_type VARCHAR, fund VARCHAR,
    feeder VARCHAR, share_class VARCHAR, ccy VARCHAR, mgmt_fee_pct DOUBLE, incentive_fee_pct DOUBLE, commitment_usd DOUBLE,
    domicile VARCHAR);
CREATE TABLE IF NOT EXISTS v2_capital_activity (activity_id VARCHAR PRIMARY KEY, investor_id VARCHAR, fund VARCHAR,
    activity_type VARCHAR, effective_date DATE, amount_usd DOUBLE, status VARCHAR, note VARCHAR);
CREATE TABLE IF NOT EXISTS v2_ca_events (ca_id VARCHAR PRIMARY KEY, sec_id VARCHAR, event_type VARCHAR, description VARCHAR,
    ex_date DATE, record_date DATE, pay_date DATE, rate DOUBLE, ratio DOUBLE, currency VARCHAR, status VARCHAR,
    election_required BOOLEAN, election_deadline DATE, election_choice VARCHAR, sources VARCHAR, golden_status VARCHAR,
    withholding_pct DOUBLE);
CREATE TABLE IF NOT EXISTS v2_ca_entitlements (ent_id VARCHAR PRIMARY KEY, ca_id VARCHAR, fund VARCHAR, sec_id VARCHAR,
    qty DOUBLE, gross_amount DOUBLE, withholding DOUBLE, net_amount DOUBLE, currency VARCHAR, net_usd DOUBLE, status VARCHAR,
    booked_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_accounts (account_id VARCHAR PRIMARY KEY, fund VARCHAR, provider VARCHAR, entity_id VARCHAR,
    account_type VARCHAR, currency VARCHAR, status VARCHAR);
CREATE TABLE IF NOT EXISTS v2_cash_ledger (entry_id VARCHAR PRIMARY KEY, fund VARCHAR, account_id VARCHAR, value_date DATE,
    amount DOUBLE, currency VARCHAR, category VARCHAR, reference VARCHAR, description VARCHAR, status VARCHAR);
CREATE TABLE IF NOT EXISTS v2_bank_statement (stmt_id VARCHAR PRIMARY KEY, account_id VARCHAR, value_date DATE, amount DOUBLE,
    currency VARCHAR, bank_ref VARCHAR, narrative VARCHAR, matched_entry_ids VARCHAR, match_status VARCHAR, match_rule VARCHAR,
    confidence DOUBLE);
CREATE TABLE IF NOT EXISTS v2_exceptions (exc_id VARCHAR PRIMARY KEY, category VARCHAR, source VARCHAR, title VARCHAR,
    fund VARCHAR, entity_ref VARCHAR, amount_usd DOUBLE, severity VARCHAR, status VARCHAR, assignee VARCHAR,
    created_at VARCHAR, sla_due VARCHAR, root_cause VARCHAR, escalation_level INTEGER, resolution VARCHAR, auto_rule VARCHAR,
    updated_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_ssi (ssi_id VARCHAR PRIMARY KEY, counterparty_id VARCHAR, asset_class VARCHAR, currency VARCHAR,
    custodian_bic VARCHAR, account VARCHAR, pset VARCHAR, status VARCHAR, last_verified DATE);
CREATE TABLE IF NOT EXISTS v2_deriv_events (event_id VARCHAR PRIMARY KEY, sec_id VARCHAR, event_type VARCHAR, event_date DATE,
    description VARCHAR, est_cashflow_usd DOUBLE, status VARCHAR);
CREATE TABLE IF NOT EXISTS v2_margin_statements (counterparty_id VARCHAR, stmt_date DATE, reported_requirement DOUBLE,
    house_add_on DOUBLE, note VARCHAR);
CREATE TABLE IF NOT EXISTS v2_margin_calls (call_id VARCHAR PRIMARY KEY, counterparty_id VARCHAR, call_date DATE,
    direction VARCHAR, amount_usd DOUBLE, replicated_usd DOUBLE, reported_usd DOUBLE, status VARCHAR, note VARCHAR,
    updated_by VARCHAR, updated_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_csa_terms (counterparty_id VARCHAR PRIMARY KEY, agreement VARCHAR, threshold_usd DOUBLE,
    mta_usd DOUBLE, independent_amount_usd DOUBLE, valuation_agent VARCHAR, notification_time VARCHAR, source VARCHAR);
CREATE TABLE IF NOT EXISTS v2_collateral_schedule (counterparty_id VARCHAR, asset_type VARCHAR, eligible BOOLEAN,
    haircut_pct DOUBLE);
CREATE TABLE IF NOT EXISTS v2_borrow (sec_id VARCHAR PRIMARY KEY, available_qty DOUBLE, fee_bps DOUBLE, rebate_bps DOUBLE,
    htb BOOLEAN, utilization_pct DOUBLE, recall_risk VARCHAR);
CREATE TABLE IF NOT EXISTS v2_locates (locate_id VARCHAR PRIMARY KEY, sec_id VARCHAR, fund VARCHAR, qty DOUBLE,
    requested_by VARCHAR, status VARCHAR, approved_qty DOUBLE, fee_bps DOUBLE, requested_at VARCHAR, lender VARCHAR);
CREATE TABLE IF NOT EXISTS v2_payments (payment_id VARCHAR PRIMARY KEY, fund VARCHAR, beneficiary VARCHAR,
    beneficiary_bic VARCHAR, account VARCHAR, amount DOUBLE, currency VARCHAR, purpose VARCHAR, value_date DATE,
    status VARCHAR, requested_by VARCHAR, approved_by VARCHAR, created_at VARCHAR, approval_id VARCHAR);
CREATE TABLE IF NOT EXISTS v2_hedges (share_class_id VARCHAR PRIMARY KEY, fund VARCHAR, share_class VARCHAR, ccy VARCHAR,
    hedge_notional_usd DOUBLE, target_ratio DOUBLE, forward_maturity DATE, investor_id VARCHAR);
CREATE TABLE IF NOT EXISTS v2_compliance_rules (rule_id VARCHAR PRIMARY KEY, name VARCHAR, rule_type VARCHAR,
    scope_fund VARCHAR, param VARCHAR, threshold DOUBLE, warn_pct DOUBLE, severity VARCHAR, description VARCHAR,
    active BOOLEAN);
CREATE TABLE IF NOT EXISTS v2_restricted_list (sec_id VARCHAR PRIMARY KEY, reason VARCHAR, restriction VARCHAR,
    added_by VARCHAR, added_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_compliance_breaches (breach_id VARCHAR PRIMARY KEY, rule_id VARCHAR, fund VARCHAR,
    detected_at VARCHAR, metric DOUBLE, threshold DOUBLE, status VARCHAR, note VARCHAR, updated_by VARCHAR);
CREATE TABLE IF NOT EXISTS v2_bt_prices (sec_id VARCHAR, valid_date DATE, price DOUBLE, recorded_at VARCHAR,
    source VARCHAR, reason VARCHAR);
CREATE TABLE IF NOT EXISTS v2_connectors (connector_id VARCHAR PRIMARY KEY, name VARCHAR, provider VARCHAR,
    counterparty_id VARCHAR, protocol VARCHAR, format VARCHAR, dataset VARCHAR, schedule VARCHAR, sla VARCHAR,
    status VARCHAR, last_run_at VARCHAR, owner VARCHAR);
CREATE TABLE IF NOT EXISTS v2_ingestion_runs (run_id VARCHAR PRIMARY KEY, connector_id VARCHAR, started_at VARCHAR,
    duration_ms INTEGER, rows_in INTEGER, rows_loaded INTEGER, rows_rejected INTEGER, status VARCHAR, message VARCHAR);
CREATE TABLE IF NOT EXISTS v2_mappings (connector_id VARCHAR, source_field VARCHAR, canonical_field VARCHAR,
    transform VARCHAR);
CREATE TABLE IF NOT EXISTS v2_vendor_prices (sec_id VARCHAR, source VARCHAR, price DOUBLE, price_ts VARCHAR);
CREATE TABLE IF NOT EXISTS v2_price_waterfall (asset_class VARCHAR, rank INTEGER, source VARCHAR);
CREATE TABLE IF NOT EXISTS v2_price_challenges (challenge_id VARCHAR PRIMARY KEY, sec_id VARCHAR, source VARCHAR,
    vendor_price DOUBLE, proposed_price DOUBLE, reason VARCHAR, status VARCHAR, raised_by VARCHAR, raised_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_dq_rules (rule_id VARCHAR PRIMARY KEY, name VARCHAR, dataset VARCHAR, dimension VARCHAR,
    severity VARCHAR, sql_check VARCHAR, description VARCHAR, owner VARCHAR, active BOOLEAN, created_by VARCHAR);
CREATE TABLE IF NOT EXISTS v2_dq_runs (run_id VARCHAR, rule_id VARCHAR, run_at VARCHAR, failed INTEGER, total INTEGER,
    status VARCHAR);
CREATE TABLE IF NOT EXISTS v2_data_contracts (dataset VARCHAR PRIMARY KEY, owner VARCHAR, producer VARCHAR,
    freshness_sla_hours DOUBLE, last_loaded_at VARCHAR, schema_version VARCHAR, consumers VARCHAR);
CREATE TABLE IF NOT EXISTS v2_entities (entity_id VARCHAR PRIMARY KEY, lei VARCHAR, legal_name VARCHAR,
    entity_type VARCHAR, jurisdiction VARCHAR, parent_id VARCHAR, ultimate_parent_id VARCHAR);
CREATE TABLE IF NOT EXISTS v2_webhooks (webhook_id VARCHAR PRIMARY KEY, name VARCHAR, url VARCHAR, events VARCHAR,
    active BOOLEAN, created_by VARCHAR, created_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_webhook_deliveries (delivery_id VARCHAR PRIMARY KEY, webhook_id VARCHAR, topic VARCHAR,
    payload VARCHAR, status_code INTEGER, delivered_at VARCHAR, latency_ms INTEGER);
CREATE TABLE IF NOT EXISTS v2_webhook_inbox (received_at VARCHAR, topic VARCHAR, payload VARCHAR);
CREATE TABLE IF NOT EXISTS v2_exports (export_id VARCHAR PRIMARY KEY, dataset VARCHAR, fmt VARCHAR, path VARCHAR,
    row_count INTEGER, created_at VARCHAR, created_by VARCHAR);
CREATE TABLE IF NOT EXISTS v2_pm_deals (deal_id VARCHAR PRIMARY KEY, sec_id VARCHAR, borrower VARCHAR, sector VARCHAR,
    commitment_usd DOUBLE, drawn_usd DOUBLE, spread_bps DOUBLE, floor_pct DOUBLE, pik_pct DOUBLE, maturity DATE,
    internal_rating VARCHAR, ltv_pct DOUBLE, leverage_x DOUBLE, covenant_status VARCHAR);
CREATE TABLE IF NOT EXISTS v2_pm_cashflows (cf_id VARCHAR PRIMARY KEY, deal_id VARCHAR, cf_date DATE, cf_type VARCHAR,
    amount_usd DOUBLE);
CREATE TABLE IF NOT EXISTS v2_admin_nav (fund VARCHAR, nav_date DATE, admin_nav DOUBLE, administrator VARCHAR,
    received_at VARCHAR);
CREATE TABLE IF NOT EXISTS v2_close_periods (fund VARCHAR, period_date DATE, status VARCHAR, locked_by VARCHAR,
    locked_at VARCHAR, note VARCHAR);
CREATE TABLE IF NOT EXISTS v2_ai_audit (ai_id VARCHAR PRIMARY KEY, ts VARCHAR, user_id VARCHAR, feature VARCHAR,
    prompt VARCHAR, model VARCHAR, mode VARCHAR, tools VARCHAR, answer VARCHAR, latency_ms INTEGER,
    input_tokens INTEGER, output_tokens INTEGER);
CREATE TABLE IF NOT EXISTS v2_break_history (hist_id VARCHAR PRIMARY KEY, break_type VARCHAR, asset_class VARCHAR,
    variance_bucket VARCHAR, counterparty_id VARCHAR, has_ca BOOLEAN, pending_settle BOOLEAN, region VARCHAR,
    root_cause VARCHAR);
CREATE TABLE IF NOT EXISTS v2_documents (doc_id VARCHAR PRIMARY KEY, doc_type VARCHAR, filename VARCHAR,
    uploaded_by VARCHAR, uploaded_at VARCHAR, extracted VARCHAR, status VARCHAR, mode VARCHAR, target VARCHAR);
CREATE TABLE IF NOT EXISTS v2_sla_rules (category VARCHAR PRIMARY KEY, sla_hours DOUBLE, escalate_after_hours DOUBLE,
    default_owner VARCHAR, notify_channel VARCHAR);
"""

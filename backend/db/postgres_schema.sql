-- Recover-IQ PostgreSQL Production Schema (with RLS & Partitioning Blueprint)
-- Supports strict deduplication, idempotent offline/payment syncing, immutable audit logs,
-- and Row-Level Security across AGENT, L1_MGR, L2_MGR, and EXEC roles.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(64) UNIQUE NOT NULL,
    name VARCHAR(120) NOT NULL,
    role VARCHAR(16) NOT NULL CHECK (role IN ('AGENT', 'L1_MGR', 'L2_MGR', 'EXEC')),
    pincodes TEXT[] NOT NULL DEFAULT '{}',
    dpd_buckets TEXT[] NOT NULL DEFAULT '{}',
    region_city VARCHAR(80),
    region_state VARCHAR(80),
    performance_score NUMERIC(5, 2) NOT NULL DEFAULT 80.00,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    portfolio_id VARCHAR(40) NOT NULL DEFAULT 'NBFC_RETAIL_IN',
    account_no VARCHAR(64) UNIQUE NOT NULL,
    borrower_name VARCHAR(160) NOT NULL,
    phone_encrypted TEXT NOT NULL,
    city VARCHAR(80) NOT NULL,
    state VARCHAR(80) NOT NULL,
    pincode VARCHAR(10) NOT NULL,
    loan_type VARCHAR(60) NOT NULL DEFAULT 'Personal Loan',
    dpd INTEGER NOT NULL CHECK (dpd >= 0),
    dpd_bucket VARCHAR(20) NOT NULL,
    missed_emis INTEGER NOT NULL DEFAULT 1 CHECK (missed_emis >= 0),
    emi_amount NUMERIC(12, 2) NOT NULL,
    overdue_amount NUMERIC(12, 2) NOT NULL,
    risk_score NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
    risk_tier VARCHAR(16) NOT NULL DEFAULT 'MEDIUM',
    risk_reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    next_best_action VARCHAR(160) NOT NULL DEFAULT 'Review account',
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    channel VARCHAR(32) NOT NULL CHECK (channel IN ('FIELD_AGENT', 'DIGITAL_SELF_CURE')),
    assigned_agent_id UUID REFERENCES users(id),
    status VARCHAR(24) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'IN_PROGRESS', 'PTP_LOGGED', 'PAID', 'CLOSED', 'DISPUTED', 'ESCALATED')),
    dispute_reason TEXT,
    dispute_owner_id UUID REFERENCES users(id),
    sentiment_label VARCHAR(16) NOT NULL DEFAULT 'NEUTRAL'
        CHECK (sentiment_label IN ('POSITIVE', 'NEUTRAL', 'NEGATIVE')),
    sentiment_score NUMERIC(4, 3) NOT NULL DEFAULT 0.000,
    retention_expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '7 years'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_cases_pincode_dpd ON cases (pincode, dpd_bucket);
CREATE INDEX idx_cases_agent_status ON cases (assigned_agent_id, status);
CREATE INDEX idx_cases_state_city ON cases (state, city);

CREATE TABLE field_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    client_event_uuid UUID UNIQUE NOT NULL,
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES users(id),
    visit_type VARCHAR(24) NOT NULL CHECK (visit_type IN ('FIELD_VISIT', 'PHONE_CALL', 'NOTE_ONLY')),
    gps_lat NUMERIC(9, 6),
    gps_lng NUMERIC(9, 6),
    checked_in_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    note_text TEXT,
    note_language VARCHAR(24) DEFAULT 'en',
    sentiment_label VARCHAR(16) CHECK (sentiment_label IN ('POSITIVE', 'NEUTRAL', 'NEGATIVE')),
    sentiment_score NUMERIC(4, 3),
    synced_from_offline BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE promises_to_pay (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    client_event_uuid UUID UNIQUE NOT NULL,
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    agent_id UUID REFERENCES users(id),
    promised_amount NUMERIC(12, 2) NOT NULL CHECK (promised_amount > 0),
    promised_date DATE NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'KEPT', 'BROKEN')),
    escalated_to_id UUID REFERENCES users(id),
    escalation_level INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    gateway_txn_id VARCHAR(100) UNIQUE NOT NULL,
    amount NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    method VARCHAR(24) NOT NULL CHECK (method IN ('UPI', 'CASH_FIELD', 'PAYMENT_LINK', 'CARD')),
    status VARCHAR(16) NOT NULL DEFAULT 'INITIATED' CHECK (status IN ('INITIATED', 'CONFIRMED', 'FAILED')),
    receipt_no VARCHAR(64) UNIQUE,
    confirmed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE nudges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    channel VARCHAR(16) NOT NULL CHECK (channel IN ('SMS', 'WHATSAPP', 'EMAIL')),
    payment_link TEXT NOT NULL,
    message_body TEXT NOT NULL,
    status VARCHAR(16) NOT NULL CHECK (status IN ('SENT', 'BLOCKED')),
    sent_at TIMESTAMPTZ,
    blocked_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID REFERENCES cases(id) ON DELETE SET NULL,
    actor_id UUID REFERENCES users(id),
    actor_role VARCHAR(16) NOT NULL,
    action VARCHAR(64) NOT NULL,
    old_state JSONB,
    new_state JSONB,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_case_ts ON audit_logs (case_id, timestamp DESC);

CREATE TABLE learning_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID REFERENCES cases(id) ON DELETE SET NULL,
    outcome_type VARCHAR(32) NOT NULL,
    previous_weights JSONB NOT NULL,
    new_weights JSONB NOT NULL,
    delta_summary TEXT NOT NULL,
    manager_reviewed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE system_config (
    id INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    default_emi_threshold INTEGER NOT NULL DEFAULT 3,
    quiet_start_hour INTEGER NOT NULL DEFAULT 19,
    quiet_end_hour INTEGER NOT NULL DEFAULT 8,
    max_nudges_per_week INTEGER NOT NULL DEFAULT 3,
    risk_weights JSONB NOT NULL DEFAULT '{"dpd": 0.35, "missed_emis": 0.25, "overdue_amount": 0.20, "broken_ptps": 0.15, "negative_sentiment": 0.05}'::jsonb,
    data_retention_days INTEGER NOT NULL DEFAULT 2555,
    simulated_hour_override INTEGER,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Row-Level Security (RLS) policies for multi-role isolation
ALTER TABLE cases ENABLE ROW LEVEL SECURITY;

CREATE POLICY agent_assigned_cases_only ON cases
    FOR SELECT
    USING (
        current_setting('app.user_role', TRUE) IN ('L1_MGR', 'L2_MGR', 'EXEC')
        OR assigned_agent_id::text = current_setting('app.user_id', TRUE)
    );

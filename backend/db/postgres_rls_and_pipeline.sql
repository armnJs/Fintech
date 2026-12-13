-- Recover-IQ PostgreSQL Immutability Trigger & Row-Level Security (RLS)
-- Apply after db/postgres_schema.sql

-- ============================================================================
-- 1. Audit Log Immutability Trigger (BEFORE UPDATE OR DELETE)
-- ============================================================================
CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only; % operations are prohibited', TG_OP
        USING ERRCODE = '42501';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;
CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_log_mutation();

-- ============================================================================
-- 2. Row-Level Security (RLS) on cases
-- ============================================================================
-- Expected session GUCs set by the application connection pool:
--   SET LOCAL app.current_user_id = '<uuid>';
--   SET LOCAL app.current_user_role = 'AGENT' | 'L1_MGR' | 'L2_MGR' | 'EXEC';

ALTER TABLE cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE cases FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS cases_agent_isolation ON cases;
CREATE POLICY cases_agent_isolation ON cases
    FOR ALL
    USING (
        current_setting('app.current_user_role', true) = 'AGENT'
        AND assigned_agent_id = current_setting('app.current_user_id', true)
    )
    WITH CHECK (
        current_setting('app.current_user_role', true) = 'AGENT'
        AND assigned_agent_id = current_setting('app.current_user_id', true)
    );

DROP POLICY IF EXISTS cases_manager_exec_access ON cases;
CREATE POLICY cases_manager_exec_access ON cases
    FOR ALL
    USING (
        current_setting('app.current_user_role', true) IN ('L1_MGR', 'L2_MGR', 'EXEC')
    )
    WITH CHECK (
        current_setting('app.current_user_role', true) IN ('L1_MGR', 'L2_MGR', 'EXEC')
    );

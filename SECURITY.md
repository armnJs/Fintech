# Recover-IQ Security & Compliance Controls

## Implemented Controls (MVP)

1. **Role-Based Access Control (RBAC) & IDOR Protection**
   - Enforced via `require_roles(...)` and role-scoped queries on all endpoints (`AGENT`, `L1_MGR`, `L2_MGR`, `EXEC`).
   - `AGENT` users are restricted to their own assigned cases (`assigned_agent_id == current_user.id`) and cannot access or mutate other agents' cases, admin config, or learning review endpoints.

2. **PII Encryption & Role-Based Phone Masking**
   - Borrower phone numbers are encrypted at rest using Fernet (`cryptography.fernet`) via `RECOVERIQ_ENCRYPTION_KEY`.
   - API responses mask phone numbers by role (`EXEC` sees `(Masked)`, managers see `••••`, agents see partial mask).

3. **Tamper-Evident Audit Hash Chain**
   - Every sensitive mutation (case intake, reassignment, dispute, nudge, payment, config change) writes an `AuditLog` entry with `prev_hash` and `row_hash` (SHA-256 over canonical JSON).
   - `GET /api/admin/audit/verify-chain` recomputes and verifies the full chain from `GENESIS`.

4. **Fair-Practice Compliance Engine**
   - Enforces RBI-aligned quiet hours (19:00–08:00 IST), weekly nudge frequency caps, and automatic nudge freeze when a case is `DISPUTED` or `PAID`.
   - Blocked nudges are persisted with `blocked_reason` and audited.

5. **Idempotency & Double-Posting Prevention**
   - Offline field sync (`POST /api/agent/offline-sync`) deduplicates by `client_event_uuid`.
   - Payment webhook (`POST /api/payments/webhook`) prevents double-posting by rejecting duplicate confirmations with HTTP 409.

## Known MVP Limitations

- **Demo Auth Headers**: MVP supports `X-User-Role` / `X-User-Id` headers for rapid role-switching; production requires full OIDC/JWT token verification with short-lived access tokens and refresh rotation.
- **Key Management**: Uses `RECOVERIQ_ENCRYPTION_KEY` from environment variables; production should use a cloud KMS (AWS KMS / GCP KMS / HashiCorp Vault).
- **Device Binding & WAF**: Field agent PWA does not yet enforce hardware device attestation or WAF rate-limiting at the edge.
- **Demo Clock Override**: `simulated_hour_override` and `POST /api/admin/demo-reset` are enabled for demo/testing and must be disabled in production builds.

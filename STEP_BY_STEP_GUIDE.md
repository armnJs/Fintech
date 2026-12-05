# Recover-IQ — Step-by-Step Maintenance & Operations Guide

> **Tagline:** *"One case. One trail. Full visibility."*  
> **Reference Problem Statement:** `data-science-job-profile-summary.pdf`

This guide documents how to run, test, demo, maintain, and extend **Recover-IQ** in the future.

---

## 1. Prerequisites & Local Environment

- **Node.js**: `v22+` (`npm 10+`)
- **Python**: `3.13` (virtual environment created at `backend/.venv`)
- **Database (Local Demo)**: Zero-setup SQLite (`backend/recover_iq.db`, auto-created & seeded on startup)
- **Database (Production Target)**: PostgreSQL schema with Row-Level Security (RLS) at `backend/db/postgres_schema.sql`

---

## 2. Step-by-Step Startup (Windows PowerShell)

### Step 2.1 — Start the FastAPI Backend (Port `8000`)
```powershell
cd d:\Portfolio\Fintech\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```
- **API Health Check**: `http://127.0.0.1:8000/api/health`
- **Interactive Swagger Docs**: `http://127.0.0.1:8000/docs`

### Step 2.2 — Start the Next.js 15 PWA Frontend (Port `3000`)
In a second PowerShell terminal:
```powershell
cd d:\Portfolio\Fintech\frontend
npm run dev
```
*(Or for production mode after `npm run build`: `npm run start -- -p 3000 -H 127.0.0.1`)*

- **App URL**: `http://127.0.0.1:3000` (or `http://localhost:3000`)

### Step 2.3 — Reset the Demo Database (Optional)
If you want to restore the clean initial seed state (10 seeded cases, 6 users, 3 PTPs, 2 payments, 2 nudges):
```powershell
# Stop uvicorn first, then delete the SQLite file and restart uvicorn
Remove-Item d:\Portfolio\Fintech\backend\recover_iq.db -ErrorAction SilentlyContinue
```

---

## 3. Seeded RBAC Demo Accounts & Masking Matrix

Use the role switcher dropdown in the top bar (which sends `X-User-Id` and `X-User-Role` headers):

| User ID | Name | Role | Scope & Permissions | Phone Masking |
| :--- | :--- | :--- | :--- | :--- |
| `usr-agent-1` | Arjun Mehta (Mumbai) | `AGENT` | Sees only assigned cases; can GPS check-in, log PTP, initiate payment, flag dispute; blocked from CSV intake & reassignment | `+91 98••••4210` |
| `usr-agent-2` | Priya Nair (South/West) | `AGENT` | Assigned Bengaluru / Chennai / Hyderabad cases | `+91 98••••9088` |
| `usr-agent-3` | Rohit Sharma (North) | `AGENT` | Assigned Delhi / Jaipur / Ahmedabad cases | `+91 98••••3344` |
| `usr-l1-mgr` | Kavita Desai | `L1_MGR` | Full queue, CSV intake, agent reassignment, dispute resolution, config, learning loop approval | `+91 98••••4210` |
| `usr-l2-mgr` | Vikram Iyer | `L2_MGR` | Portfolio escalations, reassignment, config, learning loop approval | `+91 ••••••4210` |
| `usr-exec` | Ananya Rao | `EXEC` | Executive command center, analytics, audit logs; strict PII masking (no raw phone digits) | `+91 •••••••••• (Masked)` |

---

## 4. Step-by-Step Demo & Verification Walkthrough

### Step 1 — Case Intake, Deduplication & Routing
1. Switch role to `[L1_MGR] Kavita Desai` and open the **Intake & Routing** tab.
2. Click **"Load 20-Account Demo CSV (1 Duplicate)"** (reads `backend/data/sample_overdue_accounts.csv`).
3. Verify the intake banner reports **20 unique cases created** and **1 duplicate rejected** (`LN-CSV-2005`).
4. Inspect the table:
   - High-DPD / `missed_emis >= 3` accounts are flagged `DEFAULT` and routed to `FIELD_AGENT` (matched by pin code, DPD bucket, performance, and workload).
   - Lower-risk accounts route to `DIGITAL_SELF_CURE`.
5. Click **Inspect** on any row to see the explainable risk score breakdown (`risk_reasons`) and `next_best_action`.

### Step 2 — Compliance Guardrails (Quiet Hours & Frequency Caps)
1. Open the **Self-Cure & Payments** tab.
2. Click **"Simulate 22:00 IST (Quiet Hours)"**.
3. Pick any case and click **"Dispatch Nudge with Secure Payment Link"**.
4. Verify the nudge returns `BLOCKED` with the quiet-hours reason and writes `NUDGE_BLOCKED_COMPLIANCE` to the immutable audit trail.
5. Click **"Simulate 11:00 IST (Permitted)"** and dispatch nudges; after 3 `SENT` nudges in 7 days on the same case, the 4th is blocked by the **Frequency Cap**.

### Step 3 — Field Agent PWA (Offline Mode, GPS, Multilingual Voice & PTP)
1. Switch role to `[AGENT] Arjun Mehta` (or open **Field Agent PWA**).
2. Click **"Simulate Offline Mode"** (or toggle Offline in Chrome DevTools).
3. Select a prioritized case, tap **GPS** to stamp coordinates, pick a language (`hi` / `mr` / `ta` / `en`), and either use the microphone button (Web Speech API) or tap a multilingual sample phrase (e.g. `कल पगार आने पर भर दूंगा`).
4. Click **"Queue GPS Check-In Offline"** and **"Queue PTP Offline"** — both queue into IndexedDB (`Dexie.js`) with client-generated `client_event_uuid`s.
5. Click **"Reconnect Online"** — the queue syncs automatically via `/api/agent/offline-sync` with zero duplicate entries.

### Step 4 — Single Shared Record & Geo-Sentiment Map
1. Switch back to `[EXEC] Ananya Rao` or `[L1_MGR] Kavita Desai`.
2. Open **Command Center** to view updated KPIs, Recharts DPD ageing bars, the **India Leaflet Map** (toggle between *Sentiment Heatmap* and *GPS Check-ins*), state-level sentiment table, and the real-data **Agent Performance Leaderboard**.
3. Verify phone numbers adapt automatically per RBAC role.

### Step 5 — Idempotent Payment Webhook & `+1d` PTP Escalation
1. In **Self-Cure & Payments**, find an `INITIATED` payment (e.g. `TXN-RAZOR-DEMO-1003`) and click **"Fire Gateway Webhook (CONFIRMED)"**.
   - Case transitions to `PAID`, a digital receipt (`RCPT-RIQ-...`) is generated, and the Learning Loop logs a weight update.
2. Click **"Replay Duplicate Webhook"** on the confirmed payment — the API rejects it with `409 Conflict` and logs `PAYMENT_DUPLICATE_WEBHOOK_REJECTED`.
3. Click **"Simulate Next Day (+1d PTP Escalation)"** — pending overdue PTPs (such as `LN-IN-1002`) flip to `BROKEN`, auto-escalate to `L1_MGR`, set the case to `ESCALATED`, and adjust risk weights in the Learning Loop.

### Step 6 — Explainable Learning Loop & Scalability Plan
1. In **Command Center**, review the **Explainable Risk Learning Loop** panel showing current normalized weights and recent delta summaries; `L1_MGR` / `L2_MGR` can click **Approve**.
2. Review the **Multi-Region & Multi-Portfolio Rollout Plan** cards (Branch Pilot → Regional Read Replicas + RLS → Multi-Portfolio Kafka/SQS + PostgreSQL Partitioning).

---

## 5. Codebase Architecture Map

```text
d:\Portfolio\Fintech\
├── README.md
├── STEP_BY_STEP_GUIDE.md
├── data-science-job-profile-summary.pdf
├── backend/
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── data/
│   │   └── sample_overdue_accounts.csv        # 20 unique accounts + 1 duplicate (LN-CSV-2005)
│   ├── db/
│   │   └── postgres_schema.sql                # Production Postgres DDL + RLS policies
│   ├── tests/
│   │   └── test_core.py                       # 6 core integration tests
│   └── app/
│       ├── main.py                            # FastAPI app, CORS, lifespan seed
│       ├── config.py                          # Pydantic settings (RECOVERIQ_* env vars)
│       ├── database.py                        # SQLAlchemy engine & get_db dependency
│       ├── models.py                          # ORM tables (User, Case, FieldLog, PromiseToPay, Payment, Nudge, AuditLog, LearningEvent, SystemConfig)
│       ├── schemas.py                         # Pydantic request/response schemas
│       ├── security.py                        # Fernet phone encryption, RBAC masking, audit logger
│       ├── routers/
│       │   ├── auth.py                        # /api/auth/users, /api/auth/me
│       │   ├── cases.py                       # /api/cases, CSV intake, reassign, disputes
│       │   ├── agent.py                       # /api/agent/worklist, checkin, ptp, offline-sync
│       │   ├── nudges.py                      # /api/nudges, /api/nudges/send
│       │   ├── payments.py                    # /api/payments, webhook, receipt, simulate-next-day
│       │   ├── analytics.py                   # /api/analytics/overview, sentiment-geo, leaderboard, field-map, learning
│       │   ├── admin.py                       # /api/admin/config, audit-logs, scalability
│       │   └── serializers.py                 # Shared case & field-log response builders
│       └── services/
│           ├── scoring.py                     # Dynamic risk scoring, default flag, channel routing, learning loop
│           ├── allocation.py                  # Pin code + DPD bucket + performance + workload allocator
│           ├── compliance.py                  # Quiet hours & weekly frequency cap checks
│           ├── sentiment.py                   # Multilingual (EN/HI/MR/TA) repayment mood scorer
│           └── seed.py                        # Demo dataset seeder
└── frontend/
    ├── public/
    │   ├── manifest.json                      # PWA manifest
    │   ├── icon.svg
    │   └── sw.js                              # Offline app-shell Service Worker
    └── src/
        ├── app/
        │   ├── layout.tsx
        │   ├── globals.css
        │   └── page.tsx                       # Top nav, RBAC switcher, tab orchestrator
        ├── lib/
        │   ├── types.ts                       # TypeScript interfaces
        │   ├── api.ts                         # Typed API client with X-User-Id / X-User-Role headers
        │   └── offlineDb.ts                   # Dexie.js IndexedDB cache & event queue
        └── components/
            ├── AgentPwaView.tsx               # Mobile-first Field Agent PWA
            ├── IntakeRoutingView.tsx          # CSV intake, risk table & reassignment
            ├── SelfCurePaymentsView.tsx       # Compliance lab, nudges, webhooks, receipts, +1d sweep
            ├── CommandDashboardView.tsx       # KPIs, Recharts, Leaderboard, Learning Loop, Audit Stream
            ├── IndiaLeafletMap.tsx            # OpenStreetMap GPS & Sentiment layers
            └── CaseDetailModal.tsx            # Unified Single Shared Case Record modal
```

---

## 6. Testing & Verification Commands

### Backend Automated Suite (`pytest`)
```powershell
cd d:\Portfolio\Fintech\backend
.\.venv\Scripts\python.exe -m pytest -v
```
Covers:
1. `test_rbac_phone_masking_and_least_privilege`
2. `test_sample_csv_intake_dedup_and_routing`
3. `test_compliance_quiet_hours_and_frequency_cap`
4. `test_offline_sync_uuid_idempotency_and_multilingual_sentiment`
5. `test_payment_webhook_confirmation_and_double_posting_prevention`
6. `test_simulate_next_day_broken_ptp_escalation`

### Frontend Production Build & Typecheck
```powershell
cd d:\Portfolio\Fintech\frontend
npm run build
```

---

## 7. Maintenance & Extension Playbook

### A. Switching from SQLite to PostgreSQL / Supabase
1. Provision PostgreSQL and run `backend/db/postgres_schema.sql`.
2. Install `psycopg[binary]` in `backend/.venv`.
3. Set environment variables before starting `uvicorn`:
   ```powershell
   $env:RECOVERIQ_DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:5432/recover_iq"
   $env:RECOVERIQ_ENCRYPTION_KEY = "<your-32-byte-url-safe-base64-fernet-key>"
   ```

### B. Connecting Live Providers (Production Upgrade)
- **Speech-to-Text**: Replace or augment Web Speech API in `AgentPwaView.tsx` with a backend `/api/agent/transcribe` proxy calling **Sarvam AI / Bhashini / Whisper**, then pass transcript to `analyze_sentiment()`.
- **Sentiment Classifier**: Swap rule/keyword scoring in `backend/app/services/sentiment.py` with a lightweight multilingual transformer or LLM endpoint while preserving the `(label, score)` interface.
- **Payments & Nudges**: Wire Razorpay/Stripe webhook signature verification into `POST /api/payments/webhook` in `backend/app/routers/payments.py` and connect Twilio / WhatsApp Cloud API inside `POST /api/nudges/send` in `backend/app/routers/nudges.py`.

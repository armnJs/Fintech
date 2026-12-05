# Recover-IQ — Execution Plan

> **Tagline:** *One case. One trail. Full visibility.*
> **Goal:** A working, demonstrable prototype of a mobile-first, auditable debt-collections platform for banks and NBFCs, built in a **30-hour hackathon window**.
> **Source:** `data-science-job-profile-summary.pdf` (problem statement and architecture summary)

---

## Table of Contents

1. [Vision, Scope & Success Criteria](#1-vision-scope--success-criteria)
2. [Product Requirements Document (PRD)](#2-product-requirements-document-prd)
3. [System Architecture](#3-system-architecture)
4. [System Design (Deep Dive)](#4-system-design-deep-dive)
5. [UI / UX Theory & Design System](#5-ui--ux-theory--design-system)
6. [Security, Privacy & Compliance Plan](#6-security-privacy--compliance-plan)
7. [Phase-wise Execution Plan](#7-phase-wise-execution-plan)
8. [Testing & Quality Plan](#8-testing--quality-plan)
9. [Demo Script & Scalability Story](#9-demo-script--scalability-story)
10. [Risks, Cut List & Definition of Done](#10-risks-cut-list--definition-of-done)

---

## 1. Vision, Scope & Success Criteria

### 1.1 Problem
Collections today is fragmented: overdue-account data lives in the core system, field agents work from paper or WhatsApp, digital reminders go out through a separate tool, and managers see stale numbers. Nobody can prove *who did what, when, and from where*.

### 1.2 Solution in One Line
A **single shared case record per overdue account** that the system scores, routes, tracks, collects on, and audits, visible in real time to agents, managers, and executives according to their role.

### 1.3 Guiding Principles
| # | Principle | What it means in practice |
|---|-----------|---------------------------|
| P1 | **One case, one trail** | `account_no` is unique; every action appends to one timeline; cases belong to the portfolio, not a device or agent. |
| P2 | **Explainable by default** | Every score, route, and escalation stores human-readable reasons. No black boxes. |
| P3 | **Compliance is code, not policy** | Quiet hours, frequency caps, and fair-practice rules are enforced in middleware and cannot be bypassed from the UI. |
| P4 | **Trust the server, not the client** | Payment status changes only on gateway-confirmed webhooks; offline writes are idempotent and validated. |
| P5 | **Real data only** | Leaderboards, sentiment, and dashboards derive from actual rows. No fabricated rankings. |
| P6 | **Works on a bad network** | The agent app is offline-first; sync is safe and duplicate-proof. |

### 1.4 Success Criteria (what the judges must see)
- [ ] 20-account CSV loads; the intentional duplicate is rejected and logged.
- [ ] Every case has a risk score with visible reasons; the queue is ranked.
- [ ] High-risk cases go to field agents by pin code and DPD bucket; low-risk go to digital self-cure.
- [ ] A nudge during quiet hours or past the frequency cap is **blocked and audited**.
- [ ] An agent works **offline**, checks in with GPS, records a Hindi/Marathi note and a PTP, then reconnects and syncs with **zero duplicates**.
- [ ] Manager and Exec views show the **same case state** with role-appropriate phone masking.
- [ ] A payment webhook moves `INITIATED → CONFIRMED`, issues a receipt, and a **duplicate webhook is rejected**.
- [ ] "Simulate Next Day" auto-escalates a broken PTP.
- [ ] City/state sentiment map reflects new notes.
- [ ] Audit trail is complete and tamper-evident.

### 1.5 Assumptions
- Team of 3–4 (Backend/Data, Agent PWA, Dashboards, Integrations/DevOps). If solo, follow the critical path in §7.8 and use the cut list in §10.2.
- Payments and messaging run in **test mode / simulator** with a webhook signature check.
- Timezone is **IST (Asia/Kolkata)** for quiet hours.
- Demo data is synthetic; no real borrower PII is used anywhere.

---

## 2. Product Requirements Document (PRD)

### 2.1 Personas & Roles

| Role | Code | Who | Primary goal | Access scope |
|------|------|-----|--------------|--------------|
| Field Agent | `AGENT` | Collections executive visiting borrowers | Know whom to visit next, log visits, collect or promise payment | Own assigned cases only |
| Level-1 Manager | `L1_MGR` | Team lead for a pin-code cluster | Balance workload, verify visits, handle escalations | Cases of agents in their team |
| Level-2 Manager | `L2_MGR` | Regional manager | Portfolio health, disputes, reassignment across teams | Region-wide cases, config read |
| Executive | `EXEC` | Head of collections | Collection rate, cost per recovery, sentiment, compliance | Aggregates plus audit read; masked PII |

### 2.2 Epics & User Stories

#### Epic A — Case Intake, Scoring & Routing
| ID | Story | Acceptance criteria |
|----|-------|---------------------|
| A1 | As an L2 manager, I upload a CSV of overdue accounts so cases are created. | Valid rows create exactly one case each; duplicates (same `account_no`, in file or DB) are rejected with a row-level error report; an import summary is audited. |
| A2 | As a manager, I see a risk score (0–100) with reasons per case. | Score and a `risk_reasons[]` list are stored; the UI shows the top 3 reasons and a "why?" drawer with full breakdown. |
| A3 | As an exec, I configure the default rule (missed EMIs ≥ N). | `system_config.default_emi_threshold` change re-evaluates `is_default` and writes audit entries. |
| A4 | As the system, I route high-risk cases to field and low-risk to digital. | Threshold is configurable; each routing decision stores a reason. |
| A5 | As a manager, I see auto-allocation to agents and can reassign. | Allocation uses pin code, DPD bucket, proximity, performance, risk, and load; reassignment requires a reason and is audited. |

#### Epic B — Field Agent App & Digital Self-Cure
| ID | Story | Acceptance criteria |
|----|-------|---------------------|
| B1 | As an agent, I see a prioritized worklist with full case history. | List sorted by priority score; each card shows DPD, amount, next action, and last contact. |
| B2 | As an agent, I check in at a visit with GPS and time. | Check-in stores `gps_lat/lng`, accuracy, server and device timestamps; check-in outside a configurable radius is flagged, not blocked. |
| B3 | As an agent, I work offline. | Worklist, case detail, and new logs are cached in IndexedDB; actions queue with client UUIDs; sync is idempotent; the UI always shows sync state. |
| B4 | As an agent, I record the borrower's statement by text or voice. | Language selectable (hi, mr, ta, en); transcript saved with timestamp, language, and sentiment; the audio blob is optional. |
| B5 | As the system, I send SMS/WhatsApp/email nudges with payment links. | Quiet hours (19:00–08:00 blocked) and weekly frequency cap enforced; blocked attempts logged with `blocked_reason`. |

#### Epic C — Payments, Promises & Escalations
| ID | Story | Acceptance criteria |
|----|-------|---------------------|
| C1 | As an agent or borrower, I can pay on the spot or via a link. | Payment row created as `INITIATED`; a receipt is generated only on confirmation. |
| C2 | As the system, I mark `PAID`/`CLOSED` only after gateway confirmation. | Webhook signature verified; `gateway_txn_id` unique; replays return 200 without side effects. |
| C3 | As an agent, I log a Promise-to-Pay. | PTP captures amount and date (not in the past); status `PENDING`. |
| C4 | As the system, I flag broken PTPs and escalate. | A job marks `PENDING` past-due promises `BROKEN`, bumps risk, creates a next action, and notifies L1. |
| C5 | As a borrower or agent, I can raise a dispute that routes to the right owner. | Case enters `DISPUTED`, nudges pause, and an owner is assigned by dispute type. |

#### Epic D — Visibility, Analytics & Learning
| ID | Story | Acceptance criteria |
|----|-------|---------------------|
| D1 | Role-based dashboards. | Collection rate, ageing buckets, cost per recovery, agent performance, live field activity; filtered by role scope. |
| D2 | City and state sentiment view. | Positive/Neutral/Negative aggregated at borrower, city, and state; map and table views. |
| D3 | Agent leaderboard. | Ranks computed from real recovered amounts and kept PTPs; ties are shown, not hidden. |
| D4 | Learning loop. | Payment cleared or PTP broken adjusts risk weights or next-best action; every adjustment is logged with a reason and is reviewable. |

#### Epic E — Security, Compliance & Architecture
| ID | Story | Acceptance criteria |
|----|-------|---------------------|
| E1 | Single shared record. | Two sessions on different roles see the same case state within ≤ 5 s of a change. |
| E2 | RBAC with masking. | Matrix in §6.3 enforced server-side and via DB row-level security. |
| E3 | Immutable audit. | Append-only `audit_logs`; UPDATE/DELETE blocked by DB trigger; hash chain verifiable. |
| E4 | Scalability plan. | A slide plus a working demonstration of tenant/portfolio columns and partition keys. |

### 2.3 Non-Functional Requirements
| Area | Target (MVP) |
|------|--------------|
| Performance | Worklist API p95 < 300 ms for 5k cases; dashboard load < 2 s |
| Availability | Agent app fully usable offline for ≥ 8 h of work |
| Consistency | Cross-session propagation ≤ 5 s |
| Security | OWASP ASVS L1 baseline; PII encrypted at rest; TLS everywhere |
| Accessibility | WCAG 2.1 AA for contrast and tap targets; Devanagari/Tamil fonts render correctly |
| Observability | Request ID on every call; structured logs; audit and app logs are separate |

### 2.4 Out of Scope (MVP)
Real bank-core integration, production KYC, real telephony/IVR, legal-notice generation, native mobile apps (PWA only), real payment settlement.

### 2.5 Product Metrics (shown on exec dashboard)
- **Collection rate** = recovered amount ÷ overdue amount in scope
- **Ageing** = outstanding by DPD bucket (1–30, 31–60, 61–90, 90+)
- **Cost per recovery** = (agent visit cost + nudge cost) ÷ recovered amount (cost constants in `system_config`)
- **PTP kept rate** = kept ÷ (kept + broken)
- **Contact rate**, **right-party-contact rate**, **nudge-to-payment conversion**

---

## 3. System Architecture

### 3.1 High-Level View

```
 ┌───────────────────────────────────────────────────────────────┐
 │                  Unified PWA (Next.js + Tailwind)             │
 │  ┌──────────────────────┐   ┌───────────────────────────────┐ │
 │  │ Field Agent (mobile) │   │ Manager / Exec (desktop)      │ │
 │  │ Dexie + SW offline   │   │ Recharts, Leaflet, GeoJSON    │ │
 │  └──────────┬───────────┘   └──────────────┬────────────────┘ │
 └─────────────┼──────────────────────────────┼──────────────────┘
               │ HTTPS (JWT)    SSE/WebSocket │
 ┌─────────────▼──────────────────────────────▼──────────────────┐
 │                       API Gateway (FastAPI)                   │
 │  Auth/RBAC ▸ Compliance Middleware ▸ Audit Middleware         │
 ├───────────┬────────────┬────────────┬─────────────┬───────────┤
 │ Case &    │ Field &    │ Payments & │ Nudge       │ Analytics │
 │ Allocation│ Sync       │ PTP        │ Dispatcher  │ & Learning│
 │ Engine    │ Service    │ Service    │             │ Worker    │
 └─────┬─────┴─────┬──────┴─────┬──────┴──────┬──────┴─────┬─────┘
       │           │            │             │            │
 ┌─────▼───────────▼────────────▼─────────────▼────────────▼─────┐
 │        PostgreSQL / Supabase  (RLS, triggers, pgcrypto)       │
 │  cases ▪ field_logs ▪ promises_to_pay ▪ payments ▪ nudges     │
 │  audit_logs (append-only, hash-chained) ▪ system_config       │
 └────────────────────────────────────────────────────────────────┘
       │                 │                    │
 ┌─────▼──────┐  ┌───────▼────────┐  ┌────────▼─────────────────┐
 │ STT (Sarvam│  │ Razorpay/Stripe│  │ Twilio / WhatsApp Cloud  │
 │ /Whisper)  │  │ test + webhook │  │ API or simulated outbox  │
 └────────────┘  └────────────────┘  └──────────────────────────┘
```

### 3.2 Technology Choices & Rationale (ADR summary)
| Decision | Choice | Why | Alternative kept in reserve |
|----------|--------|-----|-----------------------------|
| ADR-1 Frontend | Next.js (App Router) + Tailwind, one PWA | One codebase, role-switched views, fast to build | Vite + React |
| ADR-2 Offline | Dexie.js (IndexedDB) + Workbox service worker | Mature, queue-friendly | `idb` directly |
| ADR-3 Backend | **FastAPI** (Python) | Fast to write, pydantic validation, easy scoring/analytics code | Node + Fastify |
| ADR-4 DB | PostgreSQL (Supabase) | RLS, JSONB for audit, triggers, partitioning story | Plain Postgres in Docker |
| ADR-5 Real-time | Postgres `LISTEN/NOTIFY` → **SSE** stream | Simpler than WebSockets, enough for ≤ 5 s propagation | Supabase Realtime; 3 s polling fallback |
| ADR-6 Jobs | APScheduler / FastAPI background tasks | No extra infra in 30 h | Celery + Redis |
| ADR-7 Maps | Leaflet + OSM tiles; GeoJSON India states | No API key, free | Mapbox |
| ADR-8 Voice | Web Speech API for demo reliability; Sarvam/Whisper behind the same interface | Browser STT is zero-setup; adapter lets us swap | Bhashini |
| ADR-9 Payments | Razorpay test mode or an in-app gateway simulator with HMAC webhook | Webhook flow is what matters | Stripe test |
| ADR-10 Auth | Supabase Auth or FastAPI JWT with 4 seeded users | Fastest path to RBAC demo | Keycloak (scalability slide) |

### 3.3 Repository Layout
```
recover-iq/
├─ apps/
│  └─ web/                    # Next.js PWA
│     ├─ app/(agent)/         # mobile views
│     ├─ app/(manager)/       # desktop dashboards
│     ├─ lib/offline/         # dexie schema, outbox, sync client
│     ├─ lib/api/             # typed API client
│     └─ components/          # design-system primitives
├─ services/
│  └─ api/
│     ├─ app/main.py
│     ├─ app/core/            # config, security, rbac, audit, compliance
│     ├─ app/modules/         # cases, allocation, scoring, field, payments, nudges, analytics, learning
│     ├─ app/workers/         # scheduler, learning loop, ptp escalator
│     └─ tests/
├─ db/
│  ├─ migrations/
│  ├─ seed/                   # users, pincodes, sample_cases.csv (20 rows, 1 dup)
│  └─ policies/               # RLS + triggers
├─ docs/                      # plan.md, ADRs, demo-script.md, scalability.md
└─ docker-compose.yml
```

---

## 4. System Design (Deep Dive)

### 4.1 Data Model (extends the base schema)

```sql
-- Extensions
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('AGENT','L1_MGR','L2_MGR','EXEC')),
  manager_id UUID REFERENCES users(id),          -- L1 for agents, L2 for L1
  pincodes TEXT[] DEFAULT '{}',
  dpd_buckets TEXT[] DEFAULT '{}',               -- e.g. {'31-60','61-90'}
  home_lat NUMERIC(9,6), home_lng NUMERIC(9,6),
  max_active_cases INT DEFAULT 40,
  active BOOLEAN DEFAULT TRUE,
  portfolio_id UUID, tenant_id UUID              -- scalability hooks
);

CREATE TABLE cases (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_no TEXT UNIQUE NOT NULL,               -- strict duplicate prevention
  borrower_name TEXT NOT NULL,
  phone_encrypted BYTEA NOT NULL,
  phone_last4 TEXT NOT NULL,                     -- for masked display
  city TEXT, state TEXT, pincode TEXT,
  outstanding_amount NUMERIC(14,2) NOT NULL,
  emi_amount NUMERIC(14,2),
  missed_emis INT NOT NULL DEFAULT 0,
  dpd INT NOT NULL,
  dpd_bucket TEXT GENERATED ALWAYS AS (
    CASE WHEN dpd <= 30 THEN '1-30' WHEN dpd <= 60 THEN '31-60'
         WHEN dpd <= 90 THEN '61-90' ELSE '90+' END) STORED,
  is_default BOOLEAN NOT NULL DEFAULT FALSE,
  risk_score INT CHECK (risk_score BETWEEN 0 AND 100),
  risk_reasons JSONB DEFAULT '[]',
  channel TEXT CHECK (channel IN ('FIELD','DIGITAL')),
  channel_reason TEXT,
  status TEXT NOT NULL DEFAULT 'NEW'
    CHECK (status IN ('NEW','ASSIGNED','IN_PROGRESS','PTP_ACTIVE','DISPUTED','ESCALATED','PAID','CLOSED')),
  assigned_agent_id UUID REFERENCES users(id),
  sentiment TEXT CHECK (sentiment IN ('POSITIVE','NEUTRAL','NEGATIVE')),
  next_action TEXT, next_action_due TIMESTAMPTZ,
  version INT NOT NULL DEFAULT 1,                -- optimistic concurrency
  portfolio_id UUID, tenant_id UUID,
  created_at TIMESTAMPTZ DEFAULT now(), updated_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX ON cases (assigned_agent_id, status);
CREATE INDEX ON cases (pincode, dpd_bucket);
CREATE INDEX ON cases (risk_score DESC);

CREATE TABLE field_logs (
  id UUID PRIMARY KEY,                           -- client-generated UUID => idempotent
  case_id UUID NOT NULL REFERENCES cases(id),
  agent_id UUID NOT NULL REFERENCES users(id),
  visit_type TEXT CHECK (visit_type IN ('VISIT','CALL','NOTE')),
  gps_lat NUMERIC(9,6), gps_lng NUMERIC(9,6), gps_accuracy_m NUMERIC(8,2),
  distance_from_address_m NUMERIC(10,2), location_flag TEXT,
  checked_in_at TIMESTAMPTZ NOT NULL,            -- device time
  received_at TIMESTAMPTZ DEFAULT now(),         -- server time
  note_text TEXT, note_lang TEXT, note_sentiment TEXT,
  reason_code TEXT                               -- job loss, medical, dispute, etc.
);

CREATE TABLE promises_to_pay (
  id UUID PRIMARY KEY,                           -- client UUID
  case_id UUID NOT NULL REFERENCES cases(id),
  created_by UUID REFERENCES users(id),
  promised_amount NUMERIC(14,2) NOT NULL,
  promised_date DATE NOT NULL,
  status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','KEPT','BROKEN')),
  resolved_at TIMESTAMPTZ
);

CREATE TABLE payments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id UUID NOT NULL REFERENCES cases(id),
  gateway_txn_id TEXT UNIQUE,                    -- blocks double posting
  amount NUMERIC(14,2) NOT NULL,
  method TEXT CHECK (method IN ('LINK','UPI','CARD','CASH_RECEIPT')),
  status TEXT NOT NULL DEFAULT 'INITIATED' CHECK (status IN ('INITIATED','CONFIRMED','FAILED')),
  receipt_no TEXT UNIQUE, confirmed_at TIMESTAMPTZ
);

CREATE TABLE nudges (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id UUID NOT NULL REFERENCES cases(id),
  channel TEXT CHECK (channel IN ('SMS','WHATSAPP','EMAIL')),
  payment_link TEXT, sent_at TIMESTAMPTZ, blocked_reason TEXT,
  template_id TEXT, created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE audit_logs (
  id BIGSERIAL PRIMARY KEY,
  case_id UUID, actor_id UUID, actor_role TEXT,
  action TEXT NOT NULL, old_state JSONB, new_state JSONB,
  reason TEXT, request_id TEXT, ip INET,
  prev_hash TEXT, row_hash TEXT NOT NULL,        -- hash chain
  timestamp TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE system_config (
  key TEXT PRIMARY KEY, value JSONB NOT NULL, updated_by UUID, updated_at TIMESTAMPTZ DEFAULT now()
);
-- keys: default_emi_threshold(3), quiet_start_hour(19), quiet_end_hour(8),
--       max_nudges_per_week(3), max_nudges_per_day(1), field_risk_threshold(60),
--       checkin_radius_m(300), cost_per_visit, cost_per_nudge, retention_days

CREATE TABLE learning_events (                    -- explainable learning loop
  id BIGSERIAL PRIMARY KEY, case_id UUID, trigger TEXT, factor TEXT,
  old_weight NUMERIC, new_weight NUMERIC, rationale TEXT, created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE pincode_geo (pincode TEXT PRIMARY KEY, city TEXT, state TEXT, lat NUMERIC(9,6), lng NUMERIC(9,6));
CREATE TABLE webhook_events (event_id TEXT PRIMARY KEY, received_at TIMESTAMPTZ DEFAULT now(), payload JSONB);
```

### 4.2 State Machines

**Case lifecycle**
```mermaid
stateDiagram-v2
  [*] --> NEW: CSV intake
  NEW --> ASSIGNED: allocation (field) / queued (digital)
  ASSIGNED --> IN_PROGRESS: first contact logged
  IN_PROGRESS --> PTP_ACTIVE: promise logged
  PTP_ACTIVE --> IN_PROGRESS: promise broken (risk up)
  PTP_ACTIVE --> PAID: payment confirmed (full)
  IN_PROGRESS --> PAID: payment confirmed (full)
  IN_PROGRESS --> DISPUTED: dispute raised
  DISPUTED --> IN_PROGRESS: resolved
  IN_PROGRESS --> ESCALATED: repeated broken PTPs / manager flag
  ESCALATED --> IN_PROGRESS: manager action
  PAID --> CLOSED: reconciliation
  CLOSED --> [*]
```

**Payment**: `INITIATED → CONFIRMED | FAILED` (terminal; `CONFIRMED` is irreversible).
**PTP**: `PENDING → KEPT | BROKEN` (terminal). A job resolves based on confirmed payments ≥ promised amount by `promised_date` end of day.

All transitions go through a single `transition_case()` function that validates the move, bumps `version`, writes the audit row, and emits a real-time event, so there is no other way to mutate status.

### 4.3 Case Intake Pipeline
1. **Upload** CSV (L2/EXEC only) → stream parse with strict schema validation (pydantic).
2. **Normalize**: trim account numbers, normalize phone to E.164, map pin code → city/state via `pincode_geo`.
3. **Dedupe**: (a) in-file set check, (b) `INSERT ... ON CONFLICT (account_no) DO NOTHING RETURNING id`. Rows that conflict go to the rejection report.
4. **Classify default**: `is_default = missed_emis >= default_emi_threshold`.
5. **Score** (§4.4) → **Route** (§4.5) → **Allocate** (§4.6) → audit `CASE_CREATED`, `CASE_SCORED`, `CASE_ROUTED`.
6. **Report**: `{created, duplicates, invalid, rows[] with reasons}` returned to the UI and stored as an audit event.

### 4.4 Explainable Risk Scoring (rule-based v1)
Score = clamp(Σ weight × normalized_factor, 0, 100). Weights live in a `risk_weights` JSON in `system_config`, so the learning loop can adjust them and managers can review.

| Factor | Normalization | Default weight |
|--------|---------------|----------------|
| DPD | `min(dpd, 120) / 120` | 30 |
| Outstanding amount | percentile within portfolio | 15 |
| Missed EMIs | `min(missed, 6) / 6` | 20 |
| Broken PTPs (history) | `min(count, 3) / 3` | 15 |
| Contact failure streak | `min(failed_contacts, 5) / 5` | 10 |
| Negative sentiment | 1 if NEGATIVE, 0.5 if NEUTRAL | 5 |
| Default flag | 1 if `is_default` | 5 |

Each factor emits a reason object, for example:
```json
{"factor":"dpd","value":74,"points":18.5,"text":"74 days past due (61–90 bucket)"}
```
Reasons are sorted by points; the UI shows the top 3. Priority for the work queue = `risk_score × 0.7 + urgency × 0.3`, where urgency covers a due PTP today or an SLA near breach.

### 4.5 Channel Decision
```
if is_default or risk_score >= field_risk_threshold (60) or dpd_bucket == '90+':  FIELD
elif case is DISPUTED:                                                             MANUAL_REVIEW
else:                                                                              DIGITAL
```
The `channel_reason` string is stored. Digital cases that don't respond after N nudges (config) are **auto-promoted to FIELD** with an audit entry, which is a nice "learning" moment in the demo.

### 4.6 Allocation Engine
For each FIELD case, compute a fit score per eligible agent (active, `pincodes` contains case pincode or within radius, under `max_active_cases`):

```
fit = 0.35 * pincode_match      (1 exact, 0.5 neighbour pincode via geo distance, 0 otherwise)
    + 0.20 * dpd_bucket_match   (agent handles this bucket)
    + 0.15 * proximity          (1 - min(haversine_km(agent_home, case_geo)/25, 1))
    + 0.15 * performance        (agent recovery rate, last 30 d, smoothed with prior)
    + 0.10 * risk_skill         (senior agents get higher-risk cases)
    - 0.30 * load_penalty       (active_cases / max_active_cases)^2
```
- Process cases in descending risk order; pick the max-fit agent; record `fit_breakdown` in the audit `new_state` for explainability.
- **Workload balancing**: a rebalance endpoint redistributes when any agent exceeds 100% load or is marked inactive.
- **Reassignment**: manager picks a new agent plus a mandatory reason; case history travels with the case.

### 4.7 Field Check-in & Location Verification
- Browser Geolocation (`enableHighAccuracy`) at check-in; store lat/lng, accuracy, and device and server timestamps.
- Server computes `distance_from_address_m` (haversine vs geocoded pincode centroid for the MVP) and sets `location_flag = 'OUT_OF_RADIUS' | 'LOW_ACCURACY' | 'CLOCK_SKEW'` when device time differs from server receive time by more than a tolerance and the log was not queued offline.
- Flags don't block the agent (bad GPS happens); they surface to L1 for review.

### 4.8 Offline Sync Protocol (the part judges will poke)
**Client**
- Dexie stores: `cases`, `outbox`, `meta(lastSyncAt)`.
- Every mutation (check-in, note, PTP, payment-initiation) is written to `outbox` with `{uuid, type, payload, createdAt, attempt}` **and** applied optimistically to local state.
- A sync manager triggers on `online`, on app focus, and every 15 s while online.

**Server `POST /sync/push`**
```json
{ "device_id":"...", "items":[ {"uuid":"...","type":"FIELD_LOG","payload":{...}} ] }
```
- Each item is processed in its own savepoint: `INSERT ... ON CONFLICT (id) DO NOTHING`. Same UUID twice means `status: "DUPLICATE_OK"`, which the client treats as success.
- Response: per-item `{uuid, status: APPLIED | DUPLICATE_OK | REJECTED, reason}`.
- Validation re-runs server-side (e.g. PTP date, agent still assigned). Rejected items surface in a "Needs attention" tray; they aren't silently dropped.

**Server `GET /sync/pull?since=...`** returns changed cases and logs for the agent's scope, with `version` numbers.

**Conflict policy**
| Data | Policy |
|------|--------|
| Logs, notes, PTPs (append-only) | Never conflict; keyed by UUID |
| Case status / assignment | **Server wins**; the client shows "Case was reassigned" banner |
| Payment status | Server only; the client never writes it |

**Cache hygiene**: the cache holds only the agent's assigned cases; phone numbers are stored encrypted client-side (WebCrypto, key derived from the session) or revealed on-demand via click-to-call; the cache is wiped on logout and on remote deactivation.

### 4.9 Voice & Sentiment Pipeline
1. Agent taps the mic and chooses a language (hi-IN, mr-IN, ta-IN, en-IN).
2. STT adapter interface: `transcribe(audio|stream, lang) → {text, confidence}`; implementations: `WebSpeechAdapter` (default for demo), `SarvamAdapter`, `WhisperAdapter`.
3. The agent can **edit the transcript before saving**. The statement is the borrower's words, so it's stored verbatim, with `note_lang` and a timestamp.
4. Sentiment classifier (small LLM prompt or multilingual model) → `POSITIVE | NEUTRAL | NEGATIVE` plus a reason code (job loss, medical, dispute, intends to pay, etc.). Offline: the note is saved immediately and **sentiment is computed on sync**.
5. Case-level sentiment = recency-weighted majority of the last 3 notes. City/state rollups are `GROUP BY` with counts and a net score `(pos − neg) / total`.
6. Small-sample guard: show "insufficient data" for cities with fewer than 3 notes rather than a misleading colour.

### 4.10 Compliance Middleware (Nudges & Contact Rules)
Single choke point `can_contact(case, channel, now)`, evaluated before any nudge, and the **agent app calls the same function** to warn on out-of-hours calls:

| Rule | Logic | On violation |
|------|-------|--------------|
| Quiet hours | `now_IST` outside 08:00–19:00 | Block, `blocked_reason = QUIET_HOURS` |
| Weekly cap | count(sent in last 7 d) ≥ `max_nudges_per_week` | Block, `FREQ_CAP_WEEK` |
| Daily cap | ≥ `max_nudges_per_day` today | Block, `FREQ_CAP_DAY` |
| Dispute hold | status = `DISPUTED` | Block, `DISPUTE_HOLD` |
| Paid/closed | status in `PAID`,`CLOSED` | Block, `ACCOUNT_SETTLED` |
| Opt-out | borrower opted out of channel | Block, `OPT_OUT` |

A blocked attempt writes a `nudges` row (`sent_at = NULL`, `blocked_reason` set) **and** an `audit_logs` row. A **time-travel toggle** in the demo admin panel lets us fake "now" without waiting for 7 PM.

Nudge dispatcher: a scheduler picks DIGITAL cases due for a nudge → `can_contact` → render a template (language by borrower preference) with a signed, expiring payment link → send via provider adapter or **simulated outbox** (a UI inbox panel showing exactly what the borrower would receive).

### 4.11 Payments & Webhooks
```
Agent/Borrower ─► POST /payments/initiate ─► payments(INITIATED) ─► gateway order + link
Gateway ───────► POST /webhooks/payment  ─► verify HMAC ─► dedupe(event_id, gateway_txn_id)
                                           ─► BEGIN; lock case row; mark CONFIRMED;
                                              update outstanding; PAID if ≤ 0; receipt; audit; COMMIT
```
- **Idempotency**: `webhook_events.event_id` PK + `payments.gateway_txn_id` UNIQUE; a replay returns `200 {"status":"duplicate_ignored"}` and writes an audit entry (`WEBHOOK_DUPLICATE`).
- **Partial payments**: reduce outstanding, keep the case open, mark linked PTP `KEPT` if amount ≥ promised.
- **Receipt**: sequential `receipt_no`, PDF or HTML with masked account and txn ID, available to the agent and the borrower link.
- The client cannot set `PAID`; there is no endpoint for it.

### 4.12 PTP Escalation & "Simulate Next Day"
- Nightly job (and the manual **Simulate Next Day** button in the admin panel, which advances the app clock by 24 h) does:
  1. Find `PENDING` PTPs with `promised_date < today` and no confirmed payment → `BROKEN`.
  2. Case: risk reweighted (+broken-PTP factor), `next_action = 'ESCALATE_TO_L1'`, status `IN_PROGRESS` or `ESCALATED` after 2 breaks.
  3. Notify the L1 manager (in-app) and write the audit and learning events.
  4. Digital cases: queue a compliant nudge for the next permitted window.
- The app clock is a `now()` provider injected everywhere, so time-dependent logic is testable and demo-able.

### 4.13 Learning Loop (explainable, reviewable)
- **Triggers**: payment confirmed, PTP broken/kept, digital case unresponsive, agent outcome recorded.
- **v1 mechanism**: bounded, rule-based weight nudges (e.g. broken PTP ⇒ increase `broken_ptp` weight by ≤ 2 points per 20 observed outcomes, capped ±20% from baseline), plus **next-best-action** rules (e.g. "negative sentiment + job loss ⇒ offer restructuring PTP; call before visit").
- Every adjustment inserts a `learning_events` row with `rationale`. A **Manager Review** screen lists the changes and can **revert** one (audited).
- Never auto-applies changes beyond bounds; no hidden model.

### 4.14 Real-Time Shared State
- Any case mutation → `NOTIFY case_changed, '{case_id, version, type}'` → API SSE endpoint `/stream` filtered by the subscriber's RBAC scope → the client invalidates the React Query cache for that case.
- Optimistic concurrency: updates carry `If-Match: version`; the server returns `409` with the latest state on mismatch.

### 4.15 API Surface (MVP)
| Method | Path | Roles | Purpose |
|--------|------|-------|---------|
| POST | `/auth/login` | all | JWT |
| POST | `/cases/import` | L2, EXEC | CSV intake |
| GET | `/cases?scope=&sort=priority` | all (scoped) | Worklist/queue |
| GET | `/cases/{id}` | scoped | Detail with timeline |
| POST | `/cases/{id}/reassign` | L1, L2 | Reassign with reason |
| POST | `/cases/{id}/checkin` | AGENT | GPS visit |
| POST | `/cases/{id}/notes` | AGENT | Text/voice note |
| POST | `/cases/{id}/ptp` | AGENT | Promise to pay |
| POST | `/cases/{id}/dispute` | AGENT, L1 | Raise dispute |
| POST | `/sync/push`, GET `/sync/pull` | AGENT | Offline sync |
| POST | `/payments/initiate` | AGENT, system | Create payment/link |
| POST | `/webhooks/payment` | gateway (HMAC) | Confirmation |
| POST | `/nudges/dispatch` | system, L1+ | Run dispatcher |
| GET | `/analytics/*` | L1+ | Dashboards (scoped) |
| GET | `/analytics/sentiment?level=city\|state` | L1+ | Sentiment rollups |
| GET | `/audit?case_id=` | L2, EXEC | Audit trail |
| GET/PUT | `/config` | L2 read / EXEC write | Rules |
| POST | `/admin/simulate-next-day`, `/admin/set-clock` | EXEC (demo only) | Time travel |

### 4.16 Scalability Plan (design now, show on a slide)
| Stage | Shape | Key changes |
|-------|-------|-------------|
| **Pilot** (1 branch, ~5k cases) | Single API + Postgres | As built |
| **Region** (~500k cases) | API behind LB, 2–4 instances; read replica for dashboards; Redis cache/queue | Dashboard queries hit replica; materialized views for rollups |
| **Multi-region / multi-portfolio** (millions) | Kafka/SQS event bus; workers per concern; Postgres partitioned by `tenant_id/portfolio_id` (and `created_at` for logs); per-region data residency | Outbox pattern for events; audit to WORM storage; feature flags per tenant |

Already in the MVP schema to make this credible: `tenant_id`, `portfolio_id`, UUID PKs, append-only audit, idempotent endpoints, stateless API, time-provider abstraction.

---

## 5. UI / UX Theory & Design System

### 5.1 Design Principles (theory applied)
| Theory / Law | Application in Recover-IQ |
|--------------|---------------------------|
| **Jakob's Law** | Worklist behaves like a familiar to-do/delivery app; dashboards follow BI conventions (filters top, KPIs row, drill-down) |
| **Fitts's Law** | Primary actions (Check-in, Log note, Promise) are large (≥ 48 px) and sit in the **thumb zone** (bottom third) on mobile |
| **Hick's Law** | The case screen shows ≤ 4 primary actions; the rest go into a "More" sheet |
| **Progressive disclosure** | Cards show score + top reason; tap for a full breakdown and timeline |
| **Miller's Law / chunking** | KPIs in groups of ≤ 7; timeline grouped by day |
| **Gestalt (proximity, similarity)** | Related fields grouped in cards; consistent status chips |
| **Nielsen #1 Visibility of status** | Persistent sync pill (Online / Offline · 3 pending / Syncing / All synced); GPS acquiring indicator |
| **Nielsen #5 Error prevention** | Disable "Check-in" until a GPS fix; PTP date picker blocks past dates; confirm on destructive actions |
| **Postel / forgiving input** | Voice transcripts are editable; drafts autosave |
| **Peak-end rule** | The end of the visit flow shows a clear "Saved · will sync" confirmation, so agents trust the system |
| **Cognitive load theory** | One task per screen on mobile; avoid dense tables for agents |
| **Dashboard F-pattern** | Top-left holds the most important KPI (collection rate); detail below |
| **Colour theory** | Semantic colours plus icons/labels, so never colour alone; a colour-blind-safe diverging scale for sentiment |

### 5.2 Information Architecture
```
Agent (mobile, bottom nav)           Manager/Exec (desktop, left rail)
├─ Today (worklist)                  ├─ Overview (KPIs)
├─ Map (today's route, optional)     ├─ Queue & Allocation (L1/L2)
├─ Sync & Drafts                     ├─ Field Activity (live map + feed)
├─ Leaderboard / My progress         ├─ Sentiment (map + table)
└─ Profile                           ├─ Payments & PTP
                                     ├─ Escalations & Disputes
Case Detail (shared across roles,    ├─ Intake (CSV)
different action sets):              ├─ Compliance (blocked nudges, audit)
 Summary · Timeline · Contact ·      ├─ Learning Review
 Promises · Payments · Audit*        └─ Admin/Demo controls (EXEC)
 (*L2/EXEC)
```

### 5.3 Key Screens & Content

**Agent (mobile-first, 360–430 px)**
1. **Worklist**: header with date, sync pill, and "N visits today"; cards with priority rank, name (first name + initial), area, DPD chip, amount, top risk reason, next action, and a PTP-due-today badge. Filters: *Due today · High risk · Near me*.
2. **Case Detail**: sticky summary (amount, DPD, score ring); tabs: Timeline / Contact / Promises. Bottom action bar: **Check-in**, **Add note**, **Promise**, and **Collect**.
3. **Check-in sheet**: GPS status (accuracy bar), a mini-map with the pin, and visit type; the button is enabled once a fix exists. The offline state shows "Will be time-stamped now and synced later."
4. **Note capture**: a language chips row, a large mic button, a live transcript, an editable text area, reason chips, and Save. A small "AI sentiment will be added after sync" hint when offline.
5. **Promise to Pay**: amount (default = EMI), date picker, optional note.
6. **Collect**: amount, method (UPI QR / link / cash receipt), confirmation screen with **Awaiting confirmation → Paid** states; the receipt is shared via WhatsApp or SMS.
7. **My Progress**: today's visits, PTPs kept, and recovered amount; the leaderboard shows the agent's **real** rank and tied ranks fairly.

**Manager/Exec (desktop, ≥ 1280 px)**
- **Overview**: KPI tiles (Collection rate, Overdue ₹, Cost per recovery, PTP kept rate), ageing bar chart, trend line, agent performance table, and a live field-activity feed.
- **Queue & Allocation**: sortable table with score, reasons, channel, agent; bulk reassign with a reason dialog; a workload bar per agent.
- **Field Activity**: Leaflet map with check-in pins (flagged ones in amber), filter by agent/time, and a click-through to the case.
- **Sentiment**: India choropleth by state with a city bubble layer; a toggle for individual/city/state; a tooltip with counts and net score; a table twin for accessibility.
- **Compliance**: blocked nudges table (reason, time), audit explorer with a diff view (old → new), and a "verify chain" button.

### 5.4 Visual Design Tokens
| Token | Value / guideline |
|-------|-------------------|
| Typography | Inter (Latin) + **Noto Sans Devanagari / Tamil** fallbacks; base 16 px mobile; numerals tabular in tables |
| Spacing | 4 px grid; cards `p-4`; min tap target 48×48 px |
| Colour (semantic) | Primary indigo; Success green; Warning amber; Danger red; Info blue; Neutrals slate. Risk: Low (green) / Medium (amber) / High (red), **always with a text label** |
| Sentiment scale | Diverging, colour-blind-safe (e.g. teal ↔ grey ↔ orange/red) with a legend and numeric labels |
| Elevation | Cards `shadow-sm`; sheets/dialogs `shadow-lg` |
| Motion | ≤ 200 ms transitions; respect `prefers-reduced-motion` |
| Dark mode | Supported via CSS variables (agents work outdoors; a high-contrast light mode is the default) |
| Components | Button, Chip, Card, Sheet, Tabs, Table, Badge, KPI tile, SyncPill, ScoreRing, Timeline, EmptyState, Toast, MaskedText |

### 5.5 States Every Screen Must Handle
Loading (skeletons) · Empty (with next step) · Error (retry) · Offline (banner plus queued actions) · Permission denied (explain which role is needed) · Stale data (timestamp "Updated 2 min ago") · Conflict ("Case reassigned" with a reload action).

### 5.6 Accessibility & Localization
- WCAG AA contrast, visible focus rings, ARIA labels on icon buttons, chart data tables as fallbacks.
- UI strings externalized (`next-intl`); agent UI available in English + Hindi at minimum; Marathi/Tamil strings as time permits.
- Dates and currency formatted with `en-IN` (₹, lakh/crore grouping).
- Tone for borrower-facing messages: respectful, non-threatening, aligned to fair-practice norms (see §6.7).

---

## 6. Security, Privacy & Compliance Plan

### 6.1 Threat Model (STRIDE-lite)
| Threat | Example | Mitigation |
|--------|---------|------------|
| **S**poofing | Stolen JWT; forged payment webhook | Short-lived JWT (15 min) + refresh; HMAC-signed webhooks with timestamp tolerance; device binding for agents (post-MVP) |
| **T**ampering | Edit audit rows; client sets `PAID` | Append-only trigger + hash chain; no endpoint to set payment status; server-side validation of all sync items |
| **R**epudiation | "I never visited" / "I never changed that" | Immutable audit with actor, role, IP, request ID, before/after |
| **I**nformation disclosure | Phone numbers leaked to wrong role; cache on lost phone | Masking, RLS, field-level encryption, encrypted offline cache, remote wipe on deactivation, no PII in logs/URLs |
| **D**enial of service | CSV bomb; webhook flood | Upload size and row limits; rate limiting; request timeouts |
| **E**levation of privilege | Agent reads other agents' cases (IDOR) | Server-side scope checks plus Postgres **RLS**; UUIDs (non-guessable); tests for every endpoint × role |

### 6.2 Authentication & Session
- Email + password (bcrypt/argon2) or Supabase Auth; 4 seeded demo accounts: `agent@`, `l1@`, `l2@`, `exec@` (demo passwords documented in `docs/` only, never in production config).
- JWT claims: `sub`, `role`, `team_id`, `portfolio_id`, `exp`. Refresh token rotation; logout invalidates the refresh token.
- Brute-force protection: 5 attempts per 15 min per account/IP.
- Idle timeout on manager sessions (30 min); the agent PWA uses longer sessions but requires re-auth on app restart after 12 h and wipes the cache on logout.

### 6.3 RBAC & Data Masking Matrix
| Capability | AGENT | L1_MGR | L2_MGR | EXEC |
|------------|:-----:|:------:|:------:|:----:|
| View cases | Own assigned | Own team | Region | Aggregates + drill-down (masked) |
| Phone number | Full on assigned case via click-to-call (reveal logged) | Masked `+91 ******1234` | Masked | Masked |
| Address | Assigned only | Masked to locality | Locality | City/state only |
| Check-in / notes / PTP | ✅ own | ❌ (view) | ❌ (view) | ❌ |
| Reassign | ❌ | ✅ team | ✅ region | ❌ |
| Import CSV | ❌ | ❌ | ✅ | ✅ |
| Edit config | ❌ | ❌ | read | ✅ (audited) |
| Audit trail | ❌ | Case-level read | ✅ | ✅ |
| Dashboards | Own progress | Team | Region | All |
| Admin/demo controls | ❌ | ❌ | ❌ | ✅ (feature flag) |

Enforcement is in three layers: **UI hides**, **API dependency checks** (`require_role`, `scope_filter`), and **Postgres RLS** as the last line of defense.

### 6.4 Data Protection
| Data | At rest | In transit | In UI/logs |
|------|---------|------------|------------|
| Phone | `pgcrypto` / app-level AES-256-GCM (`phone_encrypted`), key from env/KMS | TLS 1.2+ | Masked by role; never logged |
| Account no. | Plain (needed for uniqueness) but masked in UI to last 4 for non-agents | TLS | Masked in logs |
| GPS | Stored with the log; precise only for L1+ audit | TLS | Not shown to borrowers |
| Voice audio | Not stored by default (transcript only); if stored, encrypted with a short TTL | TLS | N/A |
| Secrets | Env vars / secret manager; never in the repo | — | — |

Also: secure cookies (`HttpOnly; Secure; SameSite=Lax`), strict CSP, CORS allow-list, input validation on every endpoint (pydantic), parameterized queries only, dependency scanning (`pip-audit`, `npm audit`), and secret scanning pre-commit.

### 6.5 Audit Trail Design
- Every state-changing call is wrapped by audit middleware that records: `actor_id`, `actor_role`, `action`, `case_id`, `old_state`, `new_state`, `reason`, `request_id`, `ip`.
- **Immutability**: DB role used by the app has `INSERT`/`SELECT` only on `audit_logs`; a `BEFORE UPDATE OR DELETE` trigger raises an exception as defence in depth.
- **Tamper evidence**: `row_hash = SHA256(prev_hash || canonical_json(row))`; a "Verify chain" endpoint recomputes and flags the first broken link.
- **Read access to PII** (e.g. phone reveal) is audited too (`PHONE_REVEALED`).
- Post-MVP: ship the audit stream to WORM/object-lock storage.

### 6.6 Payment & Webhook Security
- Verify the gateway signature over the raw body; reject if the timestamp is older than 5 min.
- Idempotency table (`webhook_events`) plus the `gateway_txn_id` UNIQUE constraint.
- Amount and case match check: the webhook amount must match the initiated payment's amount (or be a valid partial).
- Row lock (`SELECT ... FOR UPDATE`) on the case during confirmation to prevent races.
- Payment links are signed, expiring, single-case-scoped tokens; no PII in the URL.

### 6.7 Compliance & Fair-Practice Controls
| Control | Implementation |
|---------|----------------|
| Contact-time window | 08:00–19:00 IST enforced by `can_contact` (digital) and a warning/log flag for agent calls |
| Frequency limits | Daily/weekly caps via `system_config` |
| Dispute handling | `DISPUTED` pauses nudges and routes to an owner |
| Respectful messaging | Approved templates only; no free-text blasts; no threats or third-party disclosure; messages never reveal debt details beyond the borrower |
| Consent & opt-out | Per-channel opt-out flag honoured by the dispatcher |
| Data retention | `retention_days` config; a job anonymizes closed cases past retention (keeps aggregates and audit hashes) |
| Grievance trail | Disputes and complaints are first-class audit events |

> Note for the pitch: these controls follow the *spirit* of RBI fair-practice guidance for recovery agents. Present them as configurable, not as legal advice or certification.

### 6.8 Secure SDLC for the Hackathon
- `.env.example` only; no secrets committed. Pre-commit: `gitleaks`, `ruff`/`eslint`.
- Security tests are part of the test plan (§8): IDOR matrix, webhook replay, audit immutability, masking.
- A short `SECURITY.md` listing known MVP limitations (e.g. device binding, WAF, KMS) is honest and scores well.

---

## 7. Phase-wise Execution Plan

> **Timeline:** 30 hours, aligned to the original plan, with an hour-0 setup block and an explicit hardening window. Parallel tracks assume 4 people: **BE** (backend/data), **AG** (agent PWA), **DB** (dashboards), **INT** (integrations/devops/demo). Each phase has an **exit gate**; do not start the next phase's dependents until it's green.

### 7.1 Phase 0 — Kickoff & Foundations (Hour 0–1)
| Task | Owner |
|------|-------|
| Create monorepo, branch strategy (trunk + short-lived feature branches), CI lint/test | INT |
| `docker-compose` (Postgres, API, web); `.env.example` | INT |
| Agree on API contract (OpenAPI stub) and shared TypeScript types | BE + AG |
| Design tokens + Tailwind config; component stubs | AG/DB |
| Prepare the **20-row sample CSV** (1 duplicate, varied pin codes/DPD/amounts, 3 cities, 2 states) | INT |

**Exit gate:** everyone can run the stack locally with one command; contract agreed.

### 7.2 Phase 1 — Core Engine & RBAC (Hour 1–6)
| # | Deliverable | Owner | Done when |
|---|-------------|-------|-----------|
| 1.1 | PostgreSQL schema, migrations, indexes, `pincode_geo` seed | BE | All tables in §4.1 created |
| 1.2 | **4 seeded users** (Agent, L1, L2, Exec) + agents with pin codes/buckets | BE | Login works for all four |
| 1.3 | Auth (JWT), `require_role`, scope filters, RLS policies | BE | IDOR tests pass for AGENT vs other agent's case |
| 1.4 | Audit middleware + append-only trigger + hash chain | BE | Update/delete on `audit_logs` fails; verify-chain OK |
| 1.5 | CSV intake with dedupe and rejection report | BE | 20 rows → 19 cases + 1 rejected duplicate |
| 1.6 | Risk scoring with reasons; default rule; channel decision | BE | Every case has score + reasons + channel |
| 1.7 | Allocation engine v1 + reassign endpoint | BE | Cases assigned by pin code/bucket/load; fit breakdown audited |
| 1.8 | `system_config` + config API | BE | Threshold change re-routes on re-score |
| 1.9 | App shell: login, role-based route guards, layout, SyncPill stub | AG/DB | Role switch lands on the right home screen |
| 1.10 | Intake screen (upload + results) | DB | Shows created/rejected counts and per-row errors |

**Exit gate (Phase 1):** Upload CSV → duplicate rejected → ranked queue with reasons → auto-allocation visible. Audit rows present for each step.

### 7.3 Phase 2 — Field Agent PWA (Hour 6–14)
| # | Deliverable | Owner | Done when |
|---|-------------|-------|-----------|
| 2.1 | Worklist (priority sorted, filters, cards) | AG | Matches API priority order |
| 2.2 | Case detail with timeline, history, call/visit logs | AG | Timeline merges logs, PTPs, payments, nudges |
| 2.3 | GPS check-in (Geolocation, accuracy gating, mini-map) | AG | Log has lat/lng/time; server flags computed |
| 2.4 | **Offline layer**: Dexie schema, outbox, optimistic updates, SW caching of the app shell and API GETs | AG | App loads and works with network off |
| 2.5 | `/sync/push` + `/sync/pull` with idempotency and per-item results | BE | Replaying the same batch creates 0 duplicates |
| 2.6 | Note capture: text + voice (Web Speech adapter, hi/mr/ta/en), editable transcript | AG | Hindi/Marathi sample saved with timestamp |
| 2.7 | PTP creation (validated), dispute raise | AG + BE | PTP appears on the manager's view |
| 2.8 | Sentiment classification on note save/sync + city/state aggregation endpoint | BE/INT | Note changes city sentiment counts |
| 2.9 | Masking: agent click-to-call reveal audited; managers see masked | BE | Verified in the UI per role |
| 2.10 | SSE `/stream` + client cache invalidation | BE + AG | Manager sees the agent's update ≤ 5 s |

**Exit gate (Phase 2):** Demo step 3 works end-to-end: offline → check-in → voice note → PTP → reconnect → clean sync → manager sees it.

### 7.4 Phase 3 — Digital Self-Cure & Payments (Hour 14–22)
| # | Deliverable | Owner | Done when |
|---|-------------|-------|-----------|
| 3.1 | `can_contact` compliance engine + config-driven rules | BE | Unit tests for each rule in §4.10 |
| 3.2 | Nudge dispatcher + templates + signed payment links + simulated outbox UI | BE + INT | Outbox panel shows the borrower-facing message |
| 3.3 | Blocked-nudge logging (`nudges.blocked_reason` + audit) | BE | Quiet-hour and cap blocks visible in the Compliance view |
| 3.4 | Admin clock (`set-clock`, `simulate-next-day`) | BE | All time logic uses the injected clock |
| 3.5 | Payment initiation (link/UPI/cash receipt) | BE + AG | `INITIATED` row appears |
| 3.6 | Webhook endpoint: HMAC verify, idempotency, row lock, `CONFIRMED`, `PAID`, receipt | BE | Replay returns `duplicate_ignored`; no double posting |
| 3.7 | Receipt page (digital receipt for borrower) | AG/DB | Receipt shows masked account + txn ID |
| 3.8 | PTP escalator job → `BROKEN`, risk bump, L1 notification, auto-promote unresponsive digital → field | BE | "Simulate Next Day" escalates the sample broken PTP |
| 3.9 | Escalations & Disputes screen for managers | DB | Shows owner, reason, and age |
| 3.10 | Gateway simulator page (fire success/duplicate/failed webhook buttons) | INT | Demo step 5 repeatable |

**Exit gate (Phase 3):** Demo steps 2 and 5 work. Payment never marks `PAID` without confirmation; a duplicate webhook is provably rejected.

### 7.5 Phase 4 — Dashboards, Learning & Polish (Hour 22–27)
| # | Deliverable | Owner | Done when |
|---|-------------|-------|-----------|
| 4.1 | Overview dashboard: collection rate, ageing, cost per recovery, PTP kept rate | DB + BE | Numbers reconcile with SQL spot-checks |
| 4.2 | Agent performance table + live field activity feed + Leaflet visit map | DB | Pins appear after a check-in |
| 4.3 | Sentiment map (GeoJSON states, city bubbles), table twin, small-sample guard | DB | Map shifts after a new negative note |
| 4.4 | Agent progress + **real** leaderboard | AG/DB | Rank derived only from DB data |
| 4.5 | Learning loop worker + Learning Review screen with revert | BE + DB | A confirmed payment/broken PTP creates a `learning_events` row with rationale |
| 4.6 | Role-scoped views verified (L1 vs L2 vs Exec) | BE | Matrix test green |
| 4.7 | Audit explorer + verify-chain button | DB | Visible diff of old→new state |

### 7.6 Phase 5 — Hardening, Demo Polish & Rehearsal (Hour 27–30)
| Task | Owner |
|------|-------|
| Seed script to reset the DB to demo state in < 30 s (`make demo-reset`) | INT |
| Fix top-10 bugs; run the security test suite; empty/error/offline states pass | All |
| Record a **backup demo video** of the full flow | INT |
| Scalability slide + architecture diagram + metrics | INT/DB |
| Two full timed rehearsals (≤ 6 min demo); assign who clicks and who narrates | All |
| Freeze code at **H-29**; only demo-blocking fixes after | All |

### 7.7 Phase Summary & Gates
| Phase | Hours | Primary outcome | Demo step enabled |
|-------|-------|-----------------|-------------------|
| 0 Foundations | 0–1 | Repo, stack, contract | — |
| 1 Core Engine & RBAC | 1–6 | Intake, scoring, routing, allocation, audit, RBAC | Step 1 |
| 2 Field Agent PWA | 6–14 | Worklist, GPS, offline, voice, PTP, real-time | Steps 3, 4 |
| 3 Self-Cure & Payments | 14–22 | Compliance, nudges, payments, escalation | Steps 2, 5 |
| 4 Dashboards & Learning | 22–27 | Analytics, sentiment map, leaderboard, learning loop | Step 4 (enhanced) |
| 5 Hardening & Rehearsal | 27–30 | Stable, rehearsed, backed-up demo | Step 6 + full run |

### 7.8 Critical Path (if the team is small)
`Schema → Auth/RBAC → Intake+Scoring → Allocation → Worklist → Check-in → Offline Sync → Webhook/Payments → Compliance blocks → Simulate Next Day → Manager dashboard → Sentiment map`.
Anything off this path can be simulated or cut (see §10.2).

---

## 8. Testing & Quality Plan

| Layer | What | Tooling |
|-------|------|---------|
| Unit | Scoring factors and reasons; `can_contact` rules (boundary: 07:59/08:00/18:59/19:00 IST); allocation fit; state machine transitions; clock provider | `pytest` |
| API/Integration | CSV dedupe; sync idempotency (replay x3 ⇒ 1 row); webhook HMAC + replay; RBAC matrix (role × endpoint × scope); audit immutability | `pytest` + test DB |
| Security | IDOR attempts, forged webhook, tampered JWT, SQL-injection payloads in notes, audit UPDATE/DELETE | scripted + manual |
| E2E | Demo script, automated for the main path (offline toggle via CDP `Network.emulateNetworkConditions`) | Playwright |
| Offline | Airplane mode, flaky network, app killed mid-sync, clock skew | Manual + Playwright |
| UX/accessibility | Tap targets, contrast, keyboard path on dashboards, Hindi/Marathi text rendering | Lighthouse + manual |
| Data integrity | Dashboard KPIs vs raw SQL; leaderboard vs payments | SQL spot-checks |

**Must-pass regression list before freeze:** duplicate rejection · quiet-hour block + audit · offline sync no duplicates · phone masking per role · webhook replay ignored · broken PTP escalation · audit chain verifies · sentiment map updates.

---

## 9. Demo Script & Scalability Story

**Target length: 6 minutes. Practise with the DB reset between runs.**

| Step | Action (who) | Proof point to say out loud |
|------|--------------|-----------------------------|
| 1. Intake & routing (L2) | Upload the 20-row CSV | "19 cases, 1 duplicate rejected. Risk scores come with reasons. High-risk went to field agents by pin code; low-risk to self-cure." |
| 2. Compliance (EXEC/L1) | Set the clock to 20:30; dispatch nudges; then trigger a 4th nudge in a week | "Blocked, logged with a reason, and in the immutable audit trail." |
| 3. Field + offline + voice (AGENT, phone view) | Go offline → check-in → record a Hindi/Marathi note → log a PTP → go online | "Queued with client UUIDs, synced once, no duplicates. Timestamp and GPS are proof of visit." |
| 4. Shared state (L1/EXEC) | Open the same case in a second session; show the sentiment map shift and masked phone | "One record, three roles, same truth, different permissions." |
| 5. Payment & escalation | Fire the webhook (`INITIATED → CONFIRMED`), show the receipt, replay it, then **Simulate Next Day** | "Paid only on gateway confirmation. Duplicate rejected. Broken promise auto-escalated, and the learning loop logged why risk changed." |
| 6. Scalability slide | Show the pilot → region → multi-region diagram | "Stateless API, tenant/portfolio keys, partitioning, event bus, read replicas, and WORM audit." |

**Fallbacks:** pre-recorded video; `demo-reset` script; browser Web Speech failing ⇒ typed note; GPS failing ⇒ a "demo location" override flag (visible and audited, only in demo mode).

---

## 10. Risks, Cut List & Definition of Done

### 10.1 Risk Register
| Risk | Likelihood | Impact | Mitigation |
|------|:---------:|:------:|------------|
| Offline sync bugs (duplicates/lost writes) | High | High | Build and test sync **first** in Phase 2; client UUIDs + `ON CONFLICT`; replay tests |
| Voice STT unreliable for Hindi/Marathi | Medium | Medium | Web Speech default + editable transcript; typed fallback; pre-test phrases |
| Geolocation denied or inaccurate on the demo device | Medium | Medium | Demo-mode override flag; test on the actual phone and HTTPS (required for geolocation and service workers) |
| Payment gateway setup delays | Medium | Medium | Use the built-in simulator with the same HMAC contract; real gateway is a bonus |
| Time sinks in map/GeoJSON styling | Medium | Low | Start with the table + bubble map; add the choropleth last |
| Real-time flakiness | Low | Medium | SSE with 3 s polling fallback |
| Scope creep | High | High | Phase gates; freeze at H-29; cut list below |
| Wi-Fi at the venue | Medium | High | Run the stack locally; demo video backup |

### 10.2 Cut List (drop in this order if behind)
1. Real STT provider integrations (keep Web Speech + typed fallback)
2. Real WhatsApp/Twilio (keep the simulated outbox)
3. Choropleth (keep city bubbles + table)
4. Proximity-based allocation (keep pin code + bucket + load)
5. Learning-loop weight adjustments (keep next-best-action rules + the `learning_events` log)
6. RLS (keep API-layer scoping; mention RLS in the roadmap), **but never cut audit, masking, offline idempotency, or webhook idempotency**

### 10.3 Definition of Done (MVP)
- [ ] All six demo steps run from a clean `make demo-reset` without manual DB edits
- [ ] Every must-pass regression in §8 is green
- [ ] RBAC matrix verified for all four roles on both the UI and the API
- [ ] Audit chain verifies; app DB user cannot update or delete audit rows
- [ ] No real PII or secrets in the repo; `.env.example` and `SECURITY.md` present
- [ ] README with one-command setup, architecture diagram, demo script, and known limitations
- [ ] Backup demo video recorded; the scalability slide is ready

---

### Appendix A — Sample CSV Columns
`account_no, borrower_name, phone, city, state, pincode, outstanding_amount, emi_amount, missed_emis, dpd`
(20 rows; one duplicate `account_no`; spread across at least 3 cities and 2 states; at least 6 rows with DPD > 60; at least 5 low-risk rows with DPD < 30.)

### Appendix B — Default Config Values
```json
{
  "default_emi_threshold": 3,
  "field_risk_threshold": 60,
  "quiet_start_hour": 19,
  "quiet_end_hour": 8,
  "max_nudges_per_day": 1,
  "max_nudges_per_week": 3,
  "checkin_radius_m": 300,
  "digital_unresponsive_promote_after": 3,
  "retention_days": 1095,
  "cost_per_visit": 250,
  "cost_per_nudge": 2
}
```

### Appendix C — Definitions
**DPD** Days Past Due · **PTP** Promise to Pay · **NBFC** Non-Banking Financial Company · **RLS** Row-Level Security · **WORM** Write Once Read Many · **SSE** Server-Sent Events · **IDOR** Insecure Direct Object Reference.

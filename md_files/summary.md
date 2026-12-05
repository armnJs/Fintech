# Recover-IQ — Problem Statement & Architecture Summary

> **Source Document:** `data-science-job-profile-summary.pdf`  
> **Core Tagline:** *"One case. One trail. Full visibility."*

---

## Executive Objective

Build a working, demonstrable prototype of **Recover-IQ**—a mobile-first, auditable debt collections platform for banks and NBFCs that unifies overdue-account data, field agent activity, digital outreach, and executive visibility into a **single shared case record per account**.

---

## Functional Requirements (5 Pillars)

### 1. Case Intake, Scoring & Routing
- **Case Intake:** Load overdue accounts (including Days Past Due / DPD) and generate **exactly one case per account** with strict duplicate prevention.
- **Risk Scoring:** Calculate a dynamic risk score with **explainable reasons** for every case (using AI or rule-based logic) and rank the work queue by priority.
- **Default Classification:** Implement a configurable rule to automatically flag borrowers who cross a set threshold of missed EMIs as **defaults**.
- **Channel Decision:** Route high-risk cases to **field agents** and lower-risk cases to an automated **digital self-cure** track.
- **Case Allocation:** Assign cases to agents based on **pin code, DPD bucket, proximity, performance, and risk**, with support for reassignment and workload balancing.

### 2. Field Agent App & Digital Self-Cure
- **Agent Mobile App:** Mobile-first interface featuring a prioritized worklist, full case history, and call/visit logs.
- **Visit & Location Tracking:** Stamp every field visit with the **exact time and GPS location** at check-in so managers can verify activity.
- **Offline Capability:** Cache data locally for weak-connectivity areas and sync safely once the signal returns (using client-generated UUIDs to prevent duplicates).
- **Borrower Note Capture:** Allow agents to record a borrower's actual statement (reason for non-payment, promised date, circumstances) via text or **multilingual local speech-to-text** (Hindi, Marathi, Tamil, etc.), saved to the case with a timestamp.
- **Digital Nudges:** Send automated **SMS, WhatsApp, and email** reminders containing secure payment links while enforcing **frequency caps** and **quiet hours**.

### 3. Payments, Promises & Escalations
- **Payment Collection:** Support both on-the-spot payment capture and secure payment links, issuing an **instant digital receipt** to the borrower.
- **Payment Confirmation:** Mark a case as `PAID` or `CLOSED` **only after payment gateway confirmation**, preventing double posting.
- **Promise-to-Pay (PTP) & Escalation:** Track all payment promises, automatically flag broken or overdue promises for the next action or manager escalation, and route disputes to the right owner.

### 4. Visibility, Analytics & Learning
- **Role-Based Dashboards:** Live views tracking **collection rate, ageing, cost per recovery, agent performance, and real-time field activity**.
- **City & State Sentiment View:** Aggregate borrower repayment sentiment (`Positive` / `Neutral` / `Negative`) at the **individual, city, and state** levels.
- **Agent Motivation:** Agent progress view and leaderboard (**strictly backed by real data**, no fabricated rankings).
- **Learning Loop:** Feed recovery outcomes back into risk scores and next-best actions while keeping the logic explainable and open to manager review.

### 5. Security, Compliance & Architecture
- **Single Shared Record:** Agents, managers, and executives see consistent, real-time case statuses across separate sessions—cases belong to the portfolio, not a device or agent.
- **Role-Based Access Control (RBAC):** Enforce least-privilege permissions across four roles (`AGENT`, `L1_MGR`, `L2_MGR`, `EXEC`) with encryption, masked customer data, and a data-retention policy.
- **Audit & Compliance:** Maintain a complete immutable audit trail logging every action, and enforce contact-time and fair-practice rules.
- **Scalability Plan:** Demonstrate a credible rollout path from a single branch pilot to a multi-region, multi-portfolio deployment.

---

## Recommended System Architecture

- **Frontend (`React / Next.js + Tailwind CSS` Unified PWA):**
  - Role-switched views (mobile-first Field Agent worklist + desktop Manager/Executive dashboards) from one codebase.
  - Offline sync layer using **IndexedDB (`Dexie.js`) + Service Workers** with client-generated `UUID`s.
  - **Leaflet (OpenStreetMap)** for live GPS visit verification and **Recharts / GeoJSON** for the India City & State Sentiment heatmap.
- **Backend (`FastAPI` or `Node.js`):**
  - **Case & Allocation Engine:** Deduplicates accounts, computes explainable risk scores, flags defaults, and balances agent workloads.
  - **Compliance Middleware:** Enforces quiet hours (e.g., `8 AM–7 PM` permitted / `19:00–08:00` quiet) and frequency caps, writing immutable records to `audit_logs`.
  - **Learning Loop Worker:** Recalculates risk weights and next-best actions on payment clearance or broken PTPs, logging reasoning for manager review.
- **AI & External Integrations:**
  - **Multilingual Speech-to-Text:** Sarvam AI, Bhashini, Whisper, or Web Speech API.
  - **Sentiment Pipeline:** Classifies borrower notes (`Positive` / `Neutral` / `Negative`) and rolls up by city and state.
  - **Payments & Nudges:** Razorpay/Stripe test mode (or simulator) with webhook confirmation; Twilio/WhatsApp Cloud API (or simulated outbox).

---

## Core Database Schema (`PostgreSQL / Supabase`)

| Table | Key Columns |
| :--- | :--- |
| `users` | `id`, `name`, `role` (`AGENT`, `L1_MGR`, `L2_MGR`, `EXEC`), `pincodes[]`, `dpd_buckets[]`, `active` |
| `cases` | `id`, `account_no` (`UNIQUE`), `borrower_name`, `phone_encrypted`, `city`, `state`, `pincode` |
| `field_logs` | `id`, `case_id`, `agent_id`, `visit_type`, `gps_lat`, `gps_lng`, `checked_in_at`, `note_text` |
| `promises_to_pay` | `id`, `case_id`, `promised_amount`, `promised_date`, `status` (`PENDING`, `KEPT`, `BROKEN`) |
| `payments` | `id`, `case_id`, `gateway_txn_id` (`UNIQUE`), `amount`, `method`, `status` (`INITIATED`, `CONFIRMED`) |
| `nudges` | `id`, `case_id`, `channel` (`SMS`, `WHATSAPP`, `EMAIL`), `payment_link`, `sent_at`, `blocked_reason` |
| `audit_logs` | `id`, `case_id`, `actor_id`, `action`, `old_state` (`JSONB`), `new_state` (`JSONB`), `timestamp` |
| `system_config` | `default_emi_threshold`, `quiet_start_hour`, `quiet_end_hour`, `max_nudges_per_week` |

---

## 30-Hour Hackathon MVP Build Plan

| Phase | Hours | Deliverables |
| :--- | :---: | :--- |
| **1. Core Engine & RBAC** | `0–6` | PostgreSQL schema + 4 seeded demo accounts (`Agent`, `L1`, `L2`, `Exec`) |
| **2. Field Agent PWA** | `6–14` | Mobile-first prioritized worklist, full case history, and GPS check-in |
| **3. Digital Self-Cure & Payments** | `14–22` | Digital nudge dispatcher with working quiet hours & frequency caps |
| **4. Dashboards & Demo Polish** | `22–30` | Manager/Executive dashboards (Collection Rate, Ageing, Cost per Recovery, Sentiment Map) |

---

## Winning Demo Flow (6 Steps)

1. **Intake & Routing:** Upload a 20-account CSV (with 1 intentional duplicate). Show duplicate rejection, pin-code Field Agent routing for high-DPD/risk cases, and Digital Self-Cure routing for low-risk cases.
2. **Compliance Proof:** Trigger a nudge during quiet hours (or past the frequency cap) and show the block + audit trail entry.
3. **Field Agent Offline + Voice:** Enable browser Offline Mode, GPS check-in, record a Hindi/Marathi borrower statement via voice-to-text, log a PTP, then reconnect and watch it sync cleanly.
4. **Real-Time Shared State:** Switch to Manager/Executive view—show the exact same case updated, the city/state sentiment map shifting, and role-appropriate phone masking.
5. **Payment & Escalation:** Fire the payment gateway webhook (`INITIATED → PAID`) with a digital receipt (and reject a duplicate webhook), then click **"Simulate Next Day"** to auto-escalate a broken PTP.
6. **Scalability Slide:** Show rollout from a single branch pilot to multi-region/multi-portfolio using Kafka/SQS, read replicas, and PostgreSQL tenant/portfolio partitioning.

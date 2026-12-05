# Recover-IQ — Auditable Debt Collections Platform

> *"One case. One trail. Full visibility."*

For the full runbook, RBAC demo accounts, 6-step walkthrough, architecture map, and extension playbook, see [STEP_BY_STEP_GUIDE.md](./STEP_BY_STEP_GUIDE.md).

Prototype implementation of **Recover-IQ** for banks and NBFCs, built with **FastAPI + SQLAlchemy (SQLite runtime + PostgreSQL RLS schema)** and **Next.js 15 + Tailwind CSS + Dexie.js (IndexedDB) + Leaflet + Recharts**.

## Project Structure

- `backend/` — FastAPI API, explainable risk scoring & allocation engine, compliance middleware (quiet hours & frequency caps), multilingual sentiment classifier, idempotent offline UUID sync & payment gateway webhooks, and `pytest` verification suite.
- `backend/db/postgres_schema.sql` — Production PostgreSQL DDL with `UNIQUE` deduplication constraints, `JSONB`, and Row-Level Security (RLS) policies across `AGENT`, `L1_MGR`, `L2_MGR`, and `EXEC`.
- `backend/data/sample_overdue_accounts.csv` — 20 overdue accounts + 1 intentional duplicate (`LN-CSV-2005`) for intake & routing testing.
- `frontend/` — Unified Next.js 15 PWA (`manifest.json`, `sw.js`, IndexedDB offline queue) with role-switched views:
  1. **Command Center** (Collection rate, ageing chart, India GPS & sentiment Leaflet map, real-data agent leaderboard, explainable learning loop, audit trail, scalability plan)
  2. **Intake & Routing** (CSV upload/sample loader, duplicate rejection, risk reasons, pin-code allocation & manager reassignment)
  3. **Field Agent PWA** (Mobile-first prioritized worklist, GPS check-in, multilingual voice-to-text & note capture, offline IndexedDB queue & sync, PTP & on-spot capture, dispute routing)
  4. **Self-Cure & Payments** (Digital nudges, simulated IST quiet-hours/frequency-cap compliance proof, idempotent gateway webhooks, digital receipts, and `+1d` broken PTP auto-escalation)

## Running Locally

### 1. Backend (FastAPI on port 8000)
```powershell
cd backend
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend (Next.js PWA on port 3000)
```powershell
cd frontend
npm run dev
```
App URL: `http://localhost:3000`

### 3. Run Backend Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

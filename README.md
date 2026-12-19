# FinPilot AI — Unified Financial Intelligence Platform

**FinPilot AI** is an enterprise-grade, multi-tenant financial intelligence and operations platform powered by the **Google Gemini API** (`google-genai` SDK, Interactions API) for reasoning, document understanding, and multi-agent orchestration—combined with **deterministic Python (`Decimal`) and validated SQLAlchemy queries** as the single source of truth for all financial calculations.

---

## Table of Contents
1. [How FinPilot AI Works](#1-how-finpilot-ai-works)
2. [Architecture Overview](#2-architecture-overview)
3. [Project Structure](#3-project-structure)
4. [Prerequisites & Environment Setup](#4-prerequisites--environment-setup)
5. [Running the Application (Backend + Frontend)](#5-running-the-application-backend--frontend)
6. [Demo Credentials & Multi-Tenant Roles](#6-demo-credentials--multi-tenant-roles)
7. [How to Utilize Each Module](#7-how-to-utilize-each-module)
8. [Security, RBAC & Financial Guardrails](#8-security-rbac--financial-guardrails)
9. [Database Migrations (Alembic)](#9-database-migrations-alembic)
10. [Testing & Verification](#10-testing--verification)
11. [Deploying to Google Cloud (Cloud Run, Cloud SQL & Vertex AI)](#11-deploying-to-google-cloud-cloud-run-cloud-sql--vertex-ai)

---

## 1. How FinPilot AI Works

FinPilot AI separates **AI reasoning** from **financial math**:

1. **User Request / Action** → Submitted via the React + TypeScript UI (`frontend/`) or REST API (`/api/v1/*`).
2. **Server-Side Security Gate** → Verifies the JWT Bearer token, resolves `organization_id`, `user_id`, and RBAC `permissions` from the database (`src/finpilot/security/auth.py`), and checks for prompt-injection attempts.
3. **Central AI Brain (`FinPilotBrain`)** → Routes natural-language requests to the best specialist among **33 AI agents** (`src/finpilot/agents/catalog.py`) and injects organization-scoped **Financial Memory** context.
4. **Centralized Gemini Service (`GeminiService`)** → Every AI agent calls a single reusable service (`src/finpilot/ai/client.py`) using `google-genai` (`client.interactions.create`), with task-complexity model selection, structured JSON validation, multi-turn `previous_interaction_id`, streaming, retries, logged fallbacks, rate limiting, caching, and token/cost logging to `agent_executions`.
5. **Deterministic Calculation & Approved Tools** → Whenever numbers are needed (P&L, Working Capital, Current/Quick Ratio, DSO/DPO/CCC, AR/AP Aging, GST, Bank Reconciliation, Statistical Forecasts, Scenario Simulations), Gemini invokes strictly validated tools (`src/finpilot/tools/registry.py`) backed by Python `Decimal` and org-scoped SQLAlchemy queries (`src/finpilot/tools/financial_engine.py`). **Gemini never invents or computes accounting totals.**
6. **Human-in-the-Loop Governance** → Sensitive actions (duplicate holds, month-end closing workflows, document verification, disbursement approvals) create persistent `ApprovalRequestRecord` items requiring authorized sign-off in the **Approval Center**.

---

## 2. Architecture Overview

```text
React 18 + TypeScript + Vite + Tailwind (Pure Air & Mist Theme)
   │  /api/v1/* (JWT Bearer Auth + TanStack Query + Recharts)
   ▼
FastAPI Modular Monolith (src/finpilot/api/main.py & v1.py)
   ├── Security & Auth      : JWT, PBKDF2-SHA256, RBAC, Org Isolation, AuditLog
   ├── Central Gemini Layer : GeminiService (google-genai Interactions API)
   ├── Multi-Agent System   : FinPilotBrain + 33 Specialist Agents + ADK Bridge
   ├── Financial Engine     : Decimal P&L, Ratios, Aging, GST, Budget Variance
   ├── Secure SQL Agent     : sqlparse AST Validator (SELECT-only + org_id filter)
   ├── Reconciliation       : Exact, Fuzzy Vendor, Tolerance & Partial Matching
   ├── Predictive Analytics : OLS Trend Forecasting + MAE + Z-Score Anomalies
   ├── Document Intelligence: PDF, PNG/JPG/WEBP, CSV, XLSX Extraction & Verification
   ├── Investigation Engine : Evidence Bundle Aggregation + Case Lifecycle
   └── Workflow Automation  : Trigger → Agent → Approval → Action → Audit
   ▼
SQLAlchemy 2.x + Alembic (32 Tables) ──► SQLite (local) / Cloud SQL PostgreSQL (prod)
```

---

## 3. Project Structure

```text
Project/
├── .env.example                 # Template environment configuration
├── alembic.ini                  # Alembic migration config
├── alembic/versions/            # Database schema migrations (32 tables)
├── Dockerfile                   # Cloud Run container image
├── pyproject.toml               # Python project & pytest configuration
├── requirements.txt             # Backend Python dependencies
├── docs/                        # Audit, architecture, schema, API & design docs
│   ├── MASTER_PROMPT.md
│   ├── BACKEND_AUDIT.md / BACKEND_ARCHITECTURE.md / DATABASE_SCHEMA.md
│   ├── AI_AGENT_ARCHITECTURE.md / API_DOCUMENTATION.md / BACKEND_ROADMAP.md
│   └── FRONTEND_AUDIT.md / FRONTEND_ARCHITECTURE.md / DESIGN_SYSTEM.md / API_INTEGRATION_MAP.md
├── scripts/
│   └── verify_gemini.py         # Live Gemini API connectivity probe
├── src/finpilot/
│   ├── config.py                # Pydantic Settings (models, timeouts, DB, JWT)
│   ├── ai/                      # Centralized GeminiService, CostTracker, schemas
│   ├── agents/                  # BaseFinPilotAgent, 33-agent catalog, FinPilotBrain
│   ├── api/                     # FastAPI app, CORSMiddleware, /api/v1 router
│   ├── db/                      # SQLAlchemy engine, 32-table ORM models, multi-tenant seed
│   ├── documents/               # PDF/Image/CSV/XLSX DocumentProcessor
│   ├── security/                # JWT, PBKDF2 hashing, RBAC, prompt & audit guards
│   ├── services/                # FinancialSQL, Reconciliation, Analytics, Investigation, Workflows
│   └── tools/                   # Deterministic financial_engine & strict ToolRegistry
├── tests/                       # Backend pytest suite (16 tests)
└── frontend/                    # React + TypeScript + Vite + Tailwind CSS app
    ├── package.json
    ├── vite.config.ts           # Dev proxy (/api -> http://127.0.0.1:8000) & Vitest config
    ├── tailwind.config.js       # Pure Air & Mist color palette tokens
    └── src/
        ├── context/             # AuthContext & ThemeContext
        ├── lib/                 # apiClient (Bearer interceptor & streaming) & formatters
        ├── types/               # Shared TypeScript API contracts
        ├── components/          # AppShell, UI Primitives, StructuredAIResponse
        ├── pages/               # Dashboard, Copilot, Agents, Documents, Operations, Intelligence, Risk, Workflows, Admin
        └── test/                # Vitest + React Testing Library suite (4 tests)
```

---

## 4. Prerequisites & Environment Setup

- **Python** `3.11+`
- **Node.js** `20+` (`v22.23.2` verified) and **npm**
- **Google Gemini API Key** from [Google AI Studio](https://aistudio.google.com/apikey)

### Configure Environment Variables
1. Copy the template if you do not already have `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Set `GEMINI_API_KEY` (and a strong `JWT_SECRET_KEY` for production) inside `.env`.

| Variable | Purpose | Default |
|---|---|---|
| `GEMINI_API_KEY` | Google AI Studio API key (`AI_PROVIDER_MODE=gemini_api`) | `""` |
| `GEMINI_MODEL` | Default Gemini model | `gemini-4-hydrogen` |
| `GEMINI_FALLBACK_MODEL` | Logged fallback model on transient failure | `gemini-3.5-flash-lite` |
| `GEMINI_REASONING_MODEL` | Complex financial analysis & investigations | `gemini-4-neon` |
| `GEMINI_FAST_MODEL` | Fast routing & conversational responses | `gemini-3.5-flash-lite` |
| `GEMINI_DOCUMENT_MODEL` | Multimodal PDF/image extraction | `gemini-4-hydrogen` |
| `GEMINI_SUMMARIZATION_MODEL` | Executive report summarization | `gemini-3.5-flash-lite` |
| `AI_PROVIDER_MODE` | `gemini_api` or `vertex_ai` | `gemini_api` |
| `GCP_PROJECT_ID` | GCP Project ID (`geminisprint26del-4696`) | `""` |
| `GCP_LOCATION` | Vertex AI region | `us-central1` |
| `DATABASE_URL` | SQLAlchemy URL (SQLite local or Cloud SQL PostgreSQL) | `sqlite:///./finpilot.db` |
| `JWT_SECRET_KEY` | Signing secret for session JWTs | dev default |
| `CORS_ORIGINS` | Allowed frontend origins | `http://localhost:5173,...` |

> **Never** commit `.env`, API keys, or service-account JSON files to GitHub, and never expose `GEMINI_API_KEY` in frontend code.

### Install Dependencies (First Time Only)
```powershell
# Backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Frontend
Set-Location frontend
npm install
Set-Location ..
```

---

## 5. Running the Application (Backend + Frontend)

### Step 1: Verify Gemini Connectivity
```powershell
.\.venv\Scripts\python.exe scripts/verify_gemini.py
```
Expected output: `"connected": true` with `"reply": "OK"`.

### Step 2: Initialize/Migrate Database (Optional Fresh Start)
If upgrading from an older local prototype `finpilot.db`, remove the old `.db` file or run Alembic on a fresh database:
```powershell
.\.venv\Scripts\alembic.exe upgrade head
```
*(When the FastAPI server starts, `init_db()` and `seed_sample_data()` also initialize tables and seed demo data automatically if empty.)*

### Step 3: Start the Backend Server (Terminal 1)
```powershell
.\.venv\Scripts\python.exe -m uvicorn finpilot.api.main:app --app-dir src --host 127.0.0.1 --port 8000 --reload
```
- Interactive OpenAPI Swagger Docs: `http://127.0.0.1:8000/docs`
- Health Endpoint: `http://127.0.0.1:8000/health`

### Step 4: Start the Frontend Dev Server (Terminal 2)
```powershell
Set-Location frontend
npm run dev
```
- Open the UI at `http://localhost:5173` (Vite automatically proxies `/api/*` and `/health` to `http://127.0.0.1:8000`).

---

## 6. Demo Credentials & Multi-Tenant Roles

The seeded database includes two isolated organizations so you can test both RBAC and multi-tenant isolation immediately:

| Organization | Email | Password | Role | Capabilities |
|---|---|---|---|---|
| **FinPilot Demo Corp (Org 1)** | `cfo@finpilot.demo` | `FinPilotDemo!2026` | `cfo` | Full access: all modules, reconciliation, approvals, investigations, workflows, team & audit logs |
| **FinPilot Demo Corp (Org 1)** | `viewer@finpilot.demo` | `ViewerPass!2026` | `viewer` | Read-only financial views (`finance:read` only; admin/write/approval controls hidden & blocked server-side) |
| **Acme Isolated Holdings (Org 2)** | `cfo@acme-isolated.demo` | `TenantTwo!2026` | `cfo` | Separate tenant (`INR` currency) — cannot access any Org 1 transactions, invoices, or documents |

You can also register a brand-new organization directly from the **Create Organization** tab on the login screen.

---

## 7. How to Utilize Each Module

1. **Executive Financial Dashboard (`/`)**
   - View 8 live KPI cards (Revenue, Expenses, Gross Profit, Net Profit, Cash, AR, AP, Working Capital) and 10 interactive Recharts charts.
   - Switch reporting periods (`All Time`, `Today`, `Last 7/30 days`, `Current/Previous Month`, `Quarter`, `FY`, or `Custom`) and click **AI Executive Brief** for a Gemini explanation grounded in the verified metrics.
2. **AI Finance Copilot (`/copilot`)**
   - **Structured Multi-Agent Mode:** Ask natural-language questions (e.g., *"What is our current financial position?"* or *"Identify duplicate payments"*). `FinPilotBrain` routes to the right specialist, executes deterministic tools, and renders KPI cards, findings, citations, and token telemetry.
   - **Streaming Text Mode:** Streams real-time tokens via `/api/v1/ai/chat/stream`.
   - **Natural Language SQL Mode:** Converts plain-English data questions into validated, read-only, `organization_id`-scoped `SELECT` queries via `/api/v1/ai/sql`.
3. **AI Agents Workspace (`/agents`)**
   - Browse all **33 specialist agents** across 8 domains (Executive, Accounting, Document & Transaction, Risk & Audit, Treasury, Operational, Tax & Compliance, Planning), inspect their permitted tools, view persisted execution logs, and run tasks directly.
4. **Document Intelligence (`/documents`)**
   - Drag and drop **PDF, PNG, JPG/JPEG, WEBP, CSV, or XLSX** invoices, receipts, bank statements, POs, or contracts.
   - Gemini extracts structured fields (vendor, invoice number, GSTIN/tax ID, tax rate, subtotal, total, line items) with SHA-256 duplicate-file detection and confidence scoring. Authorized users can review and **Confirm & Verify** before accounting use.
5. **Transactions & Bank Reconciliation (`/transactions`, `/reconciliation`)**
   - Filter ledger transactions, trigger **Investigate** on flagged items (e.g. `TX-1006`), or run the deterministic **Bank Reconciliation Engine** to spot exact matches, fuzzy vendor matches, and short-pay variances (e.g. `TX-1005` vs `BNK-9005`).
6. **Investigations (`/investigations`)**
   - Start a case for any transaction; FinPilot aggregates the transaction, vendor/customer invoices, bank lines, reconciliation exceptions, and approvals, asks Gemini for root-cause analysis, and lets reviewers add notes and transition status (`under_review`, `awaiting_approval`, `resolved`, `dismissed`).
7. **AP, AR, Expenses, Vendors, Customers & Procurement (`/payables`, `/receivables`, `/expenses`, `/vendors`, `/customers`, `/procurement`)**
   - Track overdue customer receivables (e.g. `AR-2026-102`), duplicate vendor bills (`INV-2026-001` & `INV-2026-001-DUP`), and aging buckets (`current`, `1-30`, `31-60`, `61-90`, `90+` days).
8. **Cash Flow, Forecasting, Budgeting, Profitability & Scenario Simulator (`/cash-flow`, `/forecasting`, `/budgeting`, `/profitability`, `/simulator`)**
   - Create/update category budgets, view OLS statistical forecasts with 90% confidence intervals & MAE backtest metrics, and test what-if revenue/expense/hiring/AR-delay scenarios computed strictly on the backend (`/api/v1/analytics/simulate`).
9. **Risk, Tax, Audit & Month-End Closing (`/risk`, `/tax`, `/audit`, `/month-end`)**
   - Review anomaly & revenue-leakage alerts (flagged for human review, never falsely labeled confirmed fraud), deterministic GST (`Output GST - Input Tax Credit`), and immutable `AuditLog` trails.
10. **Workflow Builder, Approval Center, Reports & Administration (`/workflows`, `/approvals`, `/reports`, `/integrations`, `/ai-usage`, `/team`, `/settings`)**
    - Build `Trigger -> Agent -> Approval` workflows, execute them with idempotency, approve/reject requests in the Approval Center, generate & export P&L / Balance Sheet / Cash Flow / Tax reports, inspect truthful integration connectivity, and monitor Gemini token usage & cost.

---

## 8. Security, RBAC & Financial Guardrails

- **No Untrusted Tenant/Role Claims:** `organization_id` and `permissions` are always resolved server-side from the signed JWT and active `User` record.
- **Read-Only Financial SQL Guard:** `sqlparse` rejects `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, comments, stacked queries, and unlisted tables, and wraps table access with `WHERE organization_id = :org_id`.
- **Prompt Injection & Secret Protection:** Explicit prompt-injection patterns are blocked (`400 Bad Request`), and API keys/tokens/card numbers are masked in logs.
- **Strict Tool Validation:** Every Gemini tool call validates arguments against `extra="forbid"` Pydantic schemas and verifies both agent allowlists and user RBAC permissions before execution.

---

## 9. Database Migrations (Alembic)

```powershell
# Apply all migrations
.\.venv\Scripts\alembic.exe upgrade head

# Create a new migration after changing src/finpilot/db/models.py
.\.venv\Scripts\alembic.exe revision --autogenerate -m "describe_change"
```

---

## 10. Testing & Verification

```powershell
# Backend test suite (16 tests: GeminiService, SQL security, RBAC, tenant isolation, finance engine, reconciliation, analytics, investigations, workflows)
.\.venv\Scripts\python.exe -m pytest -v

# Live Gemini API connectivity check
.\.venv\Scripts\python.exe scripts/verify_gemini.py

# Frontend unit & integration tests (4 tests) + TypeScript check + Vite production build
Set-Location frontend
npm test
npm run build
```

---

## 11. Deploying to Google Cloud (Cloud Run, Cloud SQL & Vertex AI)

1. **Zero-Rewrite Vertex AI Upgrade:** Set `AI_PROVIDER_MODE=vertex_ai`, `GCP_PROJECT_ID=geminisprint26del-4696`, and `GCP_LOCATION=us-central1` in Cloud Run environment variables—`GeminiService` automatically switches to `genai.Client(vertexai=True, ...)` using IAM/ADC without changing any specialist agent.
2. **Cloud SQL PostgreSQL:** Set `DATABASE_URL=postgresql+psycopg://<user>:<pass>@<host>:5432/finpilot` (install `psycopg[binary]` via `pip install -e ".[postgres]"`).
3. **Container Build & Deploy:** A production [Dockerfile](file:///c:/Users/hp/Downloads/Project/Dockerfile) is included at the repository root (`alembic upgrade head && uvicorn finpilot.api.main:app --host 0.0.0.0 --port ${PORT:-8080}`).
4. **Frontend Hosting:** Build `frontend/dist` with `npm run build` and deploy to Cloud Storage + Cloud CDN, Firebase Hosting, or serve behind Cloud Run with `VITE_API_BASE_URL` pointing to your backend URL.

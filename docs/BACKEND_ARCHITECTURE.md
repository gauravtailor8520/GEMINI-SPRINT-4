# FinPilot AI — Backend Architecture

## 1. Architectural Pattern
FinPilot AI uses a **Modular Monolith** built on Python 3.11 + FastAPI + SQLAlchemy 2.x + Alembic, designed for Cloud Run deployment and Cloud SQL (PostgreSQL) persistence (with SQLite supported for local development and automated testing).

```
HTTP / OpenAPI (/api/v1/*)
   │
   ▼
Security Middleware & Auth Dependency
(JWT Verification, RBAC Permissions, Org Isolation, Rate Limiting, Audit Log)
   │
   ├──► Central AI Brain (FinPilotBrain) ──► 30 Specialist Agents ──► Centralized GeminiService (google-genai)
   │                                               │                        │
   │                                               ▼                        ▼
   │                                      Strict ToolRegistry      AgentExecution + Usage Telemetry
   │
   ├──► Deterministic Financial Services (Python Decimal + Validated SQLAlchemy)
   │      ├── Financial Calculations (P&L, Balance Sheet, Ratios, DSO/DPO/CCC, GST, Variance)
   │      ├── Secure NL-to-SQL Engine (sqlparse AST validation + org_id enforcement)
   │      ├── Bank Reconciliation Engine (exact, tolerance, fuzzy, partial/multi-invoice)
   │      ├── Predictive Analytics & Anomaly Detection (statistical baselines + backtesting)
   │      ├── Document Intelligence (PDF, PNG/JPG, XLSX, CSV + Gemini + human verification)
   │      ├── Unified Investigation Engine (evidence aggregation + persisted cases)
   │      ├── AP / AR & Payment Preparation Services
   │      └── Workflow Automation Engine (Trigger -> Condition -> Agent -> Approval -> Action -> Audit)
   │
   └──► Persistence Layer (SQLAlchemy ORM + Alembic Migrations)
```

## 2. Core Guarantees
1. **Single AI Provider Layer:** Every LLM call routes through `GeminiService` (`google-genai` SDK).
2. **Numerical Determinism:** Gemini never invents financial totals; Python `Decimal` and validated SQL queries produce all numbers.
3. **Server-Side Multi-Tenant Security:** `organization_id` and `permissions` come exclusively from verified server-side JWT/session records, never from untrusted request bodies.

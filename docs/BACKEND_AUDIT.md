# FinPilot AI — Backend Audit Report

**Audit Date:** 2026-12-18  
**Scope:** Full inspection of `src/finpilot/`, `tests/`, `scripts/`, `docs/`, `pyproject.toml`, and `requirements.txt`.

## 1. Current State Inventory

| Area | Current Implementation | Classification | Notes |
|---|---|---|---|
| Web Framework | FastAPI 0.168.3 + Uvicorn 0.58.0 (`src/finpilot/api/main.py`) | **Working (Needs Expansion)** | 10 prototype endpoints exist (`/health`, `/ai/verify`, `/ai/usage`, `/agents`, `/copilot/ask`, `/copilot/stream`, `/agents/{id}/run`, `/documents/analyze`, `/finance/*`); missing versioned `/api/v1/*` contract. |
| Gemini Integration | `GeminiService` (`src/finpilot/ai/client.py`) using `google-genai` 3.11.1 Interactions API | **Working (Needs Persistence Logging)** | Live connectivity verified (`gemini-3.5-flash-lite` / `gemini-4-hydrogen`). Has retries, fallback logging, caching, rate limiting, structured JSON, function calling, and streaming. Missing DB persistence of `AgentExecution` per org/user. |
| AI Agent Orchestration | 22 specialist agents + `FinPilotBrain` (`src/finpilot/agents/`) | **Partially Working** | 22 agents implemented; prompt specifies 30 specialist agents across 8 domains (missing Controller, Business Strategy, Journal Entry, Revenue Leakage, Continuous Audit, Vendor Risk, Customer Credit Risk, Treasury/Cash Shortage/Payment Planning, Procurement, Compliance, Budgeting). |
| Database Schema | 6 SQLAlchemy tables (`src/finpilot/db/models.py`) on SQLite/PostgreSQL | **Partially Working** | Uses `Numeric(14,2)` properly; missing multi-tenant `organizations`, `users`, `roles`, `permissions`, `financial_periods`, `accounts`, `vendors`, `customers`, `invoice_items`, `bank_accounts`, `payments`, `expenses`, `purchase_orders`, `journal_entries`, `reconciliation_records`, `budgets`, `forecasts`, `financial_statements`, `alerts`, `investigations`, `workflows`, `ai_conversations`, `agent_executions`, `audit_logs`. |
| Database Migrations | None (`Base.metadata.create_all`) | **Missing** | Requires Alembic configuration and initial schema migration. |
| Authentication & Security | `UserContext` dataclass stub | **Missing** | No real JWT auth, password hashing, session verification, org-isolation enforcement, prompt-injection filtering, or persistent `AuditLog`. |
| Financial Business Logic | `src/finpilot/tools/financial_engine.py` | **Partially Working** | Has summary, P&L, working capital, cash flow, reconciliation, duplicate detection. Missing quick ratio, AR/AP aging, DSO, DPO, Cash Conversion Cycle, budget utilization, variance analysis, GST breakdown. |
| Document Intelligence | `src/finpilot/documents/processor.py` | **Partially Working** | Supports PDF/PNG/JPEG/WEBP/TXT/CSV via Gemini. Missing XLSX parsing, confidence scoring, human verification state, page references, and transaction linking. |
| Financial SQL Agent | Parameterized query tool only | **Missing** | Missing validated NL-to-SQL service with SQL parser (`sqlparse`), read-only table allowlist, and mandatory `organization_id` predicate enforcement. |
| Bank Reconciliation | Basic exact match on `bank_ref` | **Partially Working** | Missing fuzzy vendor matching, date/amount tolerance, partial/multi-invoice matching, and persisted `ReconciliationRecord` workflow. |
| Predictive Analytics & ML | Stubbed scenario agent | **Missing** | Missing statistical forecasting (revenue, expense, cash flow), backtest evaluation, anomaly detection, late-payment risk, and revenue leakage detection. |
| Investigation Engine | Basic investigator agents | **Missing** | Missing unified evidence aggregator by `transaction_id` + persisted `Investigation` cases. |
| AP / AR & Workflow Engine | Basic `ApprovalRequestRecord` | **Missing** | Missing full AP/AR lifecycle, aging, payment prep, and stateful `Trigger -> Condition -> Agent -> Approval -> Action -> Audit` workflow engine. |
| Deployment | Local `uvicorn` only | **Missing** | Missing `Dockerfile` and Cloud Run deployment config. |

## 2. Preservation Decisions
- **Preserve** `src/finpilot/ai/client.py`, `cost_tracker.py`, and `models.py` (centralized `GeminiService` architecture is solid and live-verified).
- **Preserve** `Decimal`/`Numeric` accounting rules and strict `ToolRegistry` validation pattern.
- **Upgrade** incrementally to a modular monolith under `src/finpilot/` with backward compatibility for existing verification scripts and tests.

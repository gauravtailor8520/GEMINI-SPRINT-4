# FinPilot AI — API Documentation (`/api/v1`)

All `/api/v1/*` endpoints (except `/api/v1/auth/login` and `/api/v1/auth/register`) require `Authorization: Bearer <token>` and derive `organization_id` and `role` strictly from the verified token.

## Endpoint Groups
- **Auth & Identity:** `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `GET /api/v1/users`, `GET /api/v1/organizations`
- **Dashboard:** `GET /api/v1/dashboard/overview`, `GET /api/v1/dashboard/financial-health`
- **AI Copilot:** `POST /api/v1/ai/chat`, `GET /api/v1/ai/conversations`, `POST /api/v1/ai/investigate`, `POST /api/v1/ai/explain-metric`
- **Agents:** `GET /api/v1/agents`, `POST /api/v1/agents/{agent_id}/execute`, `GET /api/v1/agents/executions`
- **Documents:** `POST /api/v1/documents/upload`, `GET /api/v1/documents`, `GET /api/v1/documents/{document_id}`, `POST /api/v1/documents/{document_id}/extract`, `POST /api/v1/documents/{document_id}/verify`
- **Transactions & Investigation:** `GET /api/v1/transactions`, `GET /api/v1/transactions/{transaction_id}`, `POST /api/v1/transactions/{transaction_id}/investigate`
- **Reconciliation:** `GET /api/v1/reconciliation`, `POST /api/v1/reconciliation/run`, `GET /api/v1/reconciliation/exceptions`
- **Accounts Payable & Receivable:** `GET /api/v1/payables`, `GET /api/v1/payables/aging`, `GET /api/v1/payables/approvals`, `GET /api/v1/receivables`, `GET /api/v1/receivables/aging`, `GET /api/v1/receivables/collections`
- **Analytics & Forecasting:** `GET /api/v1/analytics/revenue`, `GET /api/v1/analytics/expenses`, `GET /api/v1/analytics/cash-flow`, `GET /api/v1/analytics/profitability`, `GET /api/v1/analytics/forecast`
- **Reports:** `GET /api/v1/reports`, `POST /api/v1/reports/generate`, `GET /api/v1/reports/export`
- **Workflows & Approvals:** `GET /api/v1/workflows`, `POST /api/v1/workflows/{workflow_id}/execute`, `GET /api/v1/workflows/executions`, `GET /api/v1/approvals`, `POST /api/v1/approvals/{approval_id}/approve`, `POST /api/v1/approvals/{approval_id}/reject`

Interactive OpenAPI documentation is automatically served at `/docs` and `/openapi.json`.

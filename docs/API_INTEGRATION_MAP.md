# FinPilot AI — Frontend-to-Backend API Integration Map

| UI Module | Backend Endpoint(s) |
|---|---|
| Auth & Org Context | `POST /api/v1/auth/login`, `POST /api/v1/auth/register`, `GET /api/v1/auth/me`, `GET /api/v1/organizations` |
| Executive Dashboard | `GET /api/v1/dashboard/overview`, `GET /api/v1/dashboard/financial-health`, `GET /api/v1/payables/aging`, `GET /api/v1/receivables/aging`, `GET /api/v1/analytics/forecast` |
| AI Finance Copilot | `POST /api/v1/ai/chat`, `POST /api/v1/ai/chat/stream`, `GET /api/v1/ai/conversations`, `POST /api/v1/ai/sql`, `POST /api/v1/ai/explain-metric` |
| AI Agents Workspace | `GET /api/v1/agents`, `POST /api/v1/agents/{agent_id}/execute`, `GET /api/v1/agents/executions` |
| Investigations | `GET /api/v1/investigations`, `POST /api/v1/ai/investigate`, `PATCH /api/v1/investigations/{case_id}` |
| Documents | `POST /api/v1/documents/upload`, `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `POST /api/v1/documents/{id}/verify` |
| Transactions & Reconciliation | `GET /api/v1/transactions`, `POST /api/v1/transactions/{ref}/investigate`, `GET /api/v1/reconciliation`, `POST /api/v1/reconciliation/run`, `GET /api/v1/reconciliation/exceptions` |
| AP / AR / Expenses / Vendors / Customers | `GET /api/v1/payables`, `GET /api/v1/payables/aging`, `GET /api/v1/receivables`, `GET /api/v1/receivables/aging`, `GET /api/v1/receivables/collections`, `GET /api/v1/expenses`, `GET /api/v1/vendors`, `GET /api/v1/customers` |
| Cash Flow, Forecast, Budget, Simulator | `GET /api/v1/analytics/cash-flow`, `GET /api/v1/analytics/forecast`, `GET /api/v1/analytics/profitability`, `GET /api/v1/budgets`, `POST /api/v1/budgets`, `POST /api/v1/analytics/simulate` |
| Risk, Alerts, Tax, Audit | `GET /api/v1/alerts`, `PATCH /api/v1/alerts/{id}`, `GET /api/v1/dashboard/financial-health`, `GET /api/v1/audit-logs` |
| Workflows & Approvals | `GET /api/v1/workflows`, `POST /api/v1/workflows`, `POST /api/v1/workflows/{id}/execute`, `GET /api/v1/workflows/executions`, `GET /api/v1/approvals`, `POST /api/v1/approvals/{id}/approve`, `POST /api/v1/approvals/{id}/reject` |
| Reports & Integrations & Settings | `GET /api/v1/reports`, `POST /api/v1/reports/generate`, `GET /api/v1/reports/export`, `GET /api/v1/integrations/status`, `GET /api/v1/ai/usage`, `GET /api/v1/users` |

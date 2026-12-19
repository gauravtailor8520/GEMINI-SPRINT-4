# FinPilot AI — Database Schema

All monetary columns use `Numeric(14, 2)` (`Decimal`). All tenant-scoped tables include `organization_id` (FK -> `organizations.id`), `is_deleted` / `deleted_at` soft-delete metadata where appropriate, and indexed timestamps.

## Core Entities (29 Tables)
1. **Identity & Multi-Tenancy:** `organizations`, `users`, `roles`, `permissions`, `role_permissions`
2. **Accounting & Ledger:** `financial_periods`, `accounts`, `vendors`, `customers`, `bank_accounts`, `transactions`, `journal_entries`, `payments`, `expenses`
3. **Commercial & Documents:** `documents`, `invoices`, `invoice_items`, `purchase_orders`, `financial_memory`
4. **Reconciliation & Controls:** `reconciliation_records`, `alerts`, `investigations`, `approvals`, `audit_logs`
5. **Planning & Reporting:** `budgets`, `forecasts`, `financial_statements`
6. **Automation & AI:** `workflows`, `workflow_executions`, `ai_conversations`, `agent_executions`

Migrations are managed via **Alembic** (`alembic.ini` and `alembic/`).

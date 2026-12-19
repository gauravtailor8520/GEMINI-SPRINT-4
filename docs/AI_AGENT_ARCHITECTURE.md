# FinPilot AI — AI Agent Architecture

## Central AI Brain (`FinPilotBrain`)
Routes authenticated user requests using intent classification (`TaskComplexity.FAST_CONVERSATIONAL`), injects organization-scoped Financial Memory, dispatches to one or more of the **30 Specialist Agents**, enforces per-agent `permitted_tools` + RBAC `UserContext`, logs every invocation to `agent_executions`, and returns validated structured outputs.

## 30 Specialist Agents by Domain
- **Executive (4):** `ai_cfo`, `ai_financial_analyst`, `ai_financial_controller`, `ai_business_strategy`
- **Accounting (3):** `ai_accountant`, `ai_journal_entry`, `month_end_closing`
- **Document & Transaction (5):** `document_intelligence`, `financial_sql`, `reconciliation`, `transaction_investigator`, `revenue_leakage`
- **Risk & Audit (4):** `fraud_investigation`, `continuous_audit`, `vendor_risk`, `customer_credit_risk`
- **Treasury (4):** `treasury`, `cash_shortage_prediction`, `working_capital`, `payment_planning`
- **Operational (5):** `accounts_payable`, `accounts_receivable`, `collections`, `expense_intelligence`, `procurement_intelligence`
- **Tax & Compliance (2):** `tax_intelligence`, `compliance`
- **Planning (3):** `budgeting`, `scenario_simulation`, `financial_forecasting`

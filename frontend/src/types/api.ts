/** Shared TypeScript interfaces matching FinPilot AI /api/v1 backend schemas. */

export interface AuthUser {
  user_id: number;
  email: string;
  full_name: string;
  organization_id: number;
  role: string;
  permissions: string[];
}

export interface Organization {
  id: number;
  org_code: string;
  name: string;
  default_currency: string;
  tax_id?: string | null;
}

export interface FinancialSummary {
  organization_id: number;
  currency: string;
  methodology: string;
  period: { start_date: string | null; end_date: string | null };
  transaction_count: number;
  revenue_usd: string;
  expenses_usd: string;
  net_profit_usd: string;
  net_margin_pct: string;
  cash_balance_usd: string;
  short_term_debt_usd: string;
  open_accounts_payable_usd: string;
  open_accounts_receivable_usd: string;
  tax_collected_usd: string;
  tax_paid_usd: string;
  net_tax_liability_usd: string;
  flagged_transactions: number;
  unreconciled_transactions: number;
  source_records: string[];
}

export interface ProfitabilityMetrics {
  organization_id: number;
  currency: string;
  methodology: string;
  revenue_usd: string;
  cogs_usd: string;
  gross_profit_usd: string;
  gross_margin_pct: string;
  operating_expenses_usd: string;
  operating_profit_usd: string;
  operating_margin_pct: string;
}

export interface CashFlowMetrics {
  organization_id: number;
  currency: string;
  total_inflows_usd: string;
  total_outflows_usd: string;
  net_cash_flow_usd: string;
  cash_reserve_usd: string;
  avg_monthly_outflow_usd: string;
  estimated_gross_runway_months: string;
  monthly_breakdown: Array<{
    month: string;
    inflow_usd: string;
    outflow_usd: string;
    net_usd: string;
  }>;
}

export interface WorkingCapitalMetrics {
  organization_id: number;
  currency: string;
  methodology: string;
  cash_usd: string;
  accounts_receivable_usd: string;
  current_assets_usd: string;
  accounts_payable_usd: string;
  short_term_debt_usd: string;
  current_liabilities_usd: string;
  working_capital_usd: string;
  current_ratio: string;
  quick_ratio: string;
  dso_days: string;
  dpo_days: string;
  cash_conversion_cycle_days: string;
}

export interface DashboardOverviewResponse {
  summary: FinancialSummary;
  profitability: ProfitabilityMetrics;
  cash_flow: CashFlowMetrics;
  duplicates: {
    duplicate_groups_found: number;
    duplicates: Array<{
      fingerprint: string;
      counterparty: string;
      total_amount_usd: string;
      count: number;
      invoice_numbers: string[];
      statuses: string[];
    }>;
  };
  expense_breakdown: Array<{ category: string; amount_usd: number }>;
  vendor_spending: Array<{ vendor: string; amount_usd: number }>;
  customer_revenue: Array<{ customer: string; amount_usd: number }>;
}

export interface BudgetVarianceResponse {
  organization_id: number;
  period_code: string;
  currency: string;
  categories: Array<{
    category: string;
    allocated_usd: string;
    actual_usd: string;
    variance_usd: string;
    utilization_pct: string;
    over_budget: boolean;
  }>;
}

export interface DashboardHealthResponse {
  working_capital: WorkingCapitalMetrics;
  budget_variance: BudgetVarianceResponse;
  gst: {
    output_gst_collected_usd: string;
    input_gst_credit_usd: string;
    net_gst_payable_usd: string;
    methodology: string;
    currency: string;
  };
  anomalies_and_leakage: {
    anomalies: Array<{
      tx_ref: string;
      counterparty: string;
      amount_usd: string;
      z_score: number;
      status: string;
      reason: string;
    }>;
    revenue_leakage_signals: Array<{
      tx_ref: string;
      bank_ref: string;
      counterparty: string;
      expected_usd: string;
      received_usd: string;
      leakage_usd: string;
    }>;
    high_risk_overdue_customers: Array<{
      invoice_number: string;
      customer: string;
      amount_usd: string;
      due_date: string;
    }>;
  };
}

export interface TransactionItem {
  tx_ref: string;
  tx_date: string;
  tx_type: string;
  category: string;
  counterparty: string;
  description: string;
  amount_usd: string;
  tax_amount_usd: string;
  currency: string;
  status: string;
  reconciled: boolean;
  bank_ref: string | null;
}

export interface AgentSummary {
  agent_id: string;
  display_name: string;
  domain: string;
  description: string;
  permitted_tools: string[];
}

export interface AgentExecutionLog {
  agent_id: string;
  model_name: string;
  request_type: string;
  total_tokens: number;
  duration_ms: string;
  status: string;
  created_at: string;
}

export interface AIResponseMetadata {
  provider: string;
  model: string;
  requested_model: string;
  fallback_used: boolean;
  fallback_reason?: string | null;
  agent_name: string;
  interaction_id?: string | null;
  latency_ms: number;
  cached: boolean;
  usage: {
    input_tokens: number;
    output_tokens: number;
    thought_tokens: number;
    total_tokens: number;
  };
  estimated_cost_usd: number;
  tool_calls: Array<{
    tool_name: string;
    call_id: string;
    authorized: boolean;
    succeeded: boolean;
  }>;
}

export interface CopilotStructuredOutput {
  headline?: string;
  summary?: string;
  key_metrics?: Record<string, string>;
  findings?: string[];
  recommendations?: string[];
  confidence?: string;
  severity?: string;
  discrepancies_or_anomalies?: string[];
  affected_references?: string[];
  recommended_actions?: string[];
  suggested_category?: string;
  account_code?: string;
  tax_treatment?: string;
  rationale?: string;
  workflow_name?: string;
  status?: string;
  steps?: string[];
  blockers?: string[];
}

export interface AlertItem {
  id: string;
  alert_type: string;
  severity: "low" | "medium" | "high" | "critical" | string;
  title: string;
  description: string;
  status: string;
  link?: string;
}

export interface InvestigationCase {
  case_id: string;
  transaction_ref: string | null;
  severity: string;
  summary: string;
  status: string;
  evidence: Record<string, unknown>;
  findings: {
    investigation_summary?: string;
    identified_discrepancies?: string[];
    potential_risk?: string;
    supporting_records?: string[];
    recommended_next_steps?: string[];
    confidence?: string;
    limitations?: string;
    notes?: string[];
  };
  created_at: string;
}

export interface DocumentItem {
  document_id: string;
  filename: string;
  document_type: string;
  confidence_score: string;
  verification_status: string;
  linked_transaction_id?: number | null;
}

export interface AgingResponse {
  direction: "payable" | "receivable";
  as_of_date: string;
  total_outstanding_usd: string;
  buckets_usd: {
    current: string;
    "1_30_days": string;
    "31_60_days": string;
    "61_90_days": string;
    "90_plus_days": string;
  };
  items: Array<{
    invoice_number: string;
    counterparty: string;
    due_date: string;
    days_past_due: number;
    bucket: string;
    outstanding_usd: string;
    status: string;
  }>;
}

export interface ForecastResponse {
  metric_name: string;
  sufficient_data: boolean;
  reason?: string;
  model_version?: string;
  historical_series?: Array<{ month: string; value_usd: string }>;
  evaluation_mae_usd?: string;
  predictions?: Array<{
    horizon_month: number;
    predicted_value_usd: string;
    confidence_low_usd: string;
    confidence_high_usd: string;
  }>;
}

export interface IntegrationItem {
  id: string;
  name: string;
  category: string;
  status: "connected" | "disconnected" | "configuration_required" | "connection_failed" | "not_yet_supported";
  details: string;
}

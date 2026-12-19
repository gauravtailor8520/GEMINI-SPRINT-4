import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";
import { AppRoutes } from "../App";
import { setStoredToken } from "../lib/apiClient";

function renderWithProviders(initialRoute = "/") {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={[initialRoute]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

const mockOverview = {
  summary: {
    organization_id: 1,
    currency: "USD",
    methodology: "Deterministic",
    period: { start_date: null, end_date: null },
    transaction_count: 8,
    revenue_usd: "105000.00",
    expenses_usd: "40500.00",
    net_profit_usd: "64500.00",
    net_margin_pct: "61.43",
    cash_balance_usd: "185000.00",
    short_term_debt_usd: "35000.00",
    open_accounts_payable_usd: "19600.00",
    open_accounts_receivable_usd: "21800.00",
    tax_collected_usd: "9450.00",
    tax_paid_usd: "4557.00",
    net_tax_liability_usd: "4893.00",
    flagged_transactions: 1,
    unreconciled_transactions: 2,
    source_records: ["TX-1001"],
  },
  profitability: {
    organization_id: 1,
    currency: "USD",
    methodology: "Deterministic",
    revenue_usd: "105000.00",
    cogs_usd: "6200.00",
    gross_profit_usd: "98800.00",
    gross_margin_pct: "94.10",
    operating_expenses_usd: "34300.00",
    operating_profit_usd: "64500.00",
    operating_margin_pct: "61.43",
  },
  cash_flow: {
    organization_id: 1,
    currency: "USD",
    total_inflows_usd: "105000.00",
    total_outflows_usd: "40500.00",
    net_cash_flow_usd: "64500.00",
    cash_reserve_usd: "185000.00",
    avg_monthly_outflow_usd: "20250.00",
    estimated_gross_runway_months: "9.1",
    monthly_breakdown: [
      { month: "2026-10", inflow_usd: "73000.00", outflow_usd: "6200.00", net_usd: "66800.00" },
      { month: "2026-11", inflow_usd: "32000.00", outflow_usd: "34300.00", net_usd: "-2300.00" },
    ],
  },
  duplicates: { duplicate_groups_found: 1, duplicates: [] },
  expense_breakdown: [{ category: "payroll", amount_usd: 24500 }],
  vendor_spending: [{ vendor: "Gusto Payroll", amount_usd: 24500 }],
  customer_revenue: [{ customer: "Acme Corp", amount_usd: 45000 }],
};

const mockHealth = {
  working_capital: {
    organization_id: 1,
    currency: "USD",
    methodology: "Deterministic",
    cash_usd: "185000.00",
    accounts_receivable_usd: "21800.00",
    current_assets_usd: "206800.00",
    accounts_payable_usd: "19600.00",
    short_term_debt_usd: "35000.00",
    current_liabilities_usd: "54600.00",
    working_capital_usd: "152200.00",
    current_ratio: "3.79",
    quick_ratio: "3.79",
    dso_days: "18.7",
    dpo_days: "43.6",
    cash_conversion_cycle_days: "-24.9",
  },
  budget_variance: { organization_id: 1, period_code: "2026-Q4", currency: "USD", categories: [] },
  gst: {
    output_gst_collected_usd: "9450.00",
    input_gst_credit_usd: "4557.00",
    net_gst_payable_usd: "4893.00",
    methodology: "Deterministic",
    currency: "USD",
  },
  anomalies_and_leakage: {
    anomalies: [],
    revenue_leakage_signals: [],
    high_risk_overdue_customers: [],
  },
};

function installMockFetch({
  role = "cfo",
  permissions = ["finance:read", "audit:read", "admin:users", "workflow:decide"],
}: { role?: string; permissions?: string[] } = {}) {
  const mockFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const jsonResp = (data: unknown, status = 200) =>
      new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
      });

    if (url.endsWith("/api/v1/auth/login")) {
      return jsonResp({ access_token: "mock-jwt-token" });
    }
    if (url.endsWith("/api/v1/auth/me")) {
      return jsonResp({
        user_id: 1,
        email: "cfo@finpilot.demo",
        full_name: "Aarav Mehta (CFO)",
        organization_id: 1,
        role,
        permissions,
      });
    }
    if (url.endsWith("/api/v1/organizations")) {
      return jsonResp({ id: 1, org_code: "finpilot-demo", name: "FinPilot Demo Corp", default_currency: "USD" });
    }
    if (url.includes("/api/v1/dashboard/overview")) {
      return jsonResp(mockOverview);
    }
    if (url.endsWith("/api/v1/dashboard/financial-health")) {
      return jsonResp(mockHealth);
    }
    if (url.includes("/aging")) {
      return jsonResp({
        direction: "receivable",
        as_of_date: "2026-12-18",
        total_outstanding_usd: "21800.00",
        buckets_usd: { current: "0", "1_30_days": "21800.00", "31_60_days": "0", "61_90_days": "0", "90_plus_days": "0" },
        items: [],
      });
    }
    if (url.includes("/api/v1/analytics/forecast")) {
      return jsonResp({
        metric_name: "net_cash_flow",
        sufficient_data: true,
        model_version: "ols_trend_v1",
        historical_series: [],
        predictions: [],
      });
    }
    if (url.endsWith("/api/v1/ai/conversations")) {
      return jsonResp({ conversations: [] });
    }
    if (url.endsWith("/api/v1/ai/chat")) {
      return jsonResp({
        conversation_id: "CONV-1001",
        routed_to: { agent_id: "ai_cfo", reasoning: "Executive overview" },
        agent_id: "ai_cfo",
        output: {
          headline: "Strong Q4 Financial Position",
          summary: "Revenue is $105,000.00 with 9.1 months of cash runway.",
          key_metrics: { net_profit: "$64,500.00" },
          findings: ["Marketing spend exceeded budget by $2,300.00."],
          recommendations: ["Resolve BlueWave $500 variance."],
          confidence: "high",
        },
        metadata: {
          provider: "gemini_api",
          model: "gemini-4-neon",
          requested_model: "gemini-4-neon",
          fallback_used: false,
          agent_name: "ai_cfo",
          latency_ms: 420,
          cached: false,
          usage: { input_tokens: 120, output_tokens: 60, thought_tokens: 10, total_tokens: 190 },
          estimated_cost_usd: 0.0005,
          tool_calls: [{ tool_name: "get_financial_summary", call_id: "c1", authorized: true, succeeded: true }],
        },
      });
    }
    if (url.endsWith("/api/v1/analytics/simulate")) {
      return jsonResp({
        currency: "USD",
        baseline: {
          revenue_usd: "105000.00",
          expenses_usd: "40500.00",
          net_profit_usd: "64500.00",
          runway_months: "9.1",
        },
        simulated: {
          revenue_usd: "115500.00",
          expenses_usd: "49500.00",
          net_profit_usd: "66000.00",
          projected_cash_usd: "247366.67",
          runway_months: "15.0",
        },
      });
    }
    if (url.endsWith("/api/v1/documents")) {
      return jsonResp({
        documents: [
          {
            document_id: "DOC-CSV-01",
            filename: "q4_expenses.xlsx",
            document_type: "invoice",
            confidence_score: "94.00",
            verification_status: "pending_verification",
          },
        ],
      });
    }
    if (url.endsWith("/api/v1/documents/DOC-CSV-01")) {
      return jsonResp({
        document_id: "DOC-CSV-01",
        filename: "q4_expenses.xlsx",
        mime_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        document_type: "invoice",
        verification_status: "pending_verification",
        confidence_score: "94.00",
        extracted: {
          vendor_or_issuer: "Stripe Inc",
          document_number: "INV-880",
          total_amount: "2500.00",
          currency: "USD",
          line_items: [{ description: "Processing fees", amount: "2500.00" }],
          summary: "Q4 processing statement",
        },
      });
    }
    if (url.endsWith("/api/v1/documents/DOC-CSV-01/preview")) {
      return jsonResp({
        document_id: "DOC-CSV-01",
        filename: "q4_expenses.xlsx",
        mime_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        document_type: "invoice",
        file_size_bytes: 2048,
        file_url: "/api/v1/documents/DOC-CSV-01/file",
        preview_kind: "spreadsheet",
        sheets: [
          {
            name: "Summary",
            headers: ["Vendor", "Amount"],
            rows: [["Stripe Inc", "2500.00"]],
            total_rows: 1,
            truncated: false,
          },
          {
            name: "Details",
            headers: ["Item", "Fee"],
            rows: [["Card Processing", "2500.00"]],
            total_rows: 1,
            truncated: false,
          },
        ],
      });
    }
    return jsonResp({});
  });
  vi.stubGlobal("fetch", mockFetch);
  return mockFetch;
}

describe("FinPilot AI Frontend", () => {
  beforeEach(() => {
    setStoredToken(null);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders login validation errors and signs into Executive Dashboard", async () => {
    installMockFetch();
    const user = userEvent.setup();
    renderWithProviders("/login");

    const submitButtons = screen.getAllByRole("button", { name: /^sign in$/i });
    await user.click(submitButtons[submitButtons.length - 1]);
    expect(await screen.findByText(/enter a valid email/i)).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText("cfo@finpilot.demo"), "cfo@finpilot.demo");
    await user.type(screen.getByPlaceholderText("••••••••••••"), "FinPilotDemo!2026");
    await user.click(submitButtons[submitButtons.length - 1]);

    expect(await screen.findByText("Executive Financial Dashboard")).toBeInTheDocument();
    expect(await screen.findByText("$105,000.00")).toBeInTheDocument();
    expect(screen.getByText("$152,200.00")).toBeInTheDocument();
  });

  it("enforces permission-based sidebar navigation for Viewer vs CFO", async () => {
    setStoredToken("mock-jwt");
    installMockFetch({ role: "viewer", permissions: ["finance:read"] });
    renderWithProviders("/");

    expect(await screen.findByText("Executive Financial Dashboard")).toBeInTheDocument();
    expect(screen.queryByText("Team & Permissions")).not.toBeInTheDocument();
    expect(screen.queryByText("Audit Logs")).not.toBeInTheDocument();
  });

  it("supports AI Finance Copilot suggested query and renders structured response", async () => {
    setStoredToken("mock-jwt");
    installMockFetch();
    const user = userEvent.setup();
    renderWithProviders("/copilot");

    const suggestion = await screen.findByText("What is our current financial position?");
    await user.click(suggestion);

    expect(await screen.findByText("Strong Q4 Financial Position")).toBeInTheDocument();
    expect(screen.getByText(/Marketing spend exceeded budget/)).toBeInTheDocument();
    expect(screen.getByText(/get_financial_summary/)).toBeInTheDocument();
  });

  it("runs backend Scenario Simulator calculation without frontend formulas", async () => {
    setStoredToken("mock-jwt");
    const fetchMock = installMockFetch();
    const user = userEvent.setup();
    renderWithProviders("/simulator");

    const runBtn = await screen.findByRole("button", { name: /run backend simulation/i });
    await user.click(runBtn);

    expect(await screen.findByText("$115,500.00")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/analytics/simulate",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("renders dynamic multi-sheet spreadsheet preview when clicking Preview on DocumentsPage", async () => {
    setStoredToken("mock-jwt");
    installMockFetch();
    const user = userEvent.setup();
    renderWithProviders("/documents");

    const previewBtn = await screen.findByRole("button", { name: /preview/i });
    await user.click(previewBtn);

    expect(await screen.findByText("Summary (1)")).toBeInTheDocument();
    expect(screen.getByText("Stripe Inc")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Details (1)" }));
    expect(await screen.findByText("Card Processing")).toBeInTheDocument();
  });

  it("collapses desktop sidebar to icon rail keeping logo visible and expands back", async () => {
    setStoredToken("mock-jwt");
    installMockFetch();
    const user = userEvent.setup();
    renderWithProviders("/");

    const sidebar = await screen.findByLabelText("Desktop sidebar");
    expect(sidebar).toHaveClass("w-64");
    expect(screen.getByTestId("sidebar-logo")).toBeInTheDocument();

    const hideBtn = screen.getByRole("button", { name: "Hide sidebar" });
    await user.click(hideBtn);

    expect(screen.getByLabelText("Desktop sidebar")).toHaveClass("w-16");
    expect(screen.getByTestId("sidebar-logo")).toBeInTheDocument();

    const showBtn = screen.getByRole("button", { name: "Show sidebar" });
    await user.click(showBtn);

    expect(screen.getByLabelText("Desktop sidebar")).toHaveClass("w-64");
  });
});

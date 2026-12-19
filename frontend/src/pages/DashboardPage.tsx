import React, { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, ArrowRight, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { apiFetch } from "../lib/apiClient";
import { formatMoney } from "../lib/format";
import type {
  AgingResponse,
  DashboardHealthResponse,
  DashboardOverviewResponse,
  ForecastResponse,
} from "../types/api";
import {
  Badge,
  Card,
  ErrorState,
  LoadingState,
  PageHeader,
  StatCard,
} from "../components/ui/Primitives";

type DatePreset =
  | "all"
  | "today"
  | "last_7"
  | "last_30"
  | "current_month"
  | "previous_month"
  | "current_quarter"
  | "previous_quarter"
  | "current_fy"
  | "custom";

function computeDateRange(preset: DatePreset, customStart: string, customEnd: string) {
  const ref = new Date("2026-12-18T00:00:00Z");
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  if (preset === "all") return { start: "", end: "" };
  if (preset === "today") return { start: iso(ref), end: iso(ref) };
  if (preset === "last_7") {
    const s = new Date(ref);
    s.setUTCDate(s.getUTCDate() - 7);
    return { start: iso(s), end: iso(ref) };
  }
  if (preset === "last_30") {
    const s = new Date(ref);
    s.setUTCDate(s.getUTCDate() - 30);
    return { start: iso(s), end: iso(ref) };
  }
  if (preset === "current_month") return { start: "2026-12-01", end: "2026-12-31" };
  if (preset === "previous_month") return { start: "2026-11-01", end: "2026-11-30" };
  if (preset === "current_quarter") return { start: "2026-10-01", end: "2026-12-31" };
  if (preset === "previous_quarter") return { start: "2026-07-01", end: "2026-09-30" };
  if (preset === "current_fy") return { start: "2026-04-01", end: "2027-03-31" };
  return { start: customStart, end: customEnd };
}

const PIE_COLORS = ["#133f4b", "#534444", "#756b70", "#b4a6a8", "#ced1dc"];

export function DashboardPage() {
  const [preset, setPreset] = useState<DatePreset>("all");
  const [customStart, setCustomStart] = useState("2026-10-01");
  const [customEnd, setCustomEnd] = useState("2026-12-31");

  const range = useMemo(
    () => computeDateRange(preset, customStart, customEnd),
    [preset, customStart, customEnd],
  );

  const overviewQuery = useQuery({
    queryKey: ["dashboard-overview", range.start, range.end],
    queryFn: () => {
      const params = new URLSearchParams();
      if (range.start) params.set("start_date", range.start);
      if (range.end) params.set("end_date", range.end);
      const qs = params.toString();
      return apiFetch<DashboardOverviewResponse>(
        `/api/v1/dashboard/overview${qs ? `?${qs}` : ""}`,
      );
    },
  });

  const healthQuery = useQuery({
    queryKey: ["dashboard-health"],
    queryFn: () => apiFetch<DashboardHealthResponse>("/api/v1/dashboard/financial-health"),
  });

  const arAgingQuery = useQuery({
    queryKey: ["ar-aging"],
    queryFn: () => apiFetch<AgingResponse>("/api/v1/receivables/aging"),
  });

  const apAgingQuery = useQuery({
    queryKey: ["ap-aging"],
    queryFn: () => apiFetch<AgingResponse>("/api/v1/payables/aging"),
  });

  const forecastQuery = useQuery({
    queryKey: ["forecast-cash-flow"],
    queryFn: () =>
      apiFetch<ForecastResponse>("/api/v1/analytics/forecast?metric=net_cash_flow&horizon_months=3"),
  });

  const aiSummaryMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ explanation: string }>("/api/v1/ai/explain-metric", {
        method: "POST",
        body: JSON.stringify({ metric_name: "net_profit" }),
      }),
  });

  if (overviewQuery.isLoading || healthQuery.isLoading) {
    return <LoadingState message="Loading executive financial dashboard..." />;
  }
  if (overviewQuery.isError) {
    return <ErrorState error={overviewQuery.error} onRetry={() => overviewQuery.refetch()} />;
  }

  const overview = overviewQuery.data!;
  const health = healthQuery.data;
  const { summary, profitability, cash_flow, duplicates } = overview;
  const currency = summary.currency || "USD";
  const periodLabel = range.start ? `${range.start} → ${range.end}` : "All Posted Periods";

  const monthlyChartData = cash_flow.monthly_breakdown.map((m) => ({
    month: m.month,
    revenue: Number(m.inflow_usd),
    expenses: Number(m.outflow_usd),
    net: Number(m.net_usd),
  }));

  const arAgingData = arAgingQuery.data
    ? Object.entries(arAgingQuery.data.buckets_usd).map(([bucket, val]) => ({
        bucket,
        amount: Number(val),
      }))
    : [];

  const apAgingData = apAgingQuery.data
    ? Object.entries(apAgingQuery.data.buckets_usd).map(([bucket, val]) => ({
        bucket,
        amount: Number(val),
      }))
    : [];

  const budgetChartData = (health?.budget_variance.categories ?? []).map((b) => ({
    category: b.category,
    allocated: Number(b.allocated_usd),
    actual: Number(b.actual_usd),
  }));

  const forecastChartData = [
    ...(forecastQuery.data?.historical_series ?? []).map((h) => ({
      label: h.month,
      actual: Number(h.value_usd),
      forecast: null as number | null,
    })),
    ...(forecastQuery.data?.predictions ?? []).map((p) => ({
      label: `+${p.horizon_month}M`,
      actual: null as number | null,
      forecast: Number(p.predicted_value_usd),
    })),
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Executive Financial Dashboard"
        subtitle={`Real-time deterministic ledger metrics & Gemini intelligence (${periodLabel})`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Date range preset"
              value={preset}
              onChange={(e) => setPreset(e.target.value as DatePreset)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="all">All Time</option>
              <option value="today">Today</option>
              <option value="last_7">Last 7 days</option>
              <option value="last_30">Last 30 days</option>
              <option value="current_month">Current month</option>
              <option value="previous_month">Previous month</option>
              <option value="current_quarter">Current quarter</option>
              <option value="previous_quarter">Previous quarter</option>
              <option value="current_fy">Current financial year</option>
              <option value="custom">Custom range</option>
            </select>
            {preset === "custom" && (
              <>
                <input
                  type="date"
                  value={customStart}
                  onChange={(e) => setCustomStart(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                />
                <input
                  type="date"
                  value={customEnd}
                  onChange={(e) => setCustomEnd(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                />
              </>
            )}
            <button
              type="button"
              onClick={() => aiSummaryMutation.mutate()}
              disabled={aiSummaryMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-hover disabled:opacity-60"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {aiSummaryMutation.isPending ? "Generating..." : "AI Executive Brief"}
            </button>
          </div>
        }
      />

      {/* 8 Executive KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Revenue"
          value={formatMoney(summary.revenue_usd, currency)}
          currency={currency}
          period={periodLabel}
          tone="positive"
          to="/transactions"
        />
        <StatCard
          label="Total Expenses"
          value={formatMoney(summary.expenses_usd, currency)}
          currency={currency}
          period={periodLabel}
          tone="negative"
          to="/expenses"
        />
        <StatCard
          label="Gross Profit"
          value={formatMoney(profitability.gross_profit_usd, currency)}
          currency={currency}
          helper={`Gross margin ${profitability.gross_margin_pct}%`}
          tone="positive"
          to="/profitability"
        />
        <StatCard
          label="Net Profit"
          value={formatMoney(summary.net_profit_usd, currency)}
          currency={currency}
          helper={`Net margin ${summary.net_margin_pct}%`}
          tone={Number(summary.net_profit_usd) >= 0 ? "positive" : "negative"}
          to="/profitability"
        />
        <StatCard
          label="Available Cash"
          value={formatMoney(summary.cash_balance_usd, currency)}
          currency={currency}
          helper={`Runway ${cash_flow.estimated_gross_runway_months} mos`}
          to="/cash-flow"
        />
        <StatCard
          label="Accounts Receivable"
          value={formatMoney(summary.open_accounts_receivable_usd, currency)}
          currency={currency}
          helper={`DSO ${health?.working_capital.dso_days ?? "0"} days`}
          to="/receivables"
        />
        <StatCard
          label="Accounts Payable"
          value={formatMoney(summary.open_accounts_payable_usd, currency)}
          currency={currency}
          helper={`DPO ${health?.working_capital.dpo_days ?? "0"} days`}
          tone={duplicates.duplicate_groups_found > 0 ? "warning" : "neutral"}
          to="/payables"
        />
        <StatCard
          label="Working Capital"
          value={formatMoney(health?.working_capital.working_capital_usd ?? "0", currency)}
          currency={currency}
          helper={`Current ratio ${health?.working_capital.current_ratio ?? "0"}x`}
          to="/health"
        />
      </div>

      {/* Dashboard Intelligence Panel */}
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-brand dark:text-indigo-400" />
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              Dashboard Intelligence Panel
            </h2>
          </div>
          <Badge variant="info">Grounded in Verified Records</Badge>
        </div>

        {aiSummaryMutation.data && (
          <div className="mt-3 rounded-lg border border-periwinkle bg-periwinkle/25 p-3 text-sm text-slate-800 dark:border-indigo-900 dark:bg-indigo-950/30 dark:text-slate-200">
            {aiSummaryMutation.data.explanation}
          </div>
        )}

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="rounded-lg border border-divider bg-mist/70 p-3 dark:border-slate-800 dark:bg-slate-950/40">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-amber-700 dark:text-amber-400">
                Duplicate & AP Alerts
              </span>
              <Badge variant={duplicates.duplicate_groups_found > 0 ? "warning" : "success"}>
                {duplicates.duplicate_groups_found} detected
              </Badge>
            </div>
            <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">
              {duplicates.duplicates[0]
                ? `${duplicates.duplicates[0].counterparty}: ${duplicates.duplicates[0].invoice_numbers.join(", ")} (${formatMoney(duplicates.duplicates[0].total_amount_usd, currency)})`
                : "No duplicate payable invoices detected."}
            </p>
            <Link
              to="/payables"
              className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand dark:text-indigo-400"
            >
              Review payables <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          <div className="rounded-lg border border-divider bg-mist/70 p-3 dark:border-slate-800 dark:bg-slate-950/40">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-rose-700 dark:text-rose-400">
                Revenue Leakage & Flagged Items
              </span>
              <Badge variant="danger">
                {(health?.anomalies_and_leakage.revenue_leakage_signals.length ?? 0) +
                  summary.flagged_transactions}{" "}
                items
              </Badge>
            </div>
            <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">
              {health?.anomalies_and_leakage.revenue_leakage_signals[0]
                ? `${health.anomalies_and_leakage.revenue_leakage_signals[0].tx_ref}: ${formatMoney(health.anomalies_and_leakage.revenue_leakage_signals[0].leakage_usd, currency)} short-pay variance.`
                : `${summary.unreconciled_transactions} unreconciled ledger items pending bank match.`}
            </p>
            <Link
              to="/reconciliation"
              className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand dark:text-indigo-400"
            >
              Open reconciliation <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          <div className="rounded-lg border border-divider bg-mist/70 p-3 dark:border-slate-800 dark:bg-slate-950/40">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-brand dark:text-indigo-400">
                Outstanding Collections
              </span>
              <Badge variant="info">
                {health?.anomalies_and_leakage.high_risk_overdue_customers.length ?? 0} overdue
              </Badge>
            </div>
            <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">
              {health?.anomalies_and_leakage.high_risk_overdue_customers[0]
                ? `${health.anomalies_and_leakage.high_risk_overdue_customers[0].customer}: ${formatMoney(health.anomalies_and_leakage.high_risk_overdue_customers[0].amount_usd, currency)} overdue.`
                : "All receivable invoices are current."}
            </p>
            <Link
              to="/receivables"
              className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand dark:text-indigo-400"
            >
              Manage collections <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
        </div>
      </Card>

      {/* 10 Real Financial Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* 1. Revenue vs Expenses */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            1. Revenue vs Expenses
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthlyChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis dataKey="month" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Legend />
                <Bar dataKey="revenue" name="Revenue" fill="#133f4b" radius={[4, 4, 0, 0]} />
                <Bar dataKey="expenses" name="Expenses" fill="#534444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 2. Profitability Trend */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-cold-dark dark:text-white">
            2. Profitability Trend (Net Monthly)
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={monthlyChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis dataKey="month" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Line type="monotone" dataKey="net" name="Net Profit" stroke="#133f4b" strokeWidth={2.5} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 3. Cash-Flow Trend */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-cold-dark dark:text-white">
            3. Cash-Flow Trend (Inflows vs Outflows)
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={monthlyChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis dataKey="month" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="revenue" name="Cash In" stroke="#133f4b" strokeWidth={2.5} />
                <Line type="monotone" dataKey="expenses" name="Cash Out" stroke="#534444" strokeWidth={2.5} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 4. Expense Category Breakdown */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            4. Expense Category Breakdown
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={overview.expense_breakdown}
                  dataKey="amount_usd"
                  nameKey="category"
                  outerRadius={85}
                  label
                >
                  {overview.expense_breakdown.map((_, idx) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 5. Accounts Receivable Aging */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            5. Accounts Receivable Aging
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={arAgingData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis dataKey="bucket" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Bar dataKey="amount" name="AR Outstanding" fill="#133f4b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 6. Accounts Payable Aging */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-cold-dark dark:text-white">
            6. Accounts Payable Aging
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={apAgingData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis dataKey="bucket" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Bar dataKey="amount" name="AP Outstanding" fill="#756b70" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 7. Budget vs Actual */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-cold-dark dark:text-white">
            7. Budget vs Actual
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={budgetChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis dataKey="category" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Legend />
                <Bar dataKey="allocated" name="Budget" fill="#b4a6a8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="actual" name="Actual" fill="#133f4b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 8. Vendor Spending Analysis */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-cold-dark dark:text-white">
            8. Vendor Spending Analysis
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview.vendor_spending} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis type="number" fontSize={12} />
                <YAxis dataKey="vendor" type="category" width={120} fontSize={11} />
                <Tooltip />
                <Bar dataKey="amount_usd" name="Spend" fill="#534444" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 9. Customer Revenue Analysis */}
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-cold-dark dark:text-white">
            9. Customer Revenue Analysis
          </h3>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview.customer_revenue} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis type="number" fontSize={12} />
                <YAxis dataKey="customer" type="category" width={120} fontSize={11} />
                <Tooltip />
                <Bar dataKey="amount_usd" name="Revenue" fill="#133f4b" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 10. Cash-Flow Forecast */}
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-cold-dark dark:text-white">
              10. Cash-Flow Forecast (OLS Statistical Model)
            </h3>
            {forecastQuery.data?.sufficient_data === false && (
              <span className="inline-flex items-center gap-1 text-xs text-wood">
                <AlertTriangle className="h-3.5 w-3.5" /> Insufficient history
              </span>
            )}
          </div>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecastChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ced1dc" />
                <XAxis dataKey="label" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="actual" name="Actual Net Cash" stroke="#133f4b" strokeWidth={2.5} />
                <Line type="monotone" dataKey="forecast" name="Predicted Net Cash" stroke="#534444" strokeDasharray="5 5" strokeWidth={2.5} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </div>
  );
}

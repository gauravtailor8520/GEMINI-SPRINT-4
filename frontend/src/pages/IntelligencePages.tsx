import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Plus, Sliders } from "lucide-react";
import { apiFetch } from "../lib/apiClient";
import { formatMoney } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import type {
  BudgetVarianceResponse,
  CashFlowMetrics,
  DashboardHealthResponse,
  ForecastResponse,
  ProfitabilityMetrics,
} from "../types/api";
import {
  Badge,
  Card,
  ErrorState,
  LoadingState,
  PageHeader,
  StatCard,
} from "../components/ui/Primitives";

export function CashFlowPage() {
  const query = useQuery({
    queryKey: ["analytics-cash-flow"],
    queryFn: () => apiFetch<CashFlowMetrics>("/api/v1/analytics/cash-flow"),
  });

  if (query.isLoading) return <LoadingState message="Loading cash flow analytics..." />;
  if (query.isError) return <ErrorState error={query.error} />;
  const cf = query.data!;

  return (
    <div className="space-y-6">
      <PageHeader title="Cash Flow Intelligence" subtitle="Operating inflows, outflows, burn, and runway" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Cash Reserve" value={formatMoney(cf.cash_reserve_usd, cf.currency)} currency={cf.currency} />
        <StatCard label="Total Inflows" value={formatMoney(cf.total_inflows_usd, cf.currency)} tone="positive" />
        <StatCard label="Total Outflows" value={formatMoney(cf.total_outflows_usd, cf.currency)} tone="negative" />
        <StatCard label="Gross Runway" value={`${cf.estimated_gross_runway_months} mos`} helper={`Avg burn ${formatMoney(cf.avg_monthly_outflow_usd, cf.currency)}/mo`} />
      </div>
      <Card className="p-4">
        <h3 className="text-sm font-semibold">Monthly Cash Inflow vs Outflow</h3>
        <div className="mt-3 h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={cf.monthly_breakdown.map((m) => ({
                month: m.month,
                inflow: Number(m.inflow_usd),
                outflow: Number(m.outflow_usd),
              }))}
            >
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="month" />
              <YAxis />
              <Tooltip />
              <Legend />
              <Bar dataKey="inflow" name="Inflow" fill="#133f4b" />
              <Bar dataKey="outflow" name="Outflow" fill="#534444" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
    </div>
  );
}

export function ForecastingPage() {
  const [metric, setMetric] = useState<"revenue" | "expense" | "net_cash_flow">("revenue");
  const [horizon, setHorizon] = useState(3);

  const query = useQuery({
    queryKey: ["forecast-page", metric, horizon],
    queryFn: () =>
      apiFetch<ForecastResponse>(
        `/api/v1/analytics/forecast?metric=${metric}&horizon_months=${horizon}`,
      ),
  });

  if (query.isLoading) return <LoadingState message="Computing statistical forecast..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  const data = query.data!;
  const chartData = [
    ...(data.historical_series ?? []).map((h) => ({
      period: h.month,
      actual: Number(h.value_usd),
      predicted: null as number | null,
      low: null as number | null,
      high: null as number | null,
    })),
    ...(data.predictions ?? []).map((p) => ({
      period: `+${p.horizon_month}M`,
      actual: null as number | null,
      predicted: Number(p.predicted_value_usd),
      low: Number(p.confidence_low_usd),
      high: Number(p.confidence_high_usd),
    })),
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Forecasting"
        subtitle={`Model: ${data.model_version ?? "ols_trend_v1"} · Historical MAE: ${formatMoney(data.evaluation_mae_usd)}`}
        actions={
          <div className="flex items-center gap-2">
            <select
              value={metric}
              onChange={(e) => setMetric(e.target.value as "revenue" | "expense" | "net_cash_flow")}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="revenue">Revenue</option>
              <option value="expense">Expenses</option>
              <option value="net_cash_flow">Net Cash Flow</option>
            </select>
            <select
              value={horizon}
              onChange={(e) => setHorizon(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            >
              <option value={3}>3 Months</option>
              <option value={6}>6 Months</option>
              <option value={12}>12 Months</option>
            </select>
          </div>
        }
      />

      <Card className="p-4">
        {!data.sufficient_data ? (
          <div className="py-10 text-center text-sm text-amber-600">{data.reason}</div>
        ) : (
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="period" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="actual" name="Historical" stroke="#133f4b" strokeWidth={2.5} />
                <Line type="monotone" dataKey="predicted" name="Predicted" stroke="#534444" strokeDasharray="4 4" strokeWidth={2.5} />
                <Line type="monotone" dataKey="low" name="Lower 90% CI" stroke="#756b70" strokeDasharray="2 2" />
                <Line type="monotone" dataKey="high" name="Upper 90% CI" stroke="#b4a6a8" strokeDasharray="2 2" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>
    </div>
  );
}

export function BudgetingPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [category, setCategory] = useState("software_tools");
  const [amount, setAmount] = useState("5000");

  const query = useQuery({
    queryKey: ["budgets"],
    queryFn: () => apiFetch<BudgetVarianceResponse>("/api/v1/budgets?period_code=2026-Q4"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/budgets", {
        method: "POST",
        body: JSON.stringify({
          period_code: "2026-Q4",
          category,
          allocated_amount: Number(amount),
        }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["budgets"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-health"] });
      void queryClient.invalidateQueries({ queryKey: ["expenses"] });
    },
  });

  if (query.isLoading) return <LoadingState message="Loading budgets..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Budgeting & Variance Analysis" subtitle={`Period ${query.data?.period_code}`} />

      {hasPermission("finance:write") && (
        <Card className="p-4">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="block text-xs font-medium">Category</label>
              <input
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="block text-xs font-medium">Allocated Amount</label>
              <input
                type="number"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <button
              type="button"
              onClick={() => createMutation.mutate()}
              disabled={createMutation.isPending}
              className="inline-flex items-center gap-1 rounded-lg bg-brand px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-hover"
            >
              <Plus className="h-3.5 w-3.5" /> Save Budget
            </button>
          </div>
        </Card>
      )}

      <Card className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-divider bg-mist text-ink/75 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3 text-right">Allocated</th>
              <th className="px-4 py-3 text-right">Actual</th>
              <th className="px-4 py-3 text-right">Variance</th>
              <th className="px-4 py-3 text-right">Utilization</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(query.data?.categories ?? []).map((b) => (
              <tr key={b.category}>
                <td className="px-4 py-3 font-semibold">{b.category}</td>
                <td className="px-4 py-3 text-right tabular-nums">{formatMoney(b.allocated_usd)}</td>
                <td className="px-4 py-3 text-right tabular-nums">{formatMoney(b.actual_usd)}</td>
                <td className="px-4 py-3 text-right tabular-nums">{formatMoney(b.variance_usd)}</td>
                <td className="px-4 py-3 text-right tabular-nums">{b.utilization_pct}%</td>
                <td className="px-4 py-3">
                  <Badge variant={b.over_budget ? "danger" : "success"}>
                    {b.over_budget ? "Overspent" : "Within Budget"}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export function ProfitabilityPage() {
  const query = useQuery({
    queryKey: ["profitability"],
    queryFn: () => apiFetch<ProfitabilityMetrics>("/api/v1/analytics/profitability"),
  });

  if (query.isLoading) return <LoadingState message="Loading profitability analysis..." />;
  if (query.isError) return <ErrorState error={query.error} />;
  const p = query.data!;

  return (
    <div className="space-y-6">
      <PageHeader title="Profitability Analysis" subtitle={p.methodology} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Revenue" value={formatMoney(p.revenue_usd, p.currency)} currency={p.currency} />
        <StatCard label="COGS" value={formatMoney(p.cogs_usd, p.currency)} currency={p.currency} />
        <StatCard
          label="Gross Profit"
          value={formatMoney(p.gross_profit_usd, p.currency)}
          helper={`Margin ${p.gross_margin_pct}%`}
          tone="positive"
        />
        <StatCard
          label="Operating Profit"
          value={formatMoney(p.operating_profit_usd, p.currency)}
          helper={`Margin ${p.operating_margin_pct}%`}
          tone="positive"
        />
      </div>
    </div>
  );
}

export function SimulatorPage() {
  const [revPct, setRevPct] = useState(10);
  const [expPct, setExpPct] = useState(0);
  const [hiringCost, setHiringCost] = useState(3000);
  const [delayDays, setDelayDays] = useState(15);

  const simMutation = useMutation({
    mutationFn: () =>
      apiFetch<{
        currency: string;
        baseline: Record<string, string>;
        simulated: Record<string, string>;
      }>("/api/v1/analytics/simulate", {
        method: "POST",
        body: JSON.stringify({
          revenue_change_pct: revPct,
          expense_change_pct: expPct,
          hiring_cost_monthly_usd: hiringCost,
          payment_delay_days: delayDays,
          horizon_months: 3,
        }),
      }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Scenario Simulator"
        subtitle="Deterministic what-if calculations executed exclusively on the backend"
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="space-y-4 p-5 lg:col-span-1">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Sliders className="h-4 w-4 text-brand" /> Scenario Assumptions
          </div>
          <div>
            <label className="flex justify-between text-xs font-medium">
              <span>Revenue Change</span>
              <span>{revPct}%</span>
            </label>
            <input
              type="range"
              min={-50}
              max={100}
              value={revPct}
              onChange={(e) => setRevPct(Number(e.target.value))}
              className="mt-1 w-full"
            />
          </div>
          <div>
            <label className="flex justify-between text-xs font-medium">
              <span>Expense Change</span>
              <span>{expPct}%</span>
            </label>
            <input
              type="range"
              min={-50}
              max={100}
              value={expPct}
              onChange={(e) => setExpPct(Number(e.target.value))}
              className="mt-1 w-full"
            />
          </div>
          <div>
            <label className="block text-xs font-medium">Additional Monthly Hiring Cost</label>
            <input
              type="number"
              value={hiringCost}
              onChange={(e) => setHiringCost(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="block text-xs font-medium">Customer Payment Delay (Days)</label>
            <input
              type="number"
              value={delayDays}
              onChange={(e) => setDelayDays(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <button
            type="button"
            onClick={() => simMutation.mutate()}
            disabled={simMutation.isPending}
            className="w-full rounded-lg bg-brand px-4 py-2 text-xs font-semibold text-white hover:bg-brand-hover"
          >
            {simMutation.isPending ? "Calculating..." : "Run Backend Simulation"}
          </button>
        </Card>

        <Card className="p-5 lg:col-span-2">
          <h3 className="text-sm font-semibold">Baseline vs Simulated Outcomes</h3>
          {simMutation.data ? (
            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
                <Badge variant="neutral">Baseline</Badge>
                <div className="mt-3 space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span>Revenue:</span>
                    <strong>{formatMoney(simMutation.data.baseline.revenue_usd, simMutation.data.currency)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Expenses:</span>
                    <strong>{formatMoney(simMutation.data.baseline.expenses_usd, simMutation.data.currency)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Net Profit:</span>
                    <strong>{formatMoney(simMutation.data.baseline.net_profit_usd, simMutation.data.currency)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Cash Runway:</span>
                    <strong>{simMutation.data.baseline.runway_months} mos</strong>
                  </div>
                </div>
              </div>
              <div className="rounded-lg border border-periwinkle bg-periwinkle/15 p-4 dark:border-indigo-900 dark:bg-indigo-950/30">
                <Badge variant="info">Simulated Outcome</Badge>
                <div className="mt-3 space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span>Revenue:</span>
                    <strong>{formatMoney(simMutation.data.simulated.revenue_usd, simMutation.data.currency)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Expenses:</span>
                    <strong>{formatMoney(simMutation.data.simulated.expenses_usd, simMutation.data.currency)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Net Profit:</span>
                    <strong>{formatMoney(simMutation.data.simulated.net_profit_usd, simMutation.data.currency)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Projected Cash:</span>
                    <strong>{formatMoney(simMutation.data.simulated.projected_cash_usd, simMutation.data.currency)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Runway:</span>
                    <strong>{simMutation.data.simulated.runway_months} mos</strong>
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-slate-500">
              Adjust parameters and click Run Backend Simulation to compare scenarios.
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

export function FinancialHealthPage() {
  const query = useQuery({
    queryKey: ["dashboard-health"],
    queryFn: () => apiFetch<DashboardHealthResponse>("/api/v1/dashboard/financial-health"),
  });

  if (query.isLoading) return <LoadingState message="Loading financial health ratios..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  const wc = query.data!.working_capital;
  return (
    <div className="space-y-6">
      <PageHeader title="Financial Health & Liquidity" subtitle={wc.methodology} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Current Ratio" value={`${wc.current_ratio}x`} tone="positive" />
        <StatCard label="Quick Ratio" value={`${wc.quick_ratio}x`} tone="positive" />
        <StatCard label="DSO / DPO" value={`${wc.dso_days}d / ${wc.dpo_days}d`} />
        <StatCard label="Cash Conversion Cycle" value={`${wc.cash_conversion_cycle_days} days`} />
      </div>
    </div>
  );
}

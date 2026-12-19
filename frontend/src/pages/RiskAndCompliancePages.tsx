import React from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { apiFetch } from "../lib/apiClient";
import { formatMoney } from "../lib/format";
import type { AlertItem, DashboardHealthResponse } from "../types/api";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatCard,
} from "../components/ui/Primitives";

export function RiskAlertsPage({ title = "Risk & Anomaly Alerts" }: { title?: string }) {
  const alertsQuery = useQuery({
    queryKey: ["alerts"],
    queryFn: () => apiFetch<{ alerts: AlertItem[] }>("/api/v1/alerts"),
  });

  if (alertsQuery.isLoading) return <LoadingState message="Loading risk & anomaly alerts..." />;
  if (alertsQuery.isError) return <ErrorState error={alertsQuery.error} />;

  const alerts = alertsQuery.data?.alerts ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={title}
        subtitle="AI anomaly flags require human verification and are never treated as confirmed fraud"
      />
      {alerts.length === 0 ? (
        <EmptyState title="No Active Alerts" description="All ledger and invoice controls are clear." />
      ) : (
        <div className="space-y-3">
          {alerts.map((a) => (
            <Card key={a.id} className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 text-amber-600" />
                  <span className="text-sm font-semibold text-slate-900 dark:text-white">
                    {a.title}
                  </span>
                  <Badge variant={a.severity === "high" ? "danger" : "warning"}>
                    {a.severity} · Requires Review
                  </Badge>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400">{a.description}</p>
              </div>
              {a.link && (
                <Link
                  to={a.link}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline dark:text-indigo-400"
                >
                  Inspect Record <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function TaxCompliancePage() {
  const healthQuery = useQuery({
    queryKey: ["dashboard-health"],
    queryFn: () => apiFetch<DashboardHealthResponse>("/api/v1/dashboard/financial-health"),
  });

  if (healthQuery.isLoading) return <LoadingState message="Calculating GST & tax obligations..." />;
  if (healthQuery.isError) return <ErrorState error={healthQuery.error} />;

  const gst = healthQuery.data!.gst;
  return (
    <div className="space-y-6">
      <PageHeader title="Tax Intelligence & GST" subtitle={gst.methodology} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Output GST Collected" value={formatMoney(gst.output_gst_collected_usd, gst.currency)} currency={gst.currency} />
        <StatCard label="Input Tax Credit" value={formatMoney(gst.input_gst_credit_usd, gst.currency)} currency={gst.currency} tone="positive" />
        <StatCard label="Net GST Payable" value={formatMoney(gst.net_gst_payable_usd, gst.currency)} currency={gst.currency} tone="warning" />
      </div>
    </div>
  );
}

export function AuditLogsPage() {
  const query = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () =>
      apiFetch<{
        logs: Array<{
          id: number;
          user_id: number | null;
          action: string;
          resource_type: string;
          resource_id: string;
          details: Record<string, unknown>;
          created_at: string;
        }>;
      }>("/api/v1/audit-logs?limit=50"),
  });

  if (query.isLoading) return <LoadingState message="Loading immutable audit trail..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Audit Logs & Compliance" subtitle="Immutable security and financial control trail" />
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-divider bg-mist text-ink/75 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Resource</th>
              <th className="px-4 py-3">Resource ID</th>
              <th className="px-4 py-3">User ID</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(query.data?.logs ?? []).map((l) => (
              <tr key={l.id}>
                <td className="px-4 py-2.5 text-slate-500">{l.created_at}</td>
                <td className="px-4 py-2.5 font-semibold">{l.action}</td>
                <td className="px-4 py-2.5">{l.resource_type}</td>
                <td className="px-4 py-2.5">{l.resource_id}</td>
                <td className="px-4 py-2.5">{l.user_id ?? "system"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export function MonthEndClosingPage() {
  const recMutation = useMutation({
    mutationFn: () => apiFetch("/api/v1/reconciliation/run", { method: "POST" }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Month-End Closing Checklist"
        subtitle="Guided close controls backed by deterministic reconciliation and approval workflows"
        actions={
          <button
            type="button"
            onClick={() => recMutation.mutate()}
            className="rounded-lg bg-brand px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-hover"
          >
            Run Close Reconciliation
          </button>
        }
      />
      <Card className="divide-y divide-slate-100 p-4 dark:divide-slate-800">
        {[
          { label: "1. Verify all bank feed reconciliations", to: "/reconciliation" },
          { label: "2. Resolve flagged duplicate payable invoices", to: "/payables" },
          { label: "3. Review overdue AR collections", to: "/receivables" },
          { label: "4. Confirm GST output vs input tax credit", to: "/tax" },
          { label: "5. Generate and export Executive P&L & Balance Sheet", to: "/reports" },
        ].map((step) => (
          <div key={step.label} className="flex items-center justify-between py-3 text-sm">
            <span className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" /> {step.label}
            </span>
            <Link to={step.to} className="text-xs font-medium text-brand hover:underline">
              Open
            </Link>
          </div>
        ))}
      </Card>
    </div>
  );
}

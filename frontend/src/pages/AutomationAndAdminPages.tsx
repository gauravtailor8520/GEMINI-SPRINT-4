import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Cpu,
  Download,
  GitBranch,
  Play,
  Plug,
  Plus,
  XCircle,
} from "lucide-react";
import { apiFetch } from "../lib/apiClient";
import { formatMoney } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import type { AlertItem, IntegrationItem } from "../types/api";
import {
  Badge,
  Card,
  ErrorState,
  LoadingState,
  PageHeader,
  StatCard,
} from "../components/ui/Primitives";

export function WorkflowBuilderPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [name, setName] = useState("Weekly Duplicate & Reconciliation Check");
  const [trigger, setTrigger] = useState("schedule_weekly");
  const [agentId, setAgentId] = useState("month_end_closing");
  const [requiresApproval, setRequiresApproval] = useState(true);

  const wfQuery = useQuery({
    queryKey: ["workflows"],
    queryFn: () =>
      apiFetch<{
        workflows: Array<{
          id: number;
          workflow_key: string;
          name: string;
          agent_id: string;
          requires_approval: boolean;
        }>;
      }>("/api/v1/workflows"),
  });

  const execQuery = useQuery({
    queryKey: ["workflow-executions"],
    queryFn: () =>
      apiFetch<{
        executions: Array<{
          execution_id: string;
          workflow_id: number;
          status: string;
          approval_id: string | null;
          created_at: string;
        }>;
      }>("/api/v1/workflows/executions"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/workflows", {
        method: "POST",
        body: JSON.stringify({
          name,
          trigger_type: trigger,
          agent_id: agentId,
          requires_approval: requiresApproval,
        }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["workflows"] }),
  });

  const runMutation = useMutation({
    mutationFn: (wfId: number) =>
      apiFetch(`/api/v1/workflows/${wfId}/execute`, {
        method: "POST",
        body: JSON.stringify({
          query: "Execute workflow controls and report findings.",
          idempotency_key: `ui-${wfId}-${Date.now()}`,
        }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["workflow-executions"] });
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  if (wfQuery.isLoading) return <LoadingState message="Loading workflows..." />;
  if (wfQuery.isError) return <ErrorState error={wfQuery.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Workflow Automation Builder"
        subtitle="Configure Trigger → Agent → Approval → Action pipelines persisted on backend"
      />

      {hasPermission("workflow:execute") && (
        <Card className="p-4">
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase text-slate-500">
            <GitBranch className="h-4 w-4 text-brand" /> Create New Workflow
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Workflow name"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <select
              value={trigger}
              onChange={(e) => setTrigger(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="manual">Trigger: Manual</option>
              <option value="schedule_weekly">Trigger: Weekly Schedule</option>
              <option value="invoice_upload">Trigger: Invoice Upload</option>
              <option value="month_end">Trigger: Month-End</option>
            </select>
            <select
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="month_end_closing">Agent: Month-End Closing</option>
              <option value="fraud_investigation">Agent: Fraud Investigation</option>
              <option value="reconciliation">Agent: Bank Reconciliation</option>
              <option value="tax_intelligence">Agent: Tax Intelligence</option>
            </select>
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-1.5 text-xs">
                <input
                  type="checkbox"
                  checked={requiresApproval}
                  onChange={(e) => setRequiresApproval(e.target.checked)}
                />
                Require Approval
              </label>
              <button
                type="button"
                onClick={() => createMutation.mutate()}
                className="inline-flex items-center gap-1 rounded-lg bg-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-hover"
              >
                <Plus className="h-3.5 w-3.5" /> Save
              </button>
            </div>
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(wfQuery.data?.workflows ?? []).map((wf) => (
          <Card key={wf.id} className="flex items-center justify-between p-4">
            <div>
              <div className="text-sm font-semibold text-slate-900 dark:text-white">{wf.name}</div>
              <div className="mt-1 flex items-center gap-2 text-xs text-slate-500">
                <Badge variant="info">{wf.agent_id}</Badge>
                <Badge variant={wf.requires_approval ? "warning" : "success"}>
                  {wf.requires_approval ? "Approval Required" : "Auto-Complete"}
                </Badge>
              </div>
            </div>
            {hasPermission("workflow:execute") && (
              <button
                type="button"
                disabled={runMutation.isPending}
                onClick={() => runMutation.mutate(wf.id)}
                className="inline-flex items-center gap-1 rounded-lg bg-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-hover"
              >
                <Play className="h-3.5 w-3.5" /> Execute
              </button>
            )}
          </Card>
        ))}
      </div>

      <Card className="p-4">
        <h3 className="mb-3 text-sm font-semibold">Workflow Execution History</h3>
        <div className="space-y-2 text-xs">
          {(execQuery.data?.executions ?? []).map((ex) => (
            <div key={ex.execution_id} className="flex items-center justify-between border-b border-slate-100 pb-2 dark:border-slate-800">
              <span>
                <strong>{ex.execution_id}</strong> (Workflow #{ex.workflow_id})
              </span>
              <div className="flex items-center gap-2">
                {ex.approval_id && <Badge variant="warning">{ex.approval_id}</Badge>}
                <Badge variant={ex.status === "completed" ? "success" : "info"}>{ex.status}</Badge>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function ApprovalsPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const query = useQuery({
    queryKey: ["approvals"],
    queryFn: () =>
      apiFetch<{
        approvals: Array<{
          request_id: string;
          action_type: string;
          requested_by_agent: string;
          summary: string;
          amount_usd: string | null;
          status: string;
        }>;
      }>("/api/v1/approvals"),
  });

  const decideMutation = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      apiFetch(`/api/v1/approvals/${id}/${approve ? "approve" : "reject"}`, {
        method: "POST",
        body: JSON.stringify({ note: approve ? "Approved in Approval Center" : "Rejected" }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["approvals"] }),
  });

  if (query.isLoading) return <LoadingState message="Loading Approval Center..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Approval Center"
        subtitle="Human-in-the-loop governance enforcing server-side authorization"
      />
      <div className="space-y-3">
        {(query.data?.approvals ?? []).length === 0 ? (
          <Card className="p-8 text-center text-xs text-slate-500">
            No approval requests yet. Execute a workflow or agent action requiring approval.
          </Card>
        ) : (
          (query.data?.approvals ?? []).map((a) => (
            <Card key={a.request_id} className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-brand">{a.request_id}</span>
                  <Badge variant="info">{a.action_type}</Badge>
                  <Badge
                    variant={
                      a.status === "approved"
                        ? "success"
                        : a.status === "rejected"
                          ? "danger"
                          : "warning"
                    }
                  >
                    {a.status.replace(/_/g, " ")}
                  </Badge>
                </div>
                <p className="text-xs text-slate-700 dark:text-slate-300">{a.summary}</p>
                <div className="text-[11px] text-slate-500">
                  Agent: {a.requested_by_agent}
                  {a.amount_usd ? ` · Amount: ${formatMoney(a.amount_usd)}` : ""}
                </div>
              </div>
              {a.status === "pending_approval" && hasPermission("workflow:decide") && (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => decideMutation.mutate({ id: a.request_id, approve: true })}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => decideMutation.mutate({ id: a.request_id, approve: false })}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-300 px-3 py-1.5 text-xs font-semibold text-rose-600 hover:bg-rose-50"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              )}
            </Card>
          ))
        )}
      </div>
    </div>
  );
}

export function ReportsPage() {
  const queryClient = useQueryClient();
  const [reportType, setReportType] = useState("executive_pnl");

  const listQuery = useQuery({
    queryKey: ["reports"],
    queryFn: () =>
      apiFetch<{
        reports: Array<{
          statement_id: string;
          statement_type: string;
          period_code: string;
          currency: string;
          created_at: string;
        }>;
      }>("/api/v1/reports"),
  });

  const genMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/reports/generate", {
        method: "POST",
        body: JSON.stringify({ report_type: reportType, period_code: "2026-Q4" }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["reports"] }),
  });

  const exportReport = async (statementId: string) => {
    const raw = await apiFetch<string>(`/api/v1/reports/export?statement_id=${statementId}`);
    const blob = new Blob([typeof raw === "string" ? raw : JSON.stringify(raw, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${statementId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (listQuery.isLoading) return <LoadingState message="Loading financial reports..." />;
  if (listQuery.isError) return <ErrorState error={listQuery.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Statements & Reporting Center"
        subtitle="Generate auditable deterministic P&L, Balance Sheet, Cash Flow, and Tax reports"
        actions={
          <div className="flex items-center gap-2">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="executive_pnl">Profit & Loss</option>
              <option value="balance_sheet">Balance Sheet</option>
              <option value="cash_flow">Cash Flow Statement</option>
              <option value="tax_summary">Tax / GST Summary</option>
            </select>
            <button
              type="button"
              onClick={() => genMutation.mutate()}
              disabled={genMutation.isPending}
              className="rounded-lg bg-brand px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-brand-hover"
            >
              {genMutation.isPending ? "Generating..." : "Generate Report"}
            </button>
          </div>
        }
      />
      <Card className="divide-y divide-slate-100 p-4 dark:divide-slate-800">
        {(listQuery.data?.reports ?? []).map((r) => (
          <div key={r.statement_id} className="flex items-center justify-between py-3 text-xs">
            <div>
              <span className="font-semibold">{r.statement_id}</span> · {r.statement_type} (
              {r.period_code})
            </div>
            <button
              type="button"
              onClick={() => void exportReport(r.statement_id)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium dark:border-slate-700"
            >
              <Download className="h-3.5 w-3.5" /> Export JSON
            </button>
          </div>
        ))}
      </Card>
    </div>
  );
}

export function IntegrationsPage() {
  const query = useQuery({
    queryKey: ["integrations-status"],
    queryFn: () => apiFetch<{ integrations: IntegrationItem[] }>("/api/v1/integrations/status"),
  });

  if (query.isLoading) return <LoadingState message="Checking backend integrations..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Integrations"
        subtitle="Verified backend connector status (never fabricated client-side)"
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(query.data?.integrations ?? []).map((item) => (
          <Card key={item.id} className="space-y-2 p-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Plug className="h-4 w-4 text-brand" />
                <span className="text-sm font-semibold">{item.name}</span>
              </div>
              <Badge
                variant={
                  item.status === "connected"
                    ? "success"
                    : item.status === "configuration_required"
                      ? "warning"
                      : "neutral"
                }
              >
                {item.status.replace(/_/g, " ")}
              </Badge>
            </div>
            <div className="text-xs text-slate-500">{item.category}</div>
            <p className="text-xs text-slate-600 dark:text-slate-400">{item.details}</p>
          </Card>
        ))}
      </div>
    </div>
  );
}

export function AIUsagePage() {
  const query = useQuery({
    queryKey: ["ai-usage"],
    queryFn: () =>
      apiFetch<{
        in_memory_dashboard: {
          total_requests: number;
          total_tokens: number;
          total_estimated_cost_usd: number;
          total_cache_hits: number;
          total_fallbacks: number;
        };
        persisted_executions_count: number;
        persisted_total_tokens: number;
      }>("/api/v1/ai/usage"),
  });

  if (query.isLoading) return <LoadingState message="Loading Gemini usage & cost metrics..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  const d = query.data!.in_memory_dashboard;
  return (
    <div className="space-y-6">
      <PageHeader title="AI Usage & Cost Monitoring" subtitle="Centralized Gemini telemetry across agents" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Persisted Executions" value={String(query.data!.persisted_executions_count)} />
        <StatCard label="Persisted Tokens" value={String(query.data!.persisted_total_tokens)} />
        <StatCard label="Cache Hits" value={String(d.total_cache_hits)} tone="positive" />
        <StatCard label="Estimated Cost" value={`$${d.total_estimated_cost_usd.toFixed(6)}`} />
      </div>
    </div>
  );
}

export function SettingsPage() {
  const { organization, refreshProfile, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [name, setName] = useState(organization?.name ?? "");
  const [currency, setCurrency] = useState(organization?.default_currency ?? "USD");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (organization) {
      setName(organization.name);
      setCurrency(organization.default_currency);
    }
  }, [organization]);

  const saveMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/organizations", {
        method: "PATCH",
        body: JSON.stringify({ name, default_currency: currency }),
      }),
    onSuccess: async () => {
      await refreshProfile();
      void queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-health"] });
      setSaved(true);
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Organization Settings" subtitle="Manage organization profile and default reporting currency" />
      <Card className="max-w-lg space-y-4 p-5">
        <div>
          <label className="block text-xs font-medium">Organization Name</label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <div>
          <label className="block text-xs font-medium">Default Currency</label>
          <input
            type="text"
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        {hasPermission("admin:users") && (
          <button
            type="button"
            onClick={() => saveMutation.mutate()}
            className="rounded-lg bg-brand px-4 py-2 text-xs font-semibold text-white hover:bg-brand-hover"
          >
            Save Settings
          </button>
        )}
        {saved && <p className="text-xs text-emerald-600">Settings saved.</p>}
      </Card>
    </div>
  );
}

export function TeamPage() {
  const query = useQuery({
    queryKey: ["team-users"],
    queryFn: () =>
      apiFetch<{ users: Array<{ id: number; email: string; full_name: string; is_active: boolean }> }>(
        "/api/v1/users",
      ),
  });
  if (query.isLoading) return <LoadingState message="Loading team members..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Team & Permissions" subtitle="Organization users & RBAC status" />
      <Card className="divide-y divide-slate-100 p-4 dark:divide-slate-800">
        {(query.data?.users ?? []).map((u) => (
          <div key={u.id} className="flex items-center justify-between py-3 text-xs">
            <div>
              <div className="font-semibold">{u.full_name}</div>
              <div className="text-slate-500">{u.email}</div>
            </div>
            <Badge variant={u.is_active ? "success" : "neutral"}>
              {u.is_active ? "Active" : "Inactive"}
            </Badge>
          </div>
        ))}
      </Card>
    </div>
  );
}

export function ActivityCenterPage() {
  const alertsQuery = useQuery({
    queryKey: ["alerts"],
    queryFn: () => apiFetch<{ alerts: AlertItem[] }>("/api/v1/alerts"),
  });

  if (alertsQuery.isLoading) return <LoadingState message="Loading activity center..." />;
  if (alertsQuery.isError) return <ErrorState error={alertsQuery.error} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Notification & Activity Center" subtitle="Real-time alerts from financial controls & AI monitoring" />
      <div className="space-y-2.5">
        {(alertsQuery.data?.alerts ?? []).map((a) => (
          <Card key={a.id} className="flex items-center justify-between p-4 text-xs">
            <div>
              <div className="font-semibold">{a.title}</div>
              <div className="text-slate-500">{a.description}</div>
            </div>
            <Badge variant={a.severity === "high" ? "danger" : "warning"}>{a.severity}</Badge>
          </Card>
        ))}
      </div>
    </div>
  );
}

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckSquare, Play, Search } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { apiFetch } from "../lib/apiClient";
import { formatMoney } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import type { AgingResponse, BudgetVarianceResponse, TransactionItem } from "../types/api";
import {
  Badge,
  Card,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../components/ui/Primitives";

export function TransactionsPage() {
  const navigate = useNavigate();
  const [txType, setTxType] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");

  const query = useQuery({
    queryKey: ["transactions", txType, statusFilter],
    queryFn: () => {
      const p = new URLSearchParams();
      if (txType) p.set("tx_type", txType);
      if (statusFilter) p.set("status", statusFilter);
      return apiFetch<{ count: number; transactions: TransactionItem[] }>(
        `/api/v1/transactions?${p.toString()}`,
      );
    },
  });

  const investigateMutation = useMutation({
    mutationFn: (txRef: string) =>
      apiFetch(`/api/v1/transactions/${txRef}/investigate`, { method: "POST" }),
    onSuccess: () => navigate("/investigations"),
  });

  if (query.isLoading) return <LoadingState message="Loading transactions..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  const rows = (query.data?.transactions ?? []).filter(
    (t) =>
      t.counterparty.toLowerCase().includes(search.toLowerCase()) ||
      t.tx_ref.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transactions Ledger"
        subtitle="Multi-tenant ledger with reconciliation status and AI investigation triggers"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search ref or counterparty..."
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            />
            <select
              value={txType}
              onChange={(e) => setTxType(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="">All Types</option>
              <option value="revenue">Revenue</option>
              <option value="expense">Expense</option>
              <option value="asset">Asset</option>
              <option value="liability">Liability</option>
            </select>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="">All Statuses</option>
              <option value="posted">Posted</option>
              <option value="flagged">Flagged</option>
              <option value="pending">Pending</option>
            </select>
          </div>
        }
      />

      <Card className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-divider bg-mist text-ink/75 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Ref</th>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Counterparty</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3 text-right">Amount</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Reconciled</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {rows.map((t) => (
              <tr key={t.tx_ref} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                <td className="px-4 py-3 font-semibold">{t.tx_ref}</td>
                <td className="px-4 py-3 text-slate-500">{t.tx_date}</td>
                <td className="px-4 py-3">{t.counterparty}</td>
                <td className="px-4 py-3">
                  <Badge variant={t.tx_type === "revenue" ? "success" : "neutral"}>{t.tx_type}</Badge>
                </td>
                <td className="px-4 py-3 text-slate-500">{t.category}</td>
                <td className="px-4 py-3 text-right font-semibold tabular-nums">
                  {formatMoney(t.amount_usd, t.currency)}
                </td>
                <td className="px-4 py-3">
                  <Badge variant={t.status === "flagged" ? "danger" : "success"}>{t.status}</Badge>
                </td>
                <td className="px-4 py-3">
                  <Badge variant={t.reconciled ? "success" : "warning"}>
                    {t.reconciled ? "Matched" : "Unreconciled"}
                  </Badge>
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => investigateMutation.mutate(t.tx_ref)}
                    className="inline-flex items-center gap-1 rounded border border-periwinkle px-2 py-1 text-[11px] font-medium text-brand hover:bg-periwinkle/25 dark:border-indigo-900 dark:text-indigo-300"
                  >
                    <Search className="h-3 w-3" /> Investigate
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export function ReconciliationPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const recQuery = useQuery({
    queryKey: ["reconciliation-records"],
    queryFn: () =>
      apiFetch<{
        count: number;
        records: Array<{
          id: number;
          tx_ref: string | null;
          bank_ref: string | null;
          match_status: string;
          confidence: string;
          methodology: string;
          variance_amount: string;
          unmatched_reason: string | null;
        }>;
      }>("/api/v1/reconciliation"),
  });

  const runMutation = useMutation({
    mutationFn: () => apiFetch("/api/v1/reconciliation/run", { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["reconciliation-records"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-health"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
    },
  });

  if (recQuery.isLoading) return <LoadingState message="Loading bank reconciliation..." />;
  if (recQuery.isError) return <ErrorState error={recQuery.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bank Reconciliation"
        subtitle="Exact reference, fuzzy vendor, tolerance, and partial-payment matching engine"
        actions={
          hasPermission("finance:reconcile") && (
            <button
              type="button"
              onClick={() => runMutation.mutate()}
              disabled={runMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-hover disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              {runMutation.isPending ? "Reconciling..." : "Run Reconciliation Engine"}
            </button>
          )
        }
      />

      <Card className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-divider bg-mist text-ink/75 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Ledger Ref</th>
              <th className="px-4 py-3">Bank Ref</th>
              <th className="px-4 py-3">Match Status</th>
              <th className="px-4 py-3">Confidence</th>
              <th className="px-4 py-3">Methodology</th>
              <th className="px-4 py-3 text-right">Variance</th>
              <th className="px-4 py-3">Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(recQuery.data?.records ?? []).map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-3 font-semibold">{r.tx_ref ?? "—"}</td>
                <td className="px-4 py-3">{r.bank_ref ?? "—"}</td>
                <td className="px-4 py-3">
                  <Badge
                    variant={
                      r.match_status === "matched"
                        ? "success"
                        : r.match_status === "partial_match"
                          ? "warning"
                          : "danger"
                    }
                  >
                    {r.match_status.replace(/_/g, " ")}
                  </Badge>
                </td>
                <td className="px-4 py-3 tabular-nums">{r.confidence}%</td>
                <td className="px-4 py-3 text-slate-500">{r.methodology}</td>
                <td className="px-4 py-3 text-right tabular-nums">{formatMoney(r.variance_amount)}</td>
                <td className="px-4 py-3 text-slate-500">{r.unmatched_reason ?? "Exact match"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export function PayablesPage() {
  const apQuery = useQuery({
    queryKey: ["payables"],
    queryFn: () =>
      apiFetch<{
        payables: Array<{
          invoice_number: string;
          vendor: string;
          total_amount_usd: string;
          due_date: string;
          status: string;
        }>;
      }>("/api/v1/payables"),
  });
  const agingQuery = useQuery({
    queryKey: ["ap-aging"],
    queryFn: () => apiFetch<AgingResponse>("/api/v1/payables/aging"),
  });

  if (apQuery.isLoading || agingQuery.isLoading) return <LoadingState message="Loading Accounts Payable..." />;
  if (apQuery.isError) return <ErrorState error={apQuery.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Accounts Payable"
        subtitle={`Total Outstanding AP: ${formatMoney(agingQuery.data?.total_outstanding_usd)}`}
      />
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-divider bg-mist text-ink/75 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Invoice #</th>
              <th className="px-4 py-3">Vendor</th>
              <th className="px-4 py-3">Due Date</th>
              <th className="px-4 py-3 text-right">Amount</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(apQuery.data?.payables ?? []).map((p) => (
              <tr key={p.invoice_number}>
                <td className="px-4 py-3 font-semibold">{p.invoice_number}</td>
                <td className="px-4 py-3">{p.vendor}</td>
                <td className="px-4 py-3">{p.due_date}</td>
                <td className="px-4 py-3 text-right tabular-nums">
                  {formatMoney(p.total_amount_usd)}
                </td>
                <td className="px-4 py-3">
                  <Badge
                    variant={
                      p.status === "paid"
                        ? "success"
                        : p.status === "disputed"
                          ? "danger"
                          : "warning"
                    }
                  >
                    {p.status}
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

export function ReceivablesPage() {
  const arQuery = useQuery({
    queryKey: ["receivables"],
    queryFn: () =>
      apiFetch<{
        receivables: Array<{
          invoice_number: string;
          customer: string;
          total_amount_usd: string;
          due_date: string;
          status: string;
        }>;
      }>("/api/v1/receivables"),
  });
  const collectionsQuery = useQuery({
    queryKey: ["collections"],
    queryFn: () =>
      apiFetch<{
        overdue_count: number;
        collection_queue: Array<{
          invoice_number: string;
          customer: string;
          outstanding_usd: string;
          due_date: string;
        }>;
      }>("/api/v1/receivables/collections"),
  });

  if (arQuery.isLoading) return <LoadingState message="Loading Accounts Receivable..." />;
  if (arQuery.isError) return <ErrorState error={arQuery.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Accounts Receivable & Collections"
        subtitle={`${collectionsQuery.data?.overdue_count ?? 0} overdue invoices requiring collection follow-up`}
      />
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-divider bg-mist text-ink/75 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Invoice #</th>
              <th className="px-4 py-3">Customer</th>
              <th className="px-4 py-3">Due Date</th>
              <th className="px-4 py-3 text-right">Amount</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(arQuery.data?.receivables ?? []).map((r) => (
              <tr key={r.invoice_number}>
                <td className="px-4 py-3 font-semibold">{r.invoice_number}</td>
                <td className="px-4 py-3">{r.customer}</td>
                <td className="px-4 py-3">{r.due_date}</td>
                <td className="px-4 py-3 text-right tabular-nums">
                  {formatMoney(r.total_amount_usd)}
                </td>
                <td className="px-4 py-3">
                  <Badge variant={r.status === "paid" ? "success" : "danger"}>{r.status}</Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export function ExpensesPage() {
  const query = useQuery({
    queryKey: ["expenses"],
    queryFn: () =>
      apiFetch<{ expenses: TransactionItem[]; budget_variance: BudgetVarianceResponse }>(
        "/api/v1/expenses",
      ),
  });

  if (query.isLoading) return <LoadingState message="Loading expenses..." />;
  if (query.isError) return <ErrorState error={query.error} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Expense Intelligence" subtitle="Operating spend & budget policy exceptions" />
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-divider bg-mist text-ink/75 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Ref</th>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Vendor</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3 text-right">Amount</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(query.data?.expenses ?? []).map((e) => (
              <tr key={e.tx_ref}>
                <td className="px-4 py-3 font-semibold">{e.tx_ref}</td>
                <td className="px-4 py-3">{e.tx_date}</td>
                <td className="px-4 py-3">{e.counterparty}</td>
                <td className="px-4 py-3">{e.category}</td>
                <td className="px-4 py-3 text-right tabular-nums">{formatMoney(e.amount_usd)}</td>
                <td className="px-4 py-3">
                  <Badge variant={e.status === "flagged" ? "danger" : "success"}>{e.status}</Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export function DirectoryPage({ kind }: { kind: "vendors" | "customers" | "procurement" }) {
  const endpoint =
    kind === "vendors"
      ? "/api/v1/vendors"
      : kind === "customers"
        ? "/api/v1/customers"
        : "/api/v1/purchase-orders";

  const query = useQuery({
    queryKey: ["directory", kind],
    queryFn: () => apiFetch<Record<string, Array<Record<string, unknown>>>>(endpoint),
  });

  if (query.isLoading) return <LoadingState message={`Loading ${kind}...`} />;
  if (query.isError) return <ErrorState error={query.error} />;

  const items = Object.values(query.data ?? {})[0] ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={kind === "vendors" ? "Vendors" : kind === "customers" ? "Customers" : "Procurement Orders"}
        subtitle="Verified organization directory records"
      />
      <Card className="overflow-x-auto p-4">
        {items.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-500">
            No {kind} records found for this organization.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800">
              <tr>
                {Object.keys(items[0]).map((k) => (
                  <th key={k} className="px-3 py-2 uppercase text-slate-500">
                    {k.replace(/_/g, " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((row, idx) => (
                <tr key={idx}>
                  {Object.values(row).map((val, i) => (
                    <td key={i} className="px-3 py-2.5">
                      {String(val ?? "—")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

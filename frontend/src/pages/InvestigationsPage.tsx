import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Search, ShieldAlert } from "lucide-react";
import { apiFetch } from "../lib/apiClient";
import type { InvestigationCase, TransactionItem } from "../types/api";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../components/ui/Primitives";

export function InvestigationsPage() {
  const queryClient = useQueryClient();
  const [selectedTx, setSelectedTx] = useState("TX-1006");
  const [activeCase, setActiveCase] = useState<InvestigationCase | null>(null);
  const [noteInput, setNoteInput] = useState("");

  const txQuery = useQuery({
    queryKey: ["tx-for-investigation"],
    queryFn: () => apiFetch<{ transactions: TransactionItem[] }>("/api/v1/transactions"),
  });

  const casesQuery = useQuery({
    queryKey: ["investigations"],
    queryFn: () => apiFetch<{ investigations: InvestigationCase[] }>("/api/v1/investigations"),
  });

  const startMutation = useMutation({
    mutationFn: (txRef: string) =>
      apiFetch<{ case_id: string }>("/api/v1/ai/investigate", {
        method: "POST",
        body: JSON.stringify({ transaction_ref: txRef, create_case: true }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["investigations"] });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ caseId, status, note }: { caseId: string; status: string; note?: string }) =>
      apiFetch(`/api/v1/investigations/${caseId}`, {
        method: "PATCH",
        body: JSON.stringify({ status, note: note || undefined }),
      }),
    onSuccess: () => {
      setNoteInput("");
      void queryClient.invalidateQueries({ queryKey: ["investigations"] });
    },
  });

  if (casesQuery.isLoading) return <LoadingState message="Loading investigation cases..." />;
  if (casesQuery.isError) return <ErrorState error={casesQuery.error} />;

  const cases = casesQuery.data?.investigations ?? [];

  const exportCase = (c: InvestigationCase) => {
    const blob = new Blob([JSON.stringify(c, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${c.case_id}-investigation-report.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Financial Investigation Workspace"
        subtitle="Evidence-backed anomaly investigation across transactions, invoices, bank lines, and approvals"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Select transaction to investigate"
              value={selectedTx}
              onChange={(e) => setSelectedTx(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium dark:border-slate-700 dark:bg-slate-900"
            >
              {(txQuery.data?.transactions ?? []).map((t) => (
                <option key={t.tx_ref} value={t.tx_ref}>
                  {t.tx_ref} · {t.counterparty} (${t.amount_usd})
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={startMutation.isPending}
              onClick={() => startMutation.mutate(selectedTx)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-hover disabled:opacity-60"
            >
              <Search className="h-3.5 w-3.5" />
              {startMutation.isPending ? "Investigating..." : "Start Investigation"}
            </button>
          </div>
        }
      />

      {startMutation.isError && <ErrorState error={startMutation.error} />}

      {cases.length === 0 ? (
        <EmptyState
          title="No Investigation Cases Yet"
          description="Select a transaction above and click Start Investigation to gather evidence and run Gemini root-cause analysis."
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-1">
            {cases.map((c) => (
              <Card
                key={c.case_id}
                className={`cursor-pointer p-4 ${
                  activeCase?.case_id === c.case_id ? "ring-2 ring-brand" : ""
                }`}
              >
                <div onClick={() => setActiveCase(c)} className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-brand">{c.case_id}</span>
                    <Badge variant={c.severity === "high" ? "danger" : "warning"}>
                      {c.severity} · {c.status}
                    </Badge>
                  </div>
                  <div className="text-xs font-medium text-slate-900 dark:text-white">
                    Transaction: {c.transaction_ref ?? "N/A"}
                  </div>
                  <p className="line-clamp-2 text-xs text-slate-500">{c.summary}</p>
                </div>
              </Card>
            ))}
          </div>

          <Card className="p-5 lg:col-span-2">
            {activeCase ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900 dark:text-white">
                      Case {activeCase.case_id} ({activeCase.transaction_ref})
                    </h2>
                    <p className="text-xs text-slate-500">{activeCase.summary}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => exportCase(activeCase)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium dark:border-slate-700"
                  >
                    <Download className="h-3.5 w-3.5" /> Export Report
                  </button>
                </div>

                {activeCase.findings.identified_discrepancies && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 dark:border-amber-900 dark:bg-amber-950/30">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
                      <ShieldAlert className="h-4 w-4" /> Identified Discrepancies (Requires Review)
                    </div>
                    <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-slate-700 dark:text-slate-300">
                      {activeCase.findings.identified_discrepancies.map((d, i) => (
                        <li key={i}>{d}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                  <div className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                    Supporting Evidence Bundle
                  </div>
                  <pre className="mt-2 max-h-56 overflow-auto text-[11px] text-slate-600 dark:text-slate-400">
                    {JSON.stringify(activeCase.evidence, null, 2)}
                  </pre>
                </div>

                <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 pt-3 dark:border-slate-800">
                  <input
                    type="text"
                    value={noteInput}
                    onChange={(e) => setNoteInput(e.target.value)}
                    placeholder="Add investigator note..."
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                  />
                  {["under_review", "awaiting_approval", "resolved", "dismissed"].map((st) => (
                    <button
                      key={st}
                      type="button"
                      onClick={() =>
                        updateMutation.mutate({
                          caseId: activeCase.case_id,
                          status: st,
                          note: noteInput,
                        })
                      }
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      {st.replace(/_/g, " ")}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="py-12 text-center text-xs text-slate-500">
                Select an investigation case on the left to inspect evidence, anomalies, and status
                controls.
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}

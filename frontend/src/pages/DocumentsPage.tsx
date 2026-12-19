import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Eye, EyeOff, FileText, Trash2, UploadCloud, XCircle } from "lucide-react";
import { apiFetch } from "../lib/apiClient";
import { useAuth } from "../context/AuthContext";
import type { DocumentItem } from "../types/api";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../components/ui/Primitives";
import { DocumentPreviewPanel } from "../components/documents/DocumentPreviewPanel";

const EDITABLE_KEYS = [
  "vendor_or_issuer",
  "customer_name",
  "document_number",
  "issue_date",
  "due_date",
  "gstin_or_tax_id",
  "subtotal",
  "tax_amount",
  "total_amount",
  "currency",
] as const;

export function DocumentsPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [docType, setDocType] = useState("invoice");
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [showPreview, setShowPreview] = useState(true);
  const [fullscreenPreview, setFullscreenPreview] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [postDirection, setPostDirection] = useState<"payable" | "receivable">("payable");
  const [postCategory, setPostCategory] = useState("vendor_services");
  const [postingNotice, setPostingNotice] = useState<string | null>(null);

  const docsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: () => apiFetch<{ documents: DocumentItem[] }>("/api/v1/documents"),
  });

  const detailQuery = useQuery({
    queryKey: ["document-detail", selectedDocId],
    enabled: Boolean(selectedDocId),
    queryFn: () =>
      apiFetch<{
        document_id: string;
        filename: string;
        mime_type?: string;
        document_type: string;
        verification_status: string;
        confidence_score: string;
        extracted: Record<string, unknown>;
      }>(`/api/v1/documents/${selectedDocId}`),
  });

  useEffect(() => {
    if (!detailQuery.data) return;
    const ext = detailQuery.data.extracted;
    const nextEdits: Record<string, string> = {};
    for (const k of EDITABLE_KEYS) {
      nextEdits[k] = ext[k] != null ? String(ext[k]) : "";
    }
    setEdits(nextEdits);
    if (ext.customer_name && !ext.vendor_or_issuer) {
      setPostDirection("receivable");
      setPostCategory("saas_subscription");
    } else {
      setPostDirection("payable");
      setPostCategory("vendor_services");
    }
    setPostingNotice(null);
  }, [detailQuery.data]);

  const invalidateFinancialViews = () => {
    for (const key of [
      "documents",
      "dashboard-overview",
      "dashboard-health",
      "transactions",
      "payables",
      "receivables",
      "ap-aging",
      "ar-aging",
      "expenses",
      "directory",
      "alerts",
      "reconciliation-records",
      "budgets",
      "forecast-cash-flow",
    ]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
  };

  const uploadMutation = useMutation({
    mutationFn: async (files: FileList) => {
      let lastDocId: string | null = null;
      for (const file of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("document_type", docType);
        const res = await apiFetch<{ document_id: string }>("/api/v1/documents/upload", {
          method: "POST",
          body: fd,
        });
        lastDocId = res.document_id;
      }
      return lastDocId;
    },
    onSuccess: (lastDocId) => {
      setUploadError(null);
      if (lastDocId) {
        setSelectedDocId(lastDocId);
        setShowPreview(true);
      }
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    },
  });

  const verifyMutation = useMutation({
    mutationFn: ({ id, approved }: { id: string; approved: boolean }) =>
      apiFetch<{
        document_id: string;
        verification_status: string;
        posting?: {
          posted?: boolean;
          tx_ref?: string;
          invoice_number?: string;
          total_amount?: string;
          currency?: string;
          bank_lines_created?: string[];
          reason?: string;
        };
      }>(`/api/v1/documents/${id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          approved,
          direction: postDirection,
          category: postCategory,
          corrected_fields: edits,
        }),
      }),
    onSuccess: (data) => {
      invalidateFinancialViews();
      void queryClient.invalidateQueries({ queryKey: ["document-detail", selectedDocId] });
      const p = data.posting;
      if (p?.posted && p.tx_ref) {
        setPostingNotice(
          `Verified & posted to ledger: ${p.tx_ref} (Invoice ${p.invoice_number}, ${p.currency} ${p.total_amount}). Dashboard & AP/AR updated.`,
        );
      } else if (p?.posted && p.bank_lines_created?.length) {
        setPostingNotice(
          `Verified & imported ${p.bank_lines_created.length} bank statement line(s) for Reconciliation.`,
        );
      } else {
        setPostingNotice(p?.reason ?? `Document marked ${data.verification_status}.`);
      }
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedDocId(null);
      setFullscreenPreview(false);
      setPostingNotice(null);
      invalidateFinancialViews();
    },
  });

  if (docsQuery.isLoading) return <LoadingState message="Loading documents..." />;
  if (docsQuery.isError) return <ErrorState error={docsQuery.error} />;

  const docs = (docsQuery.data?.documents ?? []).filter((d) =>
    d.filename.toLowerCase().includes(search.toLowerCase()),
  );

  const lineItems = Array.isArray(detailQuery.data?.extracted?.line_items)
    ? (detailQuery.data!.extracted.line_items as Array<Record<string, unknown>>)
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Document Intelligence"
        subtitle="Upload PDFs, images, CSV, and Excel sheets — preview formatted contents side-by-side with Gemini extraction"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Document category"
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="rounded-lg border border-divider bg-canvas px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="invoice">Invoice</option>
              <option value="receipt">Receipt</option>
              <option value="bank_statement">Bank Statement</option>
              <option value="credit_note">Credit Note</option>
              <option value="debit_note">Debit Note</option>
              <option value="purchase_order">Purchase Order</option>
              <option value="financial_statement">Financial Statement</option>
              <option value="contract">Contract</option>
            </select>
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search documents..."
              className="rounded-lg border border-divider bg-canvas px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            />
            {selectedDocId && (
              <button
                type="button"
                onClick={() => setShowPreview((p) => !p)}
                className="inline-flex items-center gap-1 rounded-lg border border-divider bg-mist px-3 py-1.5 text-xs font-medium text-ink hover:bg-canvas dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                {showPreview ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                {showPreview ? "Hide Preview" : "Show Preview"}
              </button>
            )}
          </div>
        }
      />

      {hasPermission("documents:upload") && (
        <Card className="border-dashed border-divider bg-mist/50 p-6 text-center dark:border-slate-700 dark:bg-slate-900">
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (e.dataTransfer.files.length > 0) {
                uploadMutation.mutate(e.dataTransfer.files);
              }
            }}
            className="flex flex-col items-center"
          >
            <UploadCloud className="h-8 w-8 text-brand dark:text-indigo-400" />
            <p className="mt-2 text-sm font-medium text-ink dark:text-slate-200">
              Drag & drop invoices, receipts, bank statements, CSV, or XLSX spreadsheets here
            </p>
            <p className="mt-0.5 text-xs text-ink/60 dark:text-slate-400">
              After upload, a formatted sheet/document preview opens automatically for review.
            </p>
            <label className="mt-3 cursor-pointer rounded-lg bg-brand px-4 py-2 text-xs font-semibold text-white hover:bg-brand-hover">
              {uploadMutation.isPending ? "Uploading & Extracting..." : "Select Files"}
              <input
                type="file"
                multiple
                accept=".pdf,.png,.jpg,.jpeg,.webp,.csv,.xlsx,.txt"
                className="hidden"
                onChange={(e) => {
                  if (e.target.files && e.target.files.length > 0) {
                    uploadMutation.mutate(e.target.files);
                  }
                }}
              />
            </label>
          </div>
        </Card>
      )}

      {uploadError && <ErrorState error={new Error(uploadError)} />}

      {postingNotice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300">
          {postingNotice}
        </div>
      )}

      {/* Dynamic Document & Sheet Preview Section (appears immediately after upload or clicking Preview) */}
      {selectedDocId && showPreview && (
        <DocumentPreviewPanel
          documentId={selectedDocId}
          onToggleFullscreen={() => setFullscreenPreview(true)}
        />
      )}

      {/* Fullscreen Preview Modal */}
      {selectedDocId && fullscreenPreview && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
          <div className="w-full max-w-6xl">
            <DocumentPreviewPanel
              documentId={selectedDocId}
              isFullscreen
              onToggleFullscreen={() => setFullscreenPreview(false)}
              onCloseFullscreen={() => setFullscreenPreview(false)}
            />
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-4">
          <h2 className="mb-3 text-sm font-semibold text-ink dark:text-white">
            Uploaded Documents ({docs.length})
          </h2>
          {docs.length === 0 ? (
            <EmptyState
              title="No Documents Found"
              description="Upload an invoice, receipt, PDF, or XLSX/CSV sheet to preview and extract."
            />
          ) : (
            <div className="space-y-2">
              {docs.map((d) => (
                <div
                  key={d.document_id}
                  onClick={() => setSelectedDocId(d.document_id)}
                  className={`flex cursor-pointer items-center justify-between gap-2 rounded-lg border p-3 transition ${
                    selectedDocId === d.document_id
                      ? "border-brand bg-mist dark:bg-indigo-950/30"
                      : "border-divider hover:bg-mist/60 dark:border-slate-800 dark:hover:bg-slate-800/40"
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <FileText className="h-4 w-4 shrink-0 text-brand" />
                    <div className="min-w-0">
                      <div className="truncate text-xs font-semibold text-ink dark:text-white">
                        {d.filename}
                      </div>
                      <div className="text-[11px] text-ink/60 dark:text-slate-400">
                        {d.document_id} · {d.document_type} · Confidence {d.confidence_score}%
                      </div>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedDocId(d.document_id);
                        setShowPreview(true);
                      }}
                      className="inline-flex items-center gap-1 rounded-md border border-divider bg-canvas px-2 py-1 text-[11px] font-medium text-ink hover:bg-mist dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                    >
                      <Eye className="h-3 w-3 text-brand" /> Preview
                    </button>
                    <Badge
                      variant={
                        d.verification_status === "verified"
                          ? "success"
                          : d.verification_status === "rejected"
                            ? "danger"
                            : "warning"
                      }
                    >
                      {d.verification_status.replace(/_/g, " ")}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-4">
          <h2 className="mb-3 text-sm font-semibold text-ink dark:text-white">
            Extracted Fields, Manual Correction & Ledger Posting
          </h2>
          {detailQuery.data ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold">{detailQuery.data.filename}</div>
                <div className="flex flex-wrap items-center gap-2">
                  {hasPermission("documents:verify") && (
                    <>
                      <button
                        type="button"
                        disabled={verifyMutation.isPending}
                        onClick={() =>
                          verifyMutation.mutate({
                            id: detailQuery.data!.document_id,
                            approved: true,
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-60"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {verifyMutation.isPending ? "Posting..." : "Confirm & Post to Ledger"}
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          verifyMutation.mutate({
                            id: detailQuery.data!.document_id,
                            approved: false,
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-divider px-2.5 py-1.5 text-xs font-medium hover:bg-mist"
                      >
                        <XCircle className="h-3.5 w-3.5 text-amber-600" /> Reject
                      </button>
                      <button
                        type="button"
                        onClick={() => deleteMutation.mutate(detailQuery.data!.document_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-300 px-2.5 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" /> Delete
                      </button>
                    </>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 rounded-lg border border-divider bg-mist/60 p-3 dark:border-slate-800 dark:bg-slate-950/40">
                <div>
                  <label className="block text-[10px] font-semibold uppercase text-ink/60">
                    Ledger Classification
                  </label>
                  <select
                    value={postDirection}
                    onChange={(e) => setPostDirection(e.target.value as "payable" | "receivable")}
                    className="mt-1 w-full rounded border border-divider bg-canvas px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="payable">Accounts Payable (Expense)</option>
                    <option value="receivable">Accounts Receivable (Revenue)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-semibold uppercase text-ink/60">
                    Category
                  </label>
                  <input
                    type="text"
                    value={postCategory}
                    onChange={(e) => setPostCategory(e.target.value)}
                    className="mt-1 w-full rounded border border-divider bg-canvas px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                {EDITABLE_KEYS.map((k) => {
                  const val = edits[k] ?? "";
                  const missing = val === "";
                  return (
                    <div
                      key={k}
                      className={`rounded-lg border p-2 text-xs ${
                        missing
                          ? "border-amber-300 bg-amber-50/50 dark:border-amber-900 dark:bg-amber-950/20"
                          : "border-divider bg-canvas dark:border-slate-800 dark:bg-slate-900"
                      }`}
                    >
                      <label className="block text-[10px] uppercase text-ink/60 dark:text-slate-400">
                        {k.replace(/_/g, " ")}
                      </label>
                      <input
                        type="text"
                        value={val}
                        placeholder="Uncertain / Missing"
                        onChange={(e) => setEdits((prev) => ({ ...prev, [k]: e.target.value }))}
                        className="mt-0.5 w-full bg-transparent text-xs font-medium text-ink focus:outline-none dark:text-white"
                      />
                    </div>
                  );
                })}
              </div>

              {lineItems.length > 0 && (
                <div className="overflow-x-auto rounded-lg border border-divider dark:border-slate-800">
                  <div className="border-b border-divider bg-mist px-3 py-1.5 text-[11px] font-semibold uppercase text-ink/70 dark:border-slate-800 dark:bg-slate-950">
                    Extracted Line Items ({lineItems.length})
                  </div>
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-divider bg-mist/60 dark:border-slate-800">
                      <tr>
                        {Object.keys(lineItems[0]).map((col) => (
                          <th key={col} className="px-3 py-1.5 text-[11px] font-semibold">
                            {col.replace(/_/g, " ")}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-divider dark:divide-slate-800">
                      {lineItems.map((item, idx) => (
                        <tr key={idx}>
                          {Object.values(item).map((v, cIdx) => (
                            <td key={cIdx} className="px-3 py-1.5 tabular-nums">
                              {String(v ?? "—")}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {typeof detailQuery.data.extracted.summary === "string" && (
                <div className="rounded-lg border border-divider bg-mist/40 p-2.5 text-xs text-ink/80 dark:border-slate-800 dark:text-slate-300">
                  <strong>Gemini Summary:</strong> {detailQuery.data.extracted.summary}
                </div>
              )}
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-ink/60 dark:text-slate-400">
              Upload or select a document to preview its formatted sheets/pages and verify
              extracted fields.
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

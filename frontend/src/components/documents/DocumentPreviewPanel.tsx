import React, { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Download,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Maximize2,
  Minimize2,
  Search,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { apiFetch, getStoredToken } from "../../lib/apiClient";
import { Badge, Card, ErrorState, LoadingState } from "../ui/Primitives";

export interface SpreadsheetSheet {
  name: string;
  headers: string[];
  rows: string[][];
  total_rows: number;
  truncated: boolean;
}

export interface DocumentPreviewPayload {
  document_id: string;
  filename: string;
  mime_type: string;
  document_type: string;
  file_size_bytes: number;
  file_url: string;
  preview_kind: "spreadsheet" | "image" | "pdf" | "text";
  sheets?: SpreadsheetSheet[];
  text_content?: string;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function isNumericCell(val: string): boolean {
  const trimmed = val.trim();
  if (!trimmed) return false;
  return /^[$€£₹\-+]?\d[\d,]*(\.\d+)?%?$/.test(trimmed);
}

export function DocumentPreviewPanel({
  documentId,
  onCloseFullscreen,
  isFullscreen = false,
  onToggleFullscreen,
}: {
  documentId: string;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
  onCloseFullscreen?: () => void;
}) {
  const [activeSheetIdx, setActiveSheetIdx] = useState(0);
  const [sheetSearch, setSheetSearch] = useState("");
  const [zoomPct, setZoomPct] = useState(100);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [blobLoading, setBlobLoading] = useState(false);

  const previewQuery = useQuery({
    queryKey: ["document-preview", documentId],
    queryFn: () =>
      apiFetch<DocumentPreviewPayload>(`/api/v1/documents/${documentId}/preview`),
  });

  useEffect(() => {
    setActiveSheetIdx(0);
    setSheetSearch("");
    setZoomPct(100);
  }, [documentId]);

  useEffect(() => {
    const data = previewQuery.data;
    if (!data || (data.preview_kind !== "image" && data.preview_kind !== "pdf")) {
      setBlobUrl(null);
      return;
    }

    let cancelled = false;
    let createdUrl: string | null = null;
    setBlobLoading(true);

    const token = getStoredToken();
    const apiBase = import.meta.env.VITE_API_BASE_URL ?? "";
    fetch(`${apiBase}${data.file_url}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.blob();
      })
      .then((blob) => {
        if (cancelled) return;
        createdUrl = URL.createObjectURL(blob);
        setBlobUrl(createdUrl);
      })
      .catch(() => {
        if (!cancelled) setBlobUrl(null);
      })
      .finally(() => {
        if (!cancelled) setBlobLoading(false);
      });

    return () => {
      cancelled = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [previewQuery.data]);

  const handleDownload = async () => {
    const data = previewQuery.data;
    if (!data) return;
    const token = getStoredToken();
    const apiBase = import.meta.env.VITE_API_BASE_URL ?? "";
    const res = await fetch(`${apiBase}${data.file_url}?download=true`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = data.filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const sheets = previewQuery.data?.sheets ?? [];
  const activeSheet = sheets[activeSheetIdx] ?? sheets[0];

  const filteredRows = useMemo(() => {
    if (!activeSheet) return [];
    const q = sheetSearch.trim().toLowerCase();
    if (!q) return activeSheet.rows;
    return activeSheet.rows.filter((row) =>
      row.some((cell) => cell.toLowerCase().includes(q)),
    );
  }, [activeSheet, sheetSearch]);

  if (previewQuery.isLoading) {
    return <LoadingState message="Rendering document preview..." />;
  }
  if (previewQuery.isError) {
    return <ErrorState error={previewQuery.error} onRetry={() => previewQuery.refetch()} />;
  }

  const preview = previewQuery.data!;
  const KindIcon =
    preview.preview_kind === "spreadsheet"
      ? FileSpreadsheet
      : preview.preview_kind === "image"
        ? ImageIcon
        : FileText;

  return (
    <Card className="flex flex-col overflow-hidden">
      {/* Header Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-divider bg-mist px-4 py-3 dark:border-slate-800 dark:bg-slate-950">
        <div className="flex items-center gap-2">
          <KindIcon className="h-4 w-4 text-brand dark:text-indigo-400" />
          <div>
            <div className="text-xs font-semibold text-ink dark:text-white">
              {preview.filename}
            </div>
            <div className="text-[11px] text-ink/60 dark:text-slate-400">
              {preview.preview_kind.toUpperCase()} · {formatBytes(preview.file_size_bytes)}
            </div>
          </div>
          <Badge variant="info">{preview.document_type.replace(/_/g, " ")}</Badge>
        </div>

        <div className="flex items-center gap-1.5">
          {preview.preview_kind === "image" && (
            <>
              <button
                type="button"
                aria-label="Zoom out"
                onClick={() => setZoomPct((z) => Math.max(50, z - 25))}
                className="rounded-md border border-divider bg-canvas p-1.5 text-ink/75 hover:bg-mist dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <span className="px-1 text-[11px] font-medium tabular-nums">{zoomPct}%</span>
              <button
                type="button"
                aria-label="Zoom in"
                onClick={() => setZoomPct((z) => Math.min(200, z + 25))}
                className="rounded-md border border-divider bg-canvas p-1.5 text-ink/75 hover:bg-mist dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
            </>
          )}

          <button
            type="button"
            onClick={() => void handleDownload()}
            className="inline-flex items-center gap-1 rounded-md border border-divider bg-canvas px-2.5 py-1 text-xs font-medium text-ink hover:bg-mist dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <Download className="h-3.5 w-3.5" /> Download
          </button>

          {onToggleFullscreen && (
            <button
              type="button"
              aria-label={isFullscreen ? "Exit fullscreen preview" : "Expand preview"}
              onClick={onToggleFullscreen}
              className="rounded-md border border-divider bg-canvas p-1.5 text-ink/75 hover:bg-mist dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
            >
              {isFullscreen ? (
                <Minimize2 className="h-3.5 w-3.5" />
              ) : (
                <Maximize2 className="h-3.5 w-3.5" />
              )}
            </button>
          )}

          {onCloseFullscreen && (
            <button
              type="button"
              onClick={onCloseFullscreen}
              className="rounded-md bg-ink px-2.5 py-1 text-xs font-semibold text-white hover:bg-slate-700"
            >
              Close
            </button>
          )}
        </div>
      </div>

      {/* Spreadsheet Preview */}
      {preview.preview_kind === "spreadsheet" && activeSheet && (
        <div className="flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-divider bg-canvas px-4 py-2 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex flex-wrap items-center gap-1.5">
              {sheets.map((s, idx) => (
                <button
                  key={s.name}
                  type="button"
                  onClick={() => setActiveSheetIdx(idx)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                    idx === activeSheetIdx
                      ? "bg-brand text-white"
                      : "bg-mist text-ink hover:bg-divider/50 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  {s.name} ({s.total_rows})
                </button>
              ))}
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-muted-icon" />
              <input
                type="search"
                value={sheetSearch}
                onChange={(e) => setSheetSearch(e.target.value)}
                placeholder="Filter sheet rows..."
                className="rounded-md border border-divider bg-mist/40 py-1 pl-7 pr-2.5 text-xs focus:border-brand focus:outline-none dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>

          <div className={`${isFullscreen ? "max-h-[70vh]" : "max-h-96"} overflow-auto`}>
            {activeSheet.headers.length === 0 ? (
              <div className="py-10 text-center text-xs text-ink/60">
                This sheet has no tabular rows.
              </div>
            ) : (
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 z-10 border-b border-divider bg-mist text-ink/80 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
                  <tr>
                    <th className="w-10 border-r border-divider px-2.5 py-2 text-center text-[10px] font-semibold text-ink/50 dark:border-slate-800">
                      #
                    </th>
                    {activeSheet.headers.map((h, hIdx) => (
                      <th
                        key={hIdx}
                        className="whitespace-nowrap border-r border-divider px-3 py-2 font-semibold dark:border-slate-800"
                      >
                        {h || `Col ${hIdx + 1}`}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-divider dark:divide-slate-800">
                  {filteredRows.map((row, rIdx) => (
                    <tr
                      key={rIdx}
                      className="hover:bg-mist/50 dark:hover:bg-slate-800/40"
                    >
                      <td className="border-r border-divider bg-mist/40 px-2.5 py-1.5 text-center text-[11px] tabular-nums text-ink/50 dark:border-slate-800 dark:bg-slate-950/40">
                        {rIdx + 1}
                      </td>
                      {activeSheet.headers.map((_, cIdx) => {
                        const cell = row[cIdx] ?? "";
                        const numeric = isNumericCell(cell);
                        return (
                          <td
                            key={cIdx}
                            className={`whitespace-nowrap border-r border-divider px-3 py-1.5 dark:border-slate-800 ${
                              numeric ? "text-right font-medium tabular-nums" : ""
                            }`}
                          >
                            {cell || <span className="text-muted-icon">—</span>}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          {activeSheet.truncated && (
            <div className="border-t border-divider bg-mist/50 px-4 py-1.5 text-[11px] text-ink/60 dark:border-slate-800">
              Showing first 250 rows. Download the file for the complete sheet.
            </div>
          )}
        </div>
      )}

      {/* Image Preview */}
      {preview.preview_kind === "image" && (
        <div
          className={`flex items-center justify-center overflow-auto bg-mist/50 p-4 dark:bg-slate-950 ${
            isFullscreen ? "min-h-[65vh]" : "max-h-96 min-h-[260px]"
          }`}
        >
          {blobLoading ? (
            <LoadingState message="Loading image preview..." />
          ) : blobUrl ? (
            <img
              src={blobUrl}
              alt={preview.filename}
              style={{ width: `${zoomPct}%`, maxWidth: "none" }}
              className="rounded-lg border border-divider bg-canvas shadow-sm"
            />
          ) : (
            <div className="text-xs text-ink/60">Unable to load image preview.</div>
          )}
        </div>
      )}

      {/* PDF Preview */}
      {preview.preview_kind === "pdf" && (
        <div className="bg-mist/50 dark:bg-slate-950">
          {blobLoading ? (
            <LoadingState message="Loading PDF document..." />
          ) : blobUrl ? (
            <iframe
              src={blobUrl}
              title={`PDF Preview: ${preview.filename}`}
              className={`w-full border-0 ${isFullscreen ? "h-[75vh]" : "h-96"}`}
            />
          ) : (
            <div className="py-12 text-center text-xs text-ink/60">
              PDF preview unavailable in this environment. Use Download to open locally.
            </div>
          )}
        </div>
      )}

      {/* Plain Text Preview */}
      {preview.preview_kind === "text" && (
        <pre
          className={`overflow-auto bg-mist/40 p-4 font-mono text-xs leading-relaxed text-ink dark:bg-slate-950 dark:text-slate-200 ${
            isFullscreen ? "max-h-[70vh]" : "max-h-96"
          }`}
        >
          {preview.text_content}
        </pre>
      )}
    </Card>
  );
}

import React from "react";
import { CheckCircle2, Cpu, Link2, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import type { AIResponseMetadata, CopilotStructuredOutput } from "../../types/api";
import { Badge } from "../ui/Primitives";

export function StructuredAIResponse({
  output,
  metadata,
  routedAgent,
}: {
  output: CopilotStructuredOutput | string;
  metadata?: AIResponseMetadata;
  routedAgent?: string;
}) {
  if (typeof output === "string") {
    return (
      <div className="space-y-2 text-sm text-slate-800 dark:text-slate-200">
        <p className="whitespace-pre-wrap leading-relaxed">{output}</p>
      </div>
    );
  }

  const findings = output.findings ?? output.discrepancies_or_anomalies ?? output.steps ?? [];
  const recommendations =
    output.recommendations ?? output.recommended_actions ?? output.blockers ?? [];
  const refs = output.affected_references ?? [];

  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-semibold text-slate-900 dark:text-white">
          {output.headline ?? output.workflow_name ?? output.suggested_category ?? "Financial Analysis"}
        </div>
        <div className="flex items-center gap-1.5">
          {routedAgent && <Badge variant="info">{routedAgent}</Badge>}
          {output.confidence && (
            <Badge
              variant={
                output.confidence === "high"
                  ? "success"
                  : output.confidence === "medium"
                    ? "warning"
                    : "danger"
              }
            >
              Confidence: {output.confidence}
            </Badge>
          )}
          {output.severity && (
            <Badge
              variant={
                output.severity === "critical" || output.severity === "high"
                  ? "danger"
                  : "warning"
              }
            >
              Severity: {output.severity}
            </Badge>
          )}
        </div>
      </div>

      {(output.summary ?? output.rationale) && (
        <p className="leading-relaxed text-slate-700 dark:text-slate-300">
          {output.summary ?? output.rationale}
        </p>
      )}

      {output.key_metrics && Object.keys(output.key_metrics).length > 0 && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {Object.entries(output.key_metrics).map(([k, v]) => (
            <div
              key={k}
              className="rounded-lg border border-divider bg-mist px-3 py-2 dark:border-slate-800 dark:bg-slate-950/60"
            >
              <div className="text-[11px] uppercase text-ink/60">{k.replace(/_/g, " ")}</div>
              <div className="mt-0.5 font-semibold tabular-nums text-ink dark:text-white">
                {v}
              </div>
            </div>
          ))}
        </div>
      )}

      {findings.length > 0 && (
        <div>
          <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase text-slate-500">
            <ShieldAlert className="h-3.5 w-3.5 text-amber-500" /> Key Findings & Evidence
          </div>
          <ul className="list-disc space-y-1 pl-5 text-xs text-slate-700 dark:text-slate-300">
            {findings.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {recommendations.length > 0 && (
        <div>
          <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase text-slate-500">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" /> Recommended Actions
          </div>
          <ul className="list-disc space-y-1 pl-5 text-xs text-slate-700 dark:text-slate-300">
            {recommendations.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {refs.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="inline-flex items-center gap-1 text-xs text-slate-500">
            <Link2 className="h-3 w-3" /> Citations:
          </span>
          {refs.map((ref) => (
            <Link
              key={ref}
              to={ref.startsWith("TX-") ? "/transactions" : "/payables"}
              className="rounded bg-periwinkle/25 px-2 py-0.5 text-xs font-medium text-brand hover:bg-indigo-100 dark:bg-indigo-950/60 dark:text-indigo-300"
            >
              {ref}
            </Link>
          ))}
        </div>
      )}

      {metadata && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-2 text-[11px] text-slate-500 dark:border-slate-800">
          <span className="inline-flex items-center gap-1">
            <Cpu className="h-3 w-3" /> {metadata.model} ({metadata.provider}) ·{" "}
            {metadata.latency_ms}ms · {metadata.usage.total_tokens} tokens
          </span>
          {metadata.tool_calls.length > 0 && (
            <span>
              Tools: {metadata.tool_calls.map((t) => t.tool_name).join(", ")}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

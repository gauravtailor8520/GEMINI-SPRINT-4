import React from "react";
import { AlertTriangle, ArrowUpRight, Inbox, Loader2 } from "lucide-react";
import { Link } from "react-router-dom";

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-xl border border-simplicity bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900 ${className}`}
    >
      {children}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 border-b border-simplicity pb-4 dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-cold-dark dark:text-white sm:text-2xl">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1 text-sm text-smoke dark:text-slate-400">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Badge({
  children,
  variant = "neutral",
}: {
  children: React.ReactNode;
  variant?: "neutral" | "success" | "warning" | "danger" | "info";
}) {
  const styles: Record<string, string> = {
    neutral: "bg-coconut text-cold-dark ring-1 ring-simplicity dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700",
    success: "bg-emerald-50 text-cold-dark ring-1 ring-emerald-600/30 dark:bg-emerald-950/60 dark:text-emerald-300",
    warning: "bg-mauve/30 text-wood ring-1 ring-mauve dark:bg-amber-950/60 dark:text-amber-300",
    danger: "bg-wood/15 text-wood ring-1 ring-wood/40 dark:bg-rose-950/60 dark:text-rose-300",
    info: "bg-simplicity/60 text-cold-dark ring-1 ring-simplicity dark:bg-indigo-950/60 dark:text-indigo-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ${styles[variant]}`}
    >
      {children}
    </span>
  );
}

export function StatCard({
  label,
  value,
  currency,
  period,
  helper,
  tone = "neutral",
  to,
}: {
  label: string;
  value: string;
  currency?: string;
  period?: string;
  helper?: string;
  tone?: "neutral" | "positive" | "negative" | "warning";
  to?: string;
}) {
  const toneColors: Record<string, string> = {
    neutral: "text-cold-dark dark:text-white",
    positive: "text-cold-dark dark:text-emerald-400",
    negative: "text-wood dark:text-rose-400",
    warning: "text-smoke dark:text-amber-400",
  };

  return (
    <Card className="p-4 transition hover:border-mauve dark:hover:border-slate-700">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-smoke dark:text-slate-400">
          {label}
        </span>
        {currency && <Badge variant="info">{currency}</Badge>}
      </div>
      <div className={`mt-2 text-2xl font-semibold tabular-nums ${toneColors[tone]}`}>
        {value}
      </div>
      <div className="mt-2 flex items-center justify-between border-t border-simplicity pt-2 text-xs text-smoke dark:border-slate-800 dark:text-slate-400">
        <span>{helper ?? period ?? "Verified Ledger"}</span>
        {to && (
          <Link
            to={to}
            className="inline-flex items-center gap-0.5 font-medium text-cold-dark hover:text-wood dark:text-indigo-400"
          >
            Drill down <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>
    </Card>
  );
}

export function LoadingState({ message = "Loading financial intelligence..." }: { message?: string }) {
  return (
    <div
      role="status"
      className="flex flex-col items-center justify-center rounded-xl border border-simplicity bg-white py-14 text-smoke dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400"
    >
      <Loader2 className="h-6 w-6 animate-spin text-cold-dark dark:text-indigo-400" />
      <p className="mt-3 text-sm font-medium">{message}</p>
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const message = error instanceof Error ? error.message : "Failed to load data.";
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center rounded-xl border border-wood/40 bg-mauve/20 px-6 py-10 text-center dark:border-rose-900/60 dark:bg-rose-950/30"
    >
      <AlertTriangle className="h-6 w-6 text-wood dark:text-rose-400" />
      <p className="mt-2 text-sm font-semibold text-cold-dark dark:text-rose-200">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 rounded-lg bg-cold-dark px-3.5 py-1.5 text-xs font-medium text-white hover:bg-brand-hover"
        >
          Retry Request
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-mauve bg-coconut/70 px-6 py-12 text-center dark:border-slate-700 dark:bg-slate-900/40">
      <Inbox className="h-7 w-7 text-smoke" />
      <h3 className="mt-3 text-sm font-semibold text-cold-dark dark:text-white">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-smoke dark:text-slate-400">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

"""Approved FinPilot AI financial & workflow tools backed by deterministic org-scoped SQL."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from finpilot.db.models import ApprovalRequestRecord
from finpilot.services.analytics import detect_anomalies_and_leakage, generate_metric_forecast
from finpilot.services.reconciliation import run_reconciliation_engine
from finpilot.tools.financial_engine import (
    analyze_cash_flow_metrics,
    calculate_aging_schedule,
    calculate_budget_variance,
    calculate_gst_summary,
    calculate_profitability_metrics,
    calculate_working_capital_metrics,
    compute_financial_summary,
    detect_duplicate_invoice_records,
    fetch_financial_memory,
    get_counterparty_history,
    get_invoice_by_number,
    query_transactions,
)
from finpilot.tools.registry import ApprovedTool, ToolRegistry, UserContext


class EmptyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FinancialSummaryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_date: Optional[date] = Field(default=None)
    end_date: Optional[date] = Field(default=None)


class GetTransactionsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tx_type: Optional[Literal["revenue", "expense", "asset", "liability", "tax"]] = None
    category: Optional[str] = Field(default=None, max_length=64)
    status: Optional[Literal["posted", "pending", "flagged"]] = None
    counterparty: Optional[str] = Field(default=None, max_length=128)
    limit: int = Field(default=25, ge=1, le=200)


class GetInvoiceDetailsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_number: str = Field(min_length=2, max_length=64)


class CounterpartyHistoryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    counterparty_name: str = Field(min_length=2, max_length=128)


class AgingScheduleArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction: Literal["payable", "receivable"] = "receivable"


class BudgetVarianceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    period_code: str = Field(default="2026-Q4", max_length=32)


class ForecastMetricArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric_name: Literal["revenue", "expense", "net_cash_flow"] = "revenue"
    horizon_months: int = Field(default=3, ge=1, le=24)


class GenerateFinancialReportArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report_type: Literal["executive_pnl", "balance_sheet", "cash_flow", "tax_summary"]
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class CreateApprovalRequestArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action_type: Literal[
        "vendor_payment",
        "invoice_dispute",
        "journal_adjustment",
        "tax_filing",
        "policy_exception",
    ]
    summary: str = Field(min_length=5, max_length=500)
    amount_usd: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"))


def _handle_get_financial_summary(
    db: Session, user_ctx: UserContext, args: FinancialSummaryArgs, __: str
) -> dict[str, Any]:
    return compute_financial_summary(
        db,
        organization_id=user_ctx.organization_id,
        start_date=args.start_date,
        end_date=args.end_date,
    )


def _handle_get_transactions(
    db: Session, user_ctx: UserContext, args: GetTransactionsArgs, __: str
) -> dict[str, Any]:
    rows = query_transactions(
        db,
        organization_id=user_ctx.organization_id,
        tx_type=args.tx_type,
        category=args.category,
        status=args.status,
        counterparty=args.counterparty,
        limit=args.limit,
    )
    return {"count": len(rows), "transactions": rows}


def _handle_get_invoice_details(
    db: Session, user_ctx: UserContext, args: GetInvoiceDetailsArgs, __: str
) -> dict[str, Any]:
    inv = get_invoice_by_number(
        db, args.invoice_number, organization_id=user_ctx.organization_id
    )
    if inv is None:
        return {"found": False, "invoice_number": args.invoice_number}
    return {"found": True, "invoice": inv}


def _handle_get_vendor_history(
    db: Session, user_ctx: UserContext, args: CounterpartyHistoryArgs, __: str
) -> dict[str, Any]:
    return get_counterparty_history(
        db,
        args.counterparty_name,
        direction="payable",
        organization_id=user_ctx.organization_id,
    )


def _handle_get_customer_history(
    db: Session, user_ctx: UserContext, args: CounterpartyHistoryArgs, __: str
) -> dict[str, Any]:
    return get_counterparty_history(
        db,
        args.counterparty_name,
        direction="receivable",
        organization_id=user_ctx.organization_id,
    )


def _handle_calculate_profitability(
    db: Session, user_ctx: UserContext, __: EmptyArgs, ___: str
) -> dict[str, Any]:
    return calculate_profitability_metrics(db, organization_id=user_ctx.organization_id)


def _handle_calculate_working_capital(
    db: Session, user_ctx: UserContext, __: EmptyArgs, ___: str
) -> dict[str, Any]:
    return calculate_working_capital_metrics(
        db, organization_id=user_ctx.organization_id
    )


def _handle_analyze_cash_flow(
    db: Session, user_ctx: UserContext, __: EmptyArgs, ___: str
) -> dict[str, Any]:
    return analyze_cash_flow_metrics(db, organization_id=user_ctx.organization_id)


def _handle_run_reconciliation(
    db: Session, user_ctx: UserContext, __: EmptyArgs, ___: str
) -> dict[str, Any]:
    return run_reconciliation_engine(
        db, organization_id=user_ctx.organization_id, persist_records=True
    )


def _handle_detect_duplicate_invoices(
    db: Session, user_ctx: UserContext, __: EmptyArgs, ___: str
) -> dict[str, Any]:
    return detect_duplicate_invoice_records(
        db, organization_id=user_ctx.organization_id
    )


def _handle_calculate_aging(
    db: Session, user_ctx: UserContext, args: AgingScheduleArgs, ___: str
) -> dict[str, Any]:
    return calculate_aging_schedule(
        db, organization_id=user_ctx.organization_id, direction=args.direction
    )


def _handle_budget_variance(
    db: Session, user_ctx: UserContext, args: BudgetVarianceArgs, ___: str
) -> dict[str, Any]:
    return calculate_budget_variance(
        db, organization_id=user_ctx.organization_id, period_code=args.period_code
    )


def _handle_gst_summary(
    db: Session, user_ctx: UserContext, __: EmptyArgs, ___: str
) -> dict[str, Any]:
    return calculate_gst_summary(db, organization_id=user_ctx.organization_id)


def _handle_anomalies_and_leakage(
    db: Session, user_ctx: UserContext, __: EmptyArgs, ___: str
) -> dict[str, Any]:
    return detect_anomalies_and_leakage(db, organization_id=user_ctx.organization_id)


def _handle_forecast_metric(
    db: Session, user_ctx: UserContext, args: ForecastMetricArgs, ___: str
) -> dict[str, Any]:
    return generate_metric_forecast(
        db,
        organization_id=user_ctx.organization_id,
        metric_name=args.metric_name,
        horizon_months=args.horizon_months,
        persist=False,
    )


def _handle_generate_financial_report(
    db: Session, user_ctx: UserContext, args: GenerateFinancialReportArgs, __: str
) -> dict[str, Any]:
    org_id = user_ctx.organization_id
    return {
        "report_type": args.report_type,
        "summary": compute_financial_summary(
            db, organization_id=org_id, start_date=args.start_date, end_date=args.end_date
        ),
        "profitability": calculate_profitability_metrics(db, organization_id=org_id),
        "working_capital": calculate_working_capital_metrics(db, organization_id=org_id),
        "cash_flow": analyze_cash_flow_metrics(db, organization_id=org_id),
        "gst": calculate_gst_summary(db, organization_id=org_id),
        "business_context": fetch_financial_memory(db, organization_id=org_id),
    }


def _handle_create_approval_request(
    db: Session,
    user_ctx: UserContext,
    args: CreateApprovalRequestArgs,
    agent_name: str,
) -> dict[str, Any]:
    req_id = f"APR-{uuid.uuid4().hex[:8].upper()}"
    record = ApprovalRequestRecord(
        organization_id=user_ctx.organization_id,
        request_id=req_id,
        action_type=args.action_type,
        requested_by_agent=agent_name,
        requested_by_user_id=int(user_ctx.user_id) if user_ctx.user_id.isdigit() else None,
        summary=args.summary,
        amount=args.amount_usd,
        status="pending_approval",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(record)
    db.commit()
    return {
        "request_id": req_id,
        "action_type": args.action_type,
        "amount_usd": str(args.amount_usd) if args.amount_usd is not None else None,
        "status": "pending_approval",
    }


def build_default_tool_registry() -> ToolRegistry:
    """Create and populate the canonical approved FinPilot tool registry."""
    registry = ToolRegistry()
    tools = [
        ApprovedTool(
            name="get_financial_summary",
            description="Compute verified financial totals (revenue, expenses, net profit, cash, AP/AR, taxes).",
            args_schema=FinancialSummaryArgs,
            required_permission="finance:read",
            handler=_handle_get_financial_summary,
        ),
        ApprovedTool(
            name="get_transactions",
            description="Query ledger transactions with safe parameterized org-isolated filters.",
            args_schema=GetTransactionsArgs,
            required_permission="finance:read",
            handler=_handle_get_transactions,
        ),
        ApprovedTool(
            name="get_invoice_details",
            description="Fetch exact invoice details by invoice number.",
            args_schema=GetInvoiceDetailsArgs,
            required_permission="finance:read",
            handler=_handle_get_invoice_details,
        ),
        ApprovedTool(
            name="get_vendor_history",
            description="Fetch transaction and payable invoice history for a vendor.",
            args_schema=CounterpartyHistoryArgs,
            required_permission="finance:read",
            handler=_handle_get_vendor_history,
        ),
        ApprovedTool(
            name="get_customer_history",
            description="Fetch transaction and receivable invoice history for a customer.",
            args_schema=CounterpartyHistoryArgs,
            required_permission="finance:read",
            handler=_handle_get_customer_history,
        ),
        ApprovedTool(
            name="calculate_profitability",
            description="Calculate deterministic gross margin and operating profitability metrics.",
            args_schema=EmptyArgs,
            required_permission="finance:read",
            handler=_handle_calculate_profitability,
        ),
        ApprovedTool(
            name="calculate_working_capital",
            description="Calculate working capital, current ratio, quick ratio, DSO, DPO, and Cash Conversion Cycle.",
            args_schema=EmptyArgs,
            required_permission="finance:read",
            handler=_handle_calculate_working_capital,
        ),
        ApprovedTool(
            name="analyze_cash_flow",
            description="Compute deterministic cash inflows, outflows, monthly breakdown, and runway.",
            args_schema=EmptyArgs,
            required_permission="finance:read",
            handler=_handle_analyze_cash_flow,
        ),
        ApprovedTool(
            name="run_reconciliation",
            description="Run deterministic reconciliation between ledger transactions and bank statement lines.",
            args_schema=EmptyArgs,
            required_permission="finance:reconcile",
            handler=_handle_run_reconciliation,
        ),
        ApprovedTool(
            name="detect_duplicate_invoices",
            description="Detect duplicate invoices sharing vendor and amount fingerprints.",
            args_schema=EmptyArgs,
            required_permission="finance:read",
            handler=_handle_detect_duplicate_invoices,
        ),
        ApprovedTool(
            name="calculate_aging",
            description="Compute AR or AP aging buckets (current, 1-30, 31-60, 61-90, 90+ days).",
            args_schema=AgingScheduleArgs,
            required_permission="finance:read",
            handler=_handle_calculate_aging,
        ),
        ApprovedTool(
            name="calculate_budget_variance",
            description="Compare actual category spend against allocated period budgets.",
            args_schema=BudgetVarianceArgs,
            required_permission="finance:read",
            handler=_handle_budget_variance,
        ),
        ApprovedTool(
            name="calculate_gst_summary",
            description="Compute Output GST collected, Input Tax Credit, and Net GST payable.",
            args_schema=EmptyArgs,
            required_permission="tax:read",
            handler=_handle_gst_summary,
        ),
        ApprovedTool(
            name="detect_anomalies_and_leakage",
            description="Run deterministic anomaly detection, revenue leakage, and overdue AR risk checks.",
            args_schema=EmptyArgs,
            required_permission="finance:read",
            handler=_handle_anomalies_and_leakage,
        ),
        ApprovedTool(
            name="forecast_metric",
            description="Generate deterministic statistical forecast for revenue, expense, or net cash flow.",
            args_schema=ForecastMetricArgs,
            required_permission="finance:read",
            handler=_handle_forecast_metric,
        ),
        ApprovedTool(
            name="generate_financial_report",
            description="Assemble verified deterministic data package for an executive financial report.",
            args_schema=GenerateFinancialReportArgs,
            required_permission="finance:report",
            handler=_handle_generate_financial_report,
        ),
        ApprovedTool(
            name="create_approval_request",
            description="Create a human-in-the-loop approval request for controlled financial actions.",
            args_schema=CreateApprovalRequestArgs,
            required_permission="workflow:approve_request",
            handler=_handle_create_approval_request,
        ),
    ]
    for tool in tools:
        registry.register(tool)
    return registry

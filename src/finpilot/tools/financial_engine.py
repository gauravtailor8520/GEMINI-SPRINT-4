"""Deterministic financial calculation engine (Python Decimal + validated SQLAlchemy).

Every query is strictly scoped by `organization_id` and soft-delete flags.
Gemini MUST NEVER be used as the source of truth for arithmetic or totals.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.db.models import (
    BankStatementLine,
    Budget,
    FinancialMemoryRecord,
    InvoiceRecord,
    Organization,
    TransactionRecord,
)


def _q(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _pct(num: Decimal, denom: Decimal) -> str:
    if denom == Decimal("0"):
        return "0.00"
    return _q((num / denom) * Decimal("100"))


def _org_currency(db: Session, organization_id: int) -> str:
    cur = db.scalar(
        select(Organization.default_currency).where(Organization.id == organization_id)
    )
    return cur or "USD"


def compute_financial_summary(
    db: Session,
    *,
    organization_id: int = 1,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Compute exact P&L, cash, AP/AR, and GST/tax totals scoped to an organization."""
    stmt = select(TransactionRecord).where(
        TransactionRecord.organization_id == organization_id,
        TransactionRecord.is_deleted.is_(False),
    )
    if start_date:
        stmt = stmt.where(TransactionRecord.tx_date >= start_date)
    if end_date:
        stmt = stmt.where(TransactionRecord.tx_date <= end_date)
    txs = list(db.scalars(stmt))

    revenue = sum((t.amount for t in txs if t.tx_type == "revenue"), Decimal("0.00"))
    expenses = sum((t.amount for t in txs if t.tx_type == "expense"), Decimal("0.00"))
    tax_collected = sum(
        (t.tax_amount for t in txs if t.tx_type == "revenue"), Decimal("0.00")
    )
    tax_paid = sum(
        (t.tax_amount for t in txs if t.tx_type == "expense"), Decimal("0.00")
    )
    assets_cash = sum((t.amount for t in txs if t.tx_type == "asset"), Decimal("0.00"))
    liabilities = sum(
        (t.amount for t in txs if t.tx_type == "liability"), Decimal("0.00")
    )

    invoices = list(
        db.scalars(
            select(InvoiceRecord).where(
                InvoiceRecord.organization_id == organization_id,
                InvoiceRecord.is_deleted.is_(False),
            )
        )
    )
    open_ap = sum(
        (
            inv.total_amount - inv.paid_amount
            for inv in invoices
            if inv.direction == "payable"
            and inv.status in ("open", "partial", "overdue", "disputed")
        ),
        Decimal("0.00"),
    )
    open_ar = sum(
        (
            inv.total_amount - inv.paid_amount
            for inv in invoices
            if inv.direction == "receivable"
            and inv.status in ("open", "partial", "overdue")
        ),
        Decimal("0.00"),
    )

    net_profit = revenue - expenses
    net_tax_liability = tax_collected - tax_paid
    currency = _org_currency(db, organization_id)

    return {
        "organization_id": organization_id,
        "currency": currency,
        "methodology": "Deterministic Decimal aggregation over posted org ledger transactions & open invoices.",
        "period": {
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        "transaction_count": len(txs),
        "revenue_usd": _q(revenue),
        "expenses_usd": _q(expenses),
        "net_profit_usd": _q(net_profit),
        "net_margin_pct": _pct(net_profit, revenue),
        "cash_balance_usd": _q(assets_cash),
        "short_term_debt_usd": _q(liabilities),
        "open_accounts_payable_usd": _q(open_ap),
        "open_accounts_receivable_usd": _q(open_ar),
        "tax_collected_usd": _q(tax_collected),
        "tax_paid_usd": _q(tax_paid),
        "net_tax_liability_usd": _q(net_tax_liability),
        "flagged_transactions": sum(1 for t in txs if t.status == "flagged"),
        "unreconciled_transactions": sum(
            1 for t in txs if t.tx_type in ("revenue", "expense") and not t.reconciled
        ),
        "source_records": [t.tx_ref for t in txs],
    }


def query_transactions(
    db: Session,
    *,
    organization_id: int = 1,
    tx_type: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    counterparty: Optional[str] = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Parameterized, org-isolated transaction query."""
    stmt = (
        select(TransactionRecord)
        .where(
            TransactionRecord.organization_id == organization_id,
            TransactionRecord.is_deleted.is_(False),
        )
        .order_by(TransactionRecord.tx_date.desc())
    )
    if tx_type:
        stmt = stmt.where(TransactionRecord.tx_type == tx_type)
    if category:
        stmt = stmt.where(TransactionRecord.category == category)
    if status:
        stmt = stmt.where(TransactionRecord.status == status)
    if counterparty:
        stmt = stmt.where(TransactionRecord.counterparty.ilike(f"%{counterparty}%"))
    stmt = stmt.limit(min(max(limit, 1), 200))

    rows = list(db.scalars(stmt))
    return [
        {
            "tx_ref": r.tx_ref,
            "tx_date": r.tx_date.isoformat(),
            "tx_type": r.tx_type,
            "category": r.category,
            "counterparty": r.counterparty,
            "description": r.description,
            "amount_usd": _q(r.amount),
            "tax_amount_usd": _q(r.tax_amount),
            "currency": r.currency,
            "status": r.status,
            "reconciled": r.reconciled,
            "bank_ref": r.bank_ref,
        }
        for r in rows
    ]


def get_invoice_by_number(
    db: Session, invoice_number: str, *, organization_id: int = 1
) -> Optional[dict[str, Any]]:
    inv = db.scalar(
        select(InvoiceRecord).where(
            InvoiceRecord.organization_id == organization_id,
            InvoiceRecord.invoice_number == invoice_number,
            InvoiceRecord.is_deleted.is_(False),
        )
    )
    if inv is None:
        return None
    return {
        "invoice_number": inv.invoice_number,
        "direction": inv.direction,
        "counterparty_name": inv.counterparty_name,
        "counterparty_tax_id": inv.counterparty_tax_id,
        "issue_date": inv.issue_date.isoformat(),
        "due_date": inv.due_date.isoformat(),
        "subtotal_usd": _q(inv.subtotal),
        "tax_rate_pct": _q(inv.tax_rate_pct),
        "tax_amount_usd": _q(inv.tax_amount),
        "total_amount_usd": _q(inv.total_amount),
        "paid_amount_usd": _q(inv.paid_amount),
        "currency": inv.currency,
        "status": inv.status,
    }


def get_counterparty_history(
    db: Session,
    counterparty_name: str,
    *,
    direction: str,
    organization_id: int = 1,
) -> dict[str, Any]:
    tx_rows = list(
        db.scalars(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.is_deleted.is_(False),
                TransactionRecord.counterparty.ilike(f"%{counterparty_name}%"),
            )
        )
    )
    inv_rows = list(
        db.scalars(
            select(InvoiceRecord).where(
                InvoiceRecord.organization_id == organization_id,
                InvoiceRecord.is_deleted.is_(False),
                InvoiceRecord.counterparty_name.ilike(f"%{counterparty_name}%"),
                InvoiceRecord.direction == direction,
            )
        )
    )
    total_tx = sum((t.amount for t in tx_rows), Decimal("0.00"))
    total_invoiced = sum((i.total_amount for i in inv_rows), Decimal("0.00"))
    return {
        "organization_id": organization_id,
        "counterparty": counterparty_name,
        "direction": direction,
        "total_transaction_volume_usd": _q(total_tx),
        "total_invoiced_usd": _q(total_invoiced),
        "transactions": [
            {
                "tx_ref": t.tx_ref,
                "date": t.tx_date.isoformat(),
                "type": t.tx_type,
                "amount_usd": _q(t.amount),
                "status": t.status,
            }
            for t in tx_rows
        ],
        "invoices": [
            {
                "invoice_number": i.invoice_number,
                "issue_date": i.issue_date.isoformat(),
                "due_date": i.due_date.isoformat(),
                "total_amount_usd": _q(i.total_amount),
                "status": i.status,
            }
            for i in inv_rows
        ],
    }


def calculate_profitability_metrics(
    db: Session,
    *,
    organization_id: int = 1,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Deterministic P&L profitability ratios (Gross, Operating, Net)."""
    stmt = select(TransactionRecord).where(
        TransactionRecord.organization_id == organization_id,
        TransactionRecord.is_deleted.is_(False),
    )
    if start_date:
        stmt = stmt.where(TransactionRecord.tx_date >= start_date)
    if end_date:
        stmt = stmt.where(TransactionRecord.tx_date <= end_date)
    txs = list(db.scalars(stmt))
    revenue = sum((t.amount for t in txs if t.tx_type == "revenue"), Decimal("0.00"))
    cogs = sum(
        (
            t.amount
            for t in txs
            if t.tx_type == "expense" and t.category == "cloud_infrastructure"
        ),
        Decimal("0.00"),
    )
    opex = sum(
        (
            t.amount
            for t in txs
            if t.tx_type == "expense" and t.category != "cloud_infrastructure"
        ),
        Decimal("0.00"),
    )
    gross_profit = revenue - cogs
    operating_profit = gross_profit - opex
    return {
        "organization_id": organization_id,
        "currency": _org_currency(db, organization_id),
        "methodology": "Revenue minus COGS (cloud_infrastructure) = Gross Profit; minus OpEx = Operating Profit.",
        "revenue_usd": _q(revenue),
        "cogs_usd": _q(cogs),
        "gross_profit_usd": _q(gross_profit),
        "gross_margin_pct": _pct(gross_profit, revenue),
        "operating_expenses_usd": _q(opex),
        "operating_profit_usd": _q(operating_profit),
        "operating_margin_pct": _pct(operating_profit, revenue),
    }


def calculate_working_capital_metrics(
    db: Session, *, organization_id: int = 1
) -> dict[str, Any]:
    """Deterministic Balance Sheet working capital, Current Ratio, Quick Ratio, DSO, DPO, CCC."""
    txs = list(
        db.scalars(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.is_deleted.is_(False),
            )
        )
    )
    invoices = list(
        db.scalars(
            select(InvoiceRecord).where(
                InvoiceRecord.organization_id == organization_id,
                InvoiceRecord.is_deleted.is_(False),
            )
        )
    )

    cash = sum((t.amount for t in txs if t.tx_type == "asset"), Decimal("0.00"))
    revenue = sum((t.amount for t in txs if t.tx_type == "revenue"), Decimal("0.00"))
    expenses = sum((t.amount for t in txs if t.tx_type == "expense"), Decimal("0.00"))
    ar = sum(
        (
            i.total_amount - i.paid_amount
            for i in invoices
            if i.direction == "receivable" and i.status in ("open", "partial", "overdue")
        ),
        Decimal("0.00"),
    )
    short_term_debt = sum(
        (t.amount for t in txs if t.tx_type == "liability"), Decimal("0.00")
    )
    ap = sum(
        (
            i.total_amount - i.paid_amount
            for i in invoices
            if i.direction == "payable"
            and i.status in ("open", "partial", "overdue", "disputed")
        ),
        Decimal("0.00"),
    )

    current_assets = cash + ar
    quick_assets = cash + ar  # no inventory in SaaS/service ledger
    current_liabilities = short_term_debt + ap
    working_capital = current_assets - current_liabilities

    current_ratio = (
        (current_assets / current_liabilities).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if current_liabilities > Decimal("0")
        else Decimal("0.00")
    )
    quick_ratio = (
        (quick_assets / current_liabilities).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if current_liabilities > Decimal("0")
        else Decimal("0.00")
    )

    # 90-day period convention for DSO / DPO / CCC
    period_days = Decimal("90")
    dso = (
        ((ar / revenue) * period_days).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if revenue > Decimal("0")
        else Decimal("0.0")
    )
    dpo = (
        ((ap / expenses) * period_days).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if expenses > Decimal("0")
        else Decimal("0.0")
    )
    ccc = (dso - dpo).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    return {
        "organization_id": organization_id,
        "currency": _org_currency(db, organization_id),
        "methodology": "Current Ratio = (Cash+AR)/Current Liabilities; DSO/DPO computed on 90-day window; CCC = DSO - DPO.",
        "cash_usd": _q(cash),
        "accounts_receivable_usd": _q(ar),
        "current_assets_usd": _q(current_assets),
        "accounts_payable_usd": _q(ap),
        "short_term_debt_usd": _q(short_term_debt),
        "current_liabilities_usd": _q(current_liabilities),
        "working_capital_usd": _q(working_capital),
        "current_ratio": str(current_ratio),
        "quick_ratio": str(quick_ratio),
        "dso_days": str(dso),
        "dpo_days": str(dpo),
        "cash_conversion_cycle_days": str(ccc),
    }


def calculate_aging_schedule(
    db: Session,
    *,
    organization_id: int = 1,
    direction: str = "receivable",
    as_of_date: Optional[date] = None,
) -> dict[str, Any]:
    """Deterministic AP or AR aging schedule grouped into standard day buckets."""
    ref_date = as_of_date or date(2026, 12, 18)
    invoices = list(
        db.scalars(
            select(InvoiceRecord).where(
                InvoiceRecord.organization_id == organization_id,
                InvoiceRecord.direction == direction,
                InvoiceRecord.is_deleted.is_(False),
                InvoiceRecord.status.in_(["open", "partial", "overdue", "disputed"]),
            )
        )
    )
    buckets: dict[str, Decimal] = {
        "current": Decimal("0.00"),
        "1_30_days": Decimal("0.00"),
        "31_60_days": Decimal("0.00"),
        "61_90_days": Decimal("0.00"),
        "90_plus_days": Decimal("0.00"),
    }
    items: list[dict[str, Any]] = []
    for inv in invoices:
        outstanding = inv.total_amount - inv.paid_amount
        days_past_due = (ref_date - inv.due_date).days
        if days_past_due <= 0:
            bucket = "current"
        elif days_past_due <= 30:
            bucket = "1_30_days"
        elif days_past_due <= 60:
            bucket = "31_60_days"
        elif days_past_due <= 90:
            bucket = "61_90_days"
        else:
            bucket = "90_plus_days"
        buckets[bucket] += outstanding
        items.append(
            {
                "invoice_number": inv.invoice_number,
                "counterparty": inv.counterparty_name,
                "due_date": inv.due_date.isoformat(),
                "days_past_due": max(0, days_past_due),
                "bucket": bucket,
                "outstanding_usd": _q(outstanding),
                "status": inv.status,
            }
        )

    total_outstanding = sum(buckets.values(), Decimal("0.00"))
    return {
        "organization_id": organization_id,
        "direction": direction,
        "as_of_date": ref_date.isoformat(),
        "total_outstanding_usd": _q(total_outstanding),
        "buckets_usd": {k: _q(v) for k, v in buckets.items()},
        "items": items,
    }


def calculate_budget_variance(
    db: Session, *, organization_id: int = 1, period_code: str = "2026-Q4"
) -> dict[str, Any]:
    """Deterministic budget utilization & variance analysis."""
    budgets = list(
        db.scalars(
            select(Budget).where(
                Budget.organization_id == organization_id,
                Budget.period_code == period_code,
            )
        )
    )
    txs = list(
        db.scalars(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.tx_type == "expense",
                TransactionRecord.is_deleted.is_(False),
            )
        )
    )
    actual_by_cat: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for t in txs:
        actual_by_cat[t.category] += t.amount

    rows: list[dict[str, Any]] = []
    for b in budgets:
        actual = actual_by_cat.get(b.category, Decimal("0.00"))
        variance = b.allocated_amount - actual
        rows.append(
            {
                "category": b.category,
                "allocated_usd": _q(b.allocated_amount),
                "actual_usd": _q(actual),
                "variance_usd": _q(variance),
                "utilization_pct": _pct(actual, b.allocated_amount),
                "over_budget": actual > b.allocated_amount,
            }
        )
    return {
        "organization_id": organization_id,
        "period_code": period_code,
        "currency": _org_currency(db, organization_id),
        "categories": rows,
    }


def calculate_gst_summary(
    db: Session, *, organization_id: int = 1
) -> dict[str, Any]:
    """Deterministic GST / indirect tax summary (Output GST - Input Tax Credit)."""
    txs = list(
        db.scalars(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.is_deleted.is_(False),
            )
        )
    )
    output_gst = sum(
        (t.tax_amount for t in txs if t.tx_type == "revenue"), Decimal("0.00")
    )
    input_gst_credit = sum(
        (t.tax_amount for t in txs if t.tx_type == "expense"), Decimal("0.00")
    )
    net_gst_payable = output_gst - input_gst_credit
    return {
        "organization_id": organization_id,
        "currency": _org_currency(db, organization_id),
        "methodology": "Net GST Payable = Output GST Collected on Revenue - Eligible Input Tax Credit on Expenses.",
        "output_gst_collected_usd": _q(output_gst),
        "input_gst_credit_usd": _q(input_gst_credit),
        "net_gst_payable_usd": _q(net_gst_payable),
    }


def analyze_cash_flow_metrics(
    db: Session,
    *,
    organization_id: int = 1,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    """Deterministic cash-flow, monthly burn, and runway computation."""
    stmt = select(TransactionRecord).where(
        TransactionRecord.organization_id == organization_id,
        TransactionRecord.is_deleted.is_(False),
    )
    if start_date:
        stmt = stmt.where(TransactionRecord.tx_date >= start_date)
    if end_date:
        stmt = stmt.where(TransactionRecord.tx_date <= end_date)
    txs = list(db.scalars(stmt))
    inflows = sum((t.amount for t in txs if t.tx_type == "revenue"), Decimal("0.00"))
    outflows = sum((t.amount for t in txs if t.tx_type == "expense"), Decimal("0.00"))
    cash_reserve = sum((t.amount for t in txs if t.tx_type == "asset"), Decimal("0.00"))

    monthly_inflow: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    monthly_outflow: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for t in txs:
        ym = t.tx_date.strftime("%Y-%m")
        if t.tx_type == "revenue":
            monthly_inflow[ym] += t.amount
        elif t.tx_type == "expense":
            monthly_outflow[ym] += t.amount

    months = sorted(set(monthly_inflow.keys()) | set(monthly_outflow.keys()))
    month_count = max(len(months), 1)
    avg_monthly_burn = outflows / Decimal(month_count)
    runway_months = (
        (cash_reserve / avg_monthly_burn).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        if avg_monthly_burn > Decimal("0")
        else Decimal("999.0")
    )

    breakdown = [
        {
            "month": m,
            "inflow_usd": _q(monthly_inflow[m]),
            "outflow_usd": _q(monthly_outflow[m]),
            "net_usd": _q(monthly_inflow[m] - monthly_outflow[m]),
        }
        for m in months
    ]

    return {
        "organization_id": organization_id,
        "currency": _org_currency(db, organization_id),
        "total_inflows_usd": _q(inflows),
        "total_outflows_usd": _q(outflows),
        "net_cash_flow_usd": _q(inflows - outflows),
        "cash_reserve_usd": _q(cash_reserve),
        "avg_monthly_outflow_usd": _q(avg_monthly_burn),
        "estimated_gross_runway_months": str(runway_months),
        "monthly_breakdown": breakdown,
    }


def run_bank_reconciliation(
    db: Session, *, organization_id: int = 1
) -> dict[str, Any]:
    """Deterministic reconciliation summary between ledger transactions and bank lines."""
    txs = list(
        db.scalars(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.is_deleted.is_(False),
                TransactionRecord.tx_type.in_(["revenue", "expense"]),
            )
        )
    )
    bank_lines = list(
        db.scalars(
            select(BankStatementLine).where(
                BankStatementLine.organization_id == organization_id
            )
        )
    )
    bank_by_ref = {b.bank_ref: b for b in bank_lines}

    matched: list[dict[str, Any]] = []
    discrepancies: list[dict[str, Any]] = []
    unmatched_ledger: list[dict[str, Any]] = []
    matched_bank_refs: set[str] = set()

    for tx in txs:
        if tx.bank_ref and tx.bank_ref in bank_by_ref:
            bline = bank_by_ref[tx.bank_ref]
            matched_bank_refs.add(bline.bank_ref)
            expected_bank_amt = tx.amount if tx.tx_type == "revenue" else -tx.amount
            if bline.amount == expected_bank_amt:
                matched.append(
                    {
                        "tx_ref": tx.tx_ref,
                        "bank_ref": bline.bank_ref,
                        "amount_usd": _q(tx.amount),
                    }
                )
            else:
                discrepancies.append(
                    {
                        "tx_ref": tx.tx_ref,
                        "bank_ref": bline.bank_ref,
                        "ledger_amount_usd": _q(expected_bank_amt),
                        "bank_amount_usd": _q(bline.amount),
                        "variance_usd": _q(expected_bank_amt - bline.amount),
                    }
                )
        else:
            unmatched_ledger.append(
                {
                    "tx_ref": tx.tx_ref,
                    "counterparty": tx.counterparty,
                    "tx_type": tx.tx_type,
                    "amount_usd": _q(tx.amount),
                    "tx_date": tx.tx_date.isoformat(),
                }
            )

    unmatched_bank = [
        {
            "bank_ref": b.bank_ref,
            "counterparty": b.counterparty,
            "amount_usd": _q(b.amount),
            "posted_date": b.posted_date.isoformat(),
            "memo": b.memo,
        }
        for b in bank_lines
        if b.bank_ref not in matched_bank_refs
    ]

    return {
        "organization_id": organization_id,
        "matched_count": len(matched),
        "discrepancy_count": len(discrepancies),
        "unmatched_ledger_count": len(unmatched_ledger),
        "unmatched_bank_count": len(unmatched_bank),
        "matched": matched,
        "discrepancies": discrepancies,
        "unmatched_ledger": unmatched_ledger,
        "unmatched_bank": unmatched_bank,
    }


def detect_duplicate_invoice_records(
    db: Session, *, organization_id: int = 1
) -> dict[str, Any]:
    """Deterministically detect duplicate invoices sharing counterparty + amount fingerprint."""
    invoices = list(
        db.scalars(
            select(InvoiceRecord)
            .where(
                InvoiceRecord.organization_id == organization_id,
                InvoiceRecord.is_deleted.is_(False),
            )
            .order_by(InvoiceRecord.issue_date)
        )
    )
    groups: dict[str, list[InvoiceRecord]] = defaultdict(list)
    for inv in invoices:
        groups[inv.fingerprint].append(inv)

    duplicates: list[dict[str, Any]] = []
    for fp, items in groups.items():
        if len(items) > 1:
            duplicates.append(
                {
                    "fingerprint": fp,
                    "counterparty": items[0].counterparty_name,
                    "total_amount_usd": _q(items[0].total_amount),
                    "count": len(items),
                    "invoice_numbers": [i.invoice_number for i in items],
                    "statuses": [i.status for i in items],
                }
            )
    return {
        "organization_id": organization_id,
        "duplicate_groups_found": len(duplicates),
        "duplicates": duplicates,
    }


def fetch_financial_memory(
    db: Session, *, organization_id: int = 1, topic: Optional[str] = None
) -> list[dict[str, str]]:
    """Retrieve stored business policies and financial memory scoped to an organization."""
    stmt = select(FinancialMemoryRecord).where(
        FinancialMemoryRecord.organization_id == organization_id
    )
    if topic:
        stmt = stmt.where(FinancialMemoryRecord.topic == topic)
    rows = list(db.scalars(stmt))
    return [
        {"key": r.memory_key, "topic": r.topic, "content": r.content} for r in rows
    ]

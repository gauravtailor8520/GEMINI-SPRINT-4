"""Reusable Bank Reconciliation Engine supporting exact, tolerance, fuzzy, and partial matching."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.db.models import BankStatementLine, InvoiceRecord, ReconciliationRecord, TransactionRecord


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def run_reconciliation_engine(
    db: Session,
    *,
    organization_id: int,
    amount_tolerance: Decimal = Decimal("5.00"),
    date_tolerance_days: int = 5,
    persist_records: bool = True,
) -> dict[str, Any]:
    """Match bank statement lines against ledger transactions & invoices deterministically."""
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
    open_invoices = list(
        db.scalars(
            select(InvoiceRecord).where(
                InvoiceRecord.organization_id == organization_id,
                InvoiceRecord.is_deleted.is_(False),
            )
        )
    )

    matched_tx_refs: set[str] = set()
    matched_bank_refs: set[str] = set()
    records_to_persist: list[ReconciliationRecord] = []
    results: list[dict[str, Any]] = []

    tx_by_bank_ref = {t.bank_ref: t for t in txs if t.bank_ref}

    for bline in bank_lines:
        # 1. Exact bank_ref match
        tx = tx_by_bank_ref.get(bline.bank_ref)
        if tx is not None:
            matched_tx_refs.add(tx.tx_ref)
            matched_bank_refs.add(bline.bank_ref)
            expected = tx.amount if tx.tx_type == "revenue" else -tx.amount
            variance = expected - bline.amount
            is_exact = variance == Decimal("0.00")
            status = "matched" if is_exact else "discrepancy"
            confidence = Decimal("100.00") if is_exact else Decimal("75.00")
            rec = ReconciliationRecord(
                organization_id=organization_id,
                bank_transaction_id=bline.id,
                tx_ref=tx.tx_ref,
                bank_ref=bline.bank_ref,
                match_status=status,
                match_confidence=confidence,
                methodology="exact_reference_match",
                variance_amount=variance,
                unmatched_reason=None if is_exact else "Amount variance against bank feed",
                review_status="approved" if is_exact else "pending_review",
            )
            records_to_persist.append(rec)
            results.append(
                {
                    "bank_ref": bline.bank_ref,
                    "tx_ref": tx.tx_ref,
                    "match_status": status,
                    "confidence": str(confidence),
                    "methodology": "exact_reference_match",
                    "variance_usd": str(variance),
                }
            )
            continue

        # 2. Fuzzy vendor + date tolerance + amount/partial match against unmatched txs
        best_tx: Optional[TransactionRecord] = None
        best_score = 0.0
        for candidate in txs:
            if candidate.tx_ref in matched_tx_refs:
                continue
            expected = (
                candidate.amount if candidate.tx_type == "revenue" else -candidate.amount
            )
            date_diff = abs((bline.posted_date - candidate.tx_date).days)
            amt_diff = abs(expected - bline.amount)
            name_sim = _similarity(bline.counterparty, candidate.counterparty)
            if date_diff <= date_tolerance_days and name_sim >= 0.70:
                score = name_sim * (1.0 if amt_diff <= amount_tolerance else 0.85)
                if score > best_score:
                    best_score = score
                    best_tx = candidate

        if best_tx is not None:
            matched_tx_refs.add(best_tx.tx_ref)
            matched_bank_refs.add(bline.bank_ref)
            expected = (
                best_tx.amount if best_tx.tx_type == "revenue" else -best_tx.amount
            )
            variance = expected - bline.amount
            is_within_tol = abs(variance) <= amount_tolerance
            is_partial = abs(bline.amount) < abs(expected) and abs(variance) > amount_tolerance
            status = (
                "matched"
                if is_within_tol
                else ("partial_match" if is_partial else "discrepancy")
            )
            conf = Decimal(str(round(best_score * 100, 2)))
            inv_match = next(
                (
                    i
                    for i in open_invoices
                    if _similarity(i.counterparty_name, bline.counterparty) >= 0.75
                ),
                None,
            )
            rec = ReconciliationRecord(
                organization_id=organization_id,
                bank_transaction_id=bline.id,
                invoice_id=inv_match.id if inv_match else None,
                tx_ref=best_tx.tx_ref,
                bank_ref=bline.bank_ref,
                match_status=status,
                match_confidence=conf,
                methodology="fuzzy_vendor_date_tolerance_match",
                variance_amount=variance,
                unmatched_reason=(
                    None
                    if is_within_tol
                    else f"Bank short-pay/fee variance of {variance} vs ledger {best_tx.tx_ref}"
                ),
                review_status="pending_review",
            )
            records_to_persist.append(rec)
            results.append(
                {
                    "bank_ref": bline.bank_ref,
                    "tx_ref": best_tx.tx_ref,
                    "match_status": status,
                    "confidence": str(conf),
                    "methodology": "fuzzy_vendor_date_tolerance_match",
                    "variance_usd": str(variance),
                }
            )
        else:
            rec = ReconciliationRecord(
                organization_id=organization_id,
                bank_transaction_id=bline.id,
                bank_ref=bline.bank_ref,
                match_status="unmatched_bank",
                match_confidence=Decimal("0.00"),
                methodology="unmatched",
                unmatched_reason="No matching ledger transaction within tolerance",
                review_status="pending_review",
            )
            records_to_persist.append(rec)

    for tx in txs:
        if tx.tx_ref not in matched_tx_refs:
            records_to_persist.append(
                ReconciliationRecord(
                    organization_id=organization_id,
                    tx_ref=tx.tx_ref,
                    match_status="unmatched_ledger",
                    match_confidence=Decimal("0.00"),
                    methodology="unmatched",
                    unmatched_reason="No corresponding bank statement line",
                    review_status="pending_review",
                )
            )

    if persist_records and records_to_persist:
        db.add_all(records_to_persist)
        db.commit()

    return {
        "organization_id": organization_id,
        "total_processed": len(records_to_persist),
        "matched": sum(1 for r in records_to_persist if r.match_status == "matched"),
        "partial_matches": sum(
            1 for r in records_to_persist if r.match_status == "partial_match"
        ),
        "discrepancies": sum(
            1 for r in records_to_persist if r.match_status == "discrepancy"
        ),
        "unmatched_bank": sum(
            1 for r in records_to_persist if r.match_status == "unmatched_bank"
        ),
        "unmatched_ledger": sum(
            1 for r in records_to_persist if r.match_status == "unmatched_ledger"
        ),
        "matches": results,
    }

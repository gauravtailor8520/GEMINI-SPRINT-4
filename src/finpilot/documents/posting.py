"""Deterministic posting service converting verified extracted documents into ledger/invoice/bank records."""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.db.models import (
    BankStatementLine,
    Customer,
    DocumentRecord,
    InvoiceRecord,
    TransactionRecord,
    Vendor,
)


def _parse_decimal(val: Any, default: Decimal = Decimal("0.00")) -> Decimal:
    if val is None or val == "":
        return default
    cleaned = re.sub(r"[^0-9.\-]", "", str(val))
    if not cleaned or cleaned in ("-", "."):
        return default
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return default


def _parse_date(val: Any, fallback: date) -> date:
    if not val:
        return fallback
    raw = str(val).strip()[:10]
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return fallback


def post_verified_document(
    db: Session,
    *,
    doc: DocumentRecord,
    organization_id: int,
    direction: Optional[str] = None,
    category: Optional[str] = None,
    corrected_fields: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Deterministically persist verified document fields into Invoices, Transactions, or Bank Lines.

    Idempotent: if `doc.linked_transaction_id` is already set, skips duplicate ledger creation.
    """
    extracted: dict[str, Any] = json.loads(doc.extracted_json or "{}")
    if corrected_fields:
        extracted.update({k: v for k, v in corrected_fields.items() if v is not None})
        doc.extracted_json = json.dumps(extracted)

    if doc.linked_transaction_id is not None:
        return {
            "posted": False,
            "already_linked": True,
            "linked_transaction_id": doc.linked_transaction_id,
        }

    today = date(2026, 12, 18)
    issue_dt = _parse_date(extracted.get("issue_date"), today)
    due_dt = _parse_date(extracted.get("due_date"), issue_dt + timedelta(days=30))

    total = _parse_decimal(extracted.get("total_amount"))
    subtotal = _parse_decimal(extracted.get("subtotal"))
    tax_amt = _parse_decimal(extracted.get("tax_amount"))
    if total == Decimal("0.00") and subtotal > Decimal("0.00"):
        total = subtotal + tax_amt
    if subtotal == Decimal("0.00") and total > Decimal("0.00"):
        subtotal = max(Decimal("0.00"), total - tax_amt)

    currency = str(extracted.get("currency") or "USD").upper()[:8]
    doc_type = str(extracted.get("document_type") or doc.document_type).lower()
    vendor_name = str(extracted.get("vendor_or_issuer") or "").strip()
    customer_name = str(extracted.get("customer_name") or "").strip()
    counterparty = vendor_name or customer_name or f"Document {doc.document_id}"
    doc_num = str(extracted.get("document_number") or doc.document_id).strip()[:64]
    tax_id = extracted.get("gstin_or_tax_id")
    tax_rate = _parse_decimal(extracted.get("tax_rate_pct"))

    # Bank Statement posting -> BankStatementLine records
    if doc_type == "bank_statement":
        lines_created: list[str] = []
        raw_items = extracted.get("line_items") or []
        if isinstance(raw_items, list) and len(raw_items) > 0:
            for idx, item in enumerate(raw_items):
                if not isinstance(item, dict):
                    continue
                amt = _parse_decimal(
                    item.get("amount") or item.get("total") or item.get("line_total")
                )
                if amt == Decimal("0.00"):
                    continue
                bref = f"BNK-{doc.document_id[-6:]}-{idx + 1}"
                db.add(
                    BankStatementLine(
                        organization_id=organization_id,
                        bank_ref=bref,
                        posted_date=_parse_date(item.get("date"), issue_dt),
                        counterparty=str(
                            item.get("counterparty") or item.get("description") or counterparty
                        )[:128],
                        amount=amt,
                        currency=currency,
                        memo=str(item.get("description") or doc.filename)[:256],
                    )
                )
                lines_created.append(bref)
        elif total != Decimal("0.00"):
            bref = f"BNK-{doc.document_id[-6:]}-1"
            db.add(
                BankStatementLine(
                    organization_id=organization_id,
                    bank_ref=bref,
                    posted_date=issue_dt,
                    counterparty=counterparty[:128],
                    amount=total,
                    currency=currency,
                    memo=f"Statement {doc.filename}"[:256],
                )
            )
            lines_created.append(bref)

        db.commit()
        return {
            "posted": len(lines_created) > 0,
            "bank_lines_created": lines_created,
        }

    # Determine direction: receivable if customer_name set without vendor_or_issuer, else payable
    resolved_dir = direction or (
        "receivable"
        if (customer_name and not vendor_name) or doc_type == "credit_note"
        else "payable"
    )
    tx_type = "revenue" if resolved_dir == "receivable" else "expense"
    resolved_cat = category or (
        "saas_subscription" if tx_type == "revenue" else "vendor_services"
    )

    if total <= Decimal("0.00"):
        return {
            "posted": False,
            "reason": "Verified document has zero total_amount; no ledger transaction posted.",
        }

    vendor_id: Optional[int] = None
    customer_id: Optional[int] = None
    if resolved_dir == "payable":
        vendor = db.scalar(
            select(Vendor).where(
                Vendor.organization_id == organization_id,
                Vendor.name == counterparty,
            )
        )
        if vendor is None:
            vendor = Vendor(
                organization_id=organization_id,
                name=counterparty[:128],
                tax_id=str(tax_id)[:64] if tax_id else None,
            )
            db.add(vendor)
            db.flush()
        vendor_id = vendor.id
    else:
        customer = db.scalar(
            select(Customer).where(
                Customer.organization_id == organization_id,
                Customer.name == counterparty,
            )
        )
        if customer is None:
            customer = Customer(
                organization_id=organization_id,
                name=counterparty[:128],
                tax_id=str(tax_id)[:64] if tax_id else None,
            )
            db.add(customer)
            db.flush()
        customer_id = customer.id

    fp = f"{re.sub(r'[^a-z0-9]+', '_', counterparty.lower()).strip('_')}|{total:.2f}"
    inv = InvoiceRecord(
        organization_id=organization_id,
        vendor_id=vendor_id,
        customer_id=customer_id,
        source_document_id=doc.id,
        invoice_number=doc_num,
        direction=resolved_dir,
        counterparty_name=counterparty[:128],
        counterparty_tax_id=str(tax_id)[:64] if tax_id else None,
        issue_date=issue_dt,
        due_date=due_dt,
        subtotal=subtotal,
        tax_rate_pct=tax_rate,
        tax_amount=tax_amt,
        total_amount=total,
        currency=currency,
        status="open",
        fingerprint=fp,
    )
    db.add(inv)
    db.flush()

    tx_ref = f"TX-DOC-{uuid.uuid4().hex[:6].upper()}"
    tx = TransactionRecord(
        organization_id=organization_id,
        invoice_id=inv.id,
        source_document_id=doc.id,
        tx_ref=tx_ref,
        tx_date=issue_dt,
        tx_type=tx_type,
        category=resolved_cat,
        counterparty=counterparty[:128],
        description=str(extracted.get("summary") or f"Verified {doc_type}: {doc_num}")[:256],
        amount=total,
        tax_amount=tax_amt,
        currency=currency,
        status="posted",
        reconciled=False,
    )
    db.add(tx)
    db.flush()

    doc.linked_transaction_id = tx.id
    db.commit()
    return {
        "posted": True,
        "tx_ref": tx.tx_ref,
        "linked_transaction_id": tx.id,
        "invoice_number": inv.invoice_number,
        "direction": resolved_dir,
        "total_amount": f"{total:.2f}",
        "currency": currency,
    }

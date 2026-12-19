"""Unified AI Financial Investigation Engine."""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.ai.client import GeminiService, get_gemini_service
from finpilot.ai.models import TaskComplexity, ThinkingLevel
from finpilot.db.models import (
    ApprovalRequestRecord,
    BankStatementLine,
    DocumentRecord,
    Investigation,
    InvoiceRecord,
    ReconciliationRecord,
    TransactionRecord,
)
from finpilot.security.auth import record_audit_log


class InvestigationFindings(BaseModel):
    """Structured output returned by the Unified Investigation Engine."""

    investigation_summary: str
    identified_discrepancies: list[str] = Field(default_factory=list)
    potential_risk: str
    supporting_records: list[str] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(default_factory=list)
    confidence: str = "high"
    limitations: str = ""


class InvestigationService:
    """Gathers authorized transaction evidence and runs Gemini investigation analysis."""

    def __init__(self, gemini_service: Optional[GeminiService] = None) -> None:
        self.gemini_service = gemini_service or get_gemini_service()

    def gather_evidence(
        self,
        db: Session,
        *,
        organization_id: int,
        transaction_ref: str,
    ) -> dict[str, Any]:
        tx = db.scalar(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == organization_id,
                TransactionRecord.tx_ref == transaction_ref,
                TransactionRecord.is_deleted.is_(False),
            )
        )
        if tx is None:
            raise ValueError(
                f"Transaction '{transaction_ref}' not found for organization {organization_id}."
            )

        invoices = list(
            db.scalars(
                select(InvoiceRecord).where(
                    InvoiceRecord.organization_id == organization_id,
                    InvoiceRecord.counterparty_name == tx.counterparty,
                    InvoiceRecord.is_deleted.is_(False),
                )
            )
        )
        similar_txs = list(
            db.scalars(
                select(TransactionRecord)
                .where(
                    TransactionRecord.organization_id == organization_id,
                    TransactionRecord.counterparty == tx.counterparty,
                    TransactionRecord.tx_ref != tx.tx_ref,
                )
                .limit(10)
            )
        )
        bank_matches = list(
            db.scalars(
                select(BankStatementLine).where(
                    BankStatementLine.organization_id == organization_id,
                    BankStatementLine.counterparty == tx.counterparty,
                )
            )
        )
        rec_exceptions = list(
            db.scalars(
                select(ReconciliationRecord).where(
                    ReconciliationRecord.organization_id == organization_id,
                    ReconciliationRecord.tx_ref == tx.tx_ref,
                )
            )
        )
        docs = list(
            db.scalars(
                select(DocumentRecord).where(
                    DocumentRecord.organization_id == organization_id,
                    DocumentRecord.linked_transaction_id == tx.id,
                    DocumentRecord.is_deleted.is_(False),
                )
            )
        )
        approvals = list(
            db.scalars(
                select(ApprovalRequestRecord)
                .where(ApprovalRequestRecord.organization_id == organization_id)
                .limit(10)
            )
        )

        return {
            "transaction": {
                "tx_ref": tx.tx_ref,
                "tx_date": tx.tx_date.isoformat(),
                "tx_type": tx.tx_type,
                "category": tx.category,
                "counterparty": tx.counterparty,
                "description": tx.description,
                "amount_usd": str(tx.amount),
                "tax_amount_usd": str(tx.tax_amount),
                "status": tx.status,
                "reconciled": tx.reconciled,
                "bank_ref": tx.bank_ref,
            },
            "counterparty_invoices": [
                {
                    "invoice_number": i.invoice_number,
                    "total_amount_usd": str(i.total_amount),
                    "status": i.status,
                    "fingerprint": i.fingerprint,
                }
                for i in invoices
            ],
            "similar_transactions": [
                {
                    "tx_ref": s.tx_ref,
                    "date": s.tx_date.isoformat(),
                    "amount_usd": str(s.amount),
                    "status": s.status,
                }
                for s in similar_txs
            ],
            "bank_statement_lines": [
                {
                    "bank_ref": b.bank_ref,
                    "amount_usd": str(b.amount),
                    "posted_date": b.posted_date.isoformat(),
                    "memo": b.memo,
                }
                for b in bank_matches
            ],
            "reconciliation_records": [
                {
                    "match_status": r.match_status,
                    "variance_amount": str(r.variance_amount),
                    "reason": r.unmatched_reason,
                }
                for r in rec_exceptions
            ],
            "linked_documents": [d.document_id for d in docs],
            "recent_approvals": [
                {"request_id": a.request_id, "status": a.status, "summary": a.summary}
                for a in approvals
            ],
        }

    def investigate_transaction(
        self,
        db: Session,
        *,
        organization_id: int,
        user_id: Optional[int],
        transaction_ref: str,
        create_case: bool = True,
    ) -> dict[str, Any]:
        evidence = self.gather_evidence(
            db, organization_id=organization_id, transaction_ref=transaction_ref
        )
        res = self.gemini_service.generate_structured(
            prompt=(
                "Investigate the following verified transaction evidence bundle. "
                "Cite exact references and never invent numbers.\n\n"
                + json.dumps(evidence, indent=2)
            ),
            response_schema=InvestigationFindings,
            agent_name="transaction_investigator",
            system_instruction=(
                "You are the FinPilot Financial Investigation Engine. Identify discrepancies, "
                "duplicate invoice indicators, bank variances, and recommended next steps."
            ),
            task_complexity=TaskComplexity.COMPLEX_REASONING,
            thinking_level=ThinkingLevel.HIGH,
        )

        case_id: Optional[str] = None
        if create_case:
            case_id = f"INV-{uuid.uuid4().hex[:8].upper()}"
            severity = "high" if res.data.identified_discrepancies else "low"
            db.add(
                Investigation(
                    organization_id=organization_id,
                    case_id=case_id,
                    transaction_ref=transaction_ref,
                    opened_by_user_id=user_id,
                    severity=severity,
                    summary=res.data.investigation_summary,
                    evidence_json=json.dumps(evidence),
                    findings_json=res.data.model_dump_json(),
                    status="open",
                )
            )
            db.commit()
            record_audit_log(
                db,
                organization_id=organization_id,
                user_id=user_id,
                action="investigation.created",
                resource_type="investigation",
                resource_id=case_id,
                details={"transaction_ref": transaction_ref},
            )

        return {
            "case_id": case_id,
            "transaction_ref": transaction_ref,
            "evidence": evidence,
            "findings": res.data.model_dump(mode="json"),
            "ai_metadata": res.metadata.model_dump(mode="json"),
        }

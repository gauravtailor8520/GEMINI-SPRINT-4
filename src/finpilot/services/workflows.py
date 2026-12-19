"""Reusable Workflow Automation Engine: Trigger -> Condition -> Agent -> Approval -> Action -> Audit."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.agents.orchestrator import FinPilotBrain
from finpilot.db.models import ApprovalRequestRecord, Workflow, WorkflowExecution
from finpilot.security.auth import record_audit_log
from finpilot.tools.registry import UserContext


class WorkflowEngine:
    """Executes stateful workflows with idempotency, human approvals, and audit trails."""

    def __init__(self, brain: FinPilotBrain) -> None:
        self.brain = brain

    def execute_workflow(
        self,
        db: Session,
        *,
        organization_id: int,
        user_ctx: UserContext,
        workflow_id: int,
        query: str,
        idempotency_key: Optional[str] = None,
    ) -> dict[str, Any]:
        if idempotency_key:
            existing = db.scalar(
                select(WorkflowExecution).where(
                    WorkflowExecution.organization_id == organization_id,
                    WorkflowExecution.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                return {
                    "execution_id": existing.execution_id,
                    "status": existing.status,
                    "idempotent_replay": True,
                    "approval_id": existing.approval_id,
                    "result": json.loads(existing.result_json),
                }

        wf = db.scalar(
            select(Workflow).where(
                Workflow.id == workflow_id,
                Workflow.organization_id == organization_id,
                Workflow.is_active.is_(True),
            )
        )
        if wf is None:
            raise ValueError(
                f"Active workflow {workflow_id} not found for organization {organization_id}."
            )

        exec_id = f"WFX-{uuid.uuid4().hex[:8].upper()}"
        exec_row = WorkflowExecution(
            organization_id=organization_id,
            workflow_id=wf.id,
            execution_id=exec_id,
            idempotency_key=idempotency_key,
            status="running",
        )
        db.add(exec_row)
        db.commit()

        try:
            _, agent_result = self.brain.ask_copilot(
                query=query,
                db=db,
                user_ctx=user_ctx,
                agent_id=wf.agent_id,
            )
            out_dict = (
                agent_result.output.model_dump(mode="json")
                if hasattr(agent_result.output, "model_dump")
                else {"text": str(agent_result.output)}
            )

            approval_id: Optional[str] = None
            final_status = "completed"
            if wf.requires_approval:
                approval_id = f"APR-{uuid.uuid4().hex[:8].upper()}"
                db.add(
                    ApprovalRequestRecord(
                        organization_id=organization_id,
                        request_id=approval_id,
                        action_type="policy_exception",
                        requested_by_agent=wf.agent_id,
                        requested_by_user_id=(
                            int(user_ctx.user_id) if user_ctx.user_id.isdigit() else None
                        ),
                        summary=f"Workflow '{wf.name}' ({exec_id}) awaiting human sign-off.",
                        amount=Decimal("0.00"),
                        status="pending_approval",
                        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                    )
                )
                final_status = "awaiting_approval"

            exec_row.status = final_status
            exec_row.approval_id = approval_id
            exec_row.result_json = json.dumps(out_dict, default=str)
            db.commit()

            record_audit_log(
                db,
                organization_id=organization_id,
                user_id=int(user_ctx.user_id) if user_ctx.user_id.isdigit() else None,
                action="workflow.executed",
                resource_type="workflow_execution",
                resource_id=exec_id,
                details={"workflow_id": wf.id, "status": final_status, "approval_id": approval_id},
            )
            return {
                "execution_id": exec_id,
                "workflow_name": wf.name,
                "status": final_status,
                "idempotent_replay": False,
                "approval_id": approval_id,
                "result": out_dict,
            }
        except Exception as exc:
            exec_row.status = "failed"
            exec_row.error_message = str(exc)[:500]
            db.commit()
            raise

    @staticmethod
    def decide_approval(
        db: Session,
        *,
        organization_id: int,
        user_id: int,
        approval_id: str,
        approve: bool,
        note: str = "",
    ) -> dict[str, Any]:
        rec = db.scalar(
            select(ApprovalRequestRecord).where(
                ApprovalRequestRecord.organization_id == organization_id,
                ApprovalRequestRecord.request_id == approval_id,
            )
        )
        if rec is None:
            raise ValueError(f"Approval '{approval_id}' not found.")
        if rec.status != "pending_approval":
            raise ValueError(f"Approval '{approval_id}' is already '{rec.status}'.")
        if rec.expires_at:
            exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > exp:
                rec.status = "expired"
                db.commit()
                raise ValueError(f"Approval '{approval_id}' has expired.")

        rec.status = "approved" if approve else "rejected"
        rec.decided_by_user_id = user_id
        rec.decision_note = note[:256]

        # Sync associated workflow execution if present
        wfx = db.scalar(
            select(WorkflowExecution).where(
                WorkflowExecution.organization_id == organization_id,
                WorkflowExecution.approval_id == approval_id,
            )
        )
        if wfx is not None:
            wfx.status = "completed" if approve else "cancelled"

        db.commit()
        record_audit_log(
            db,
            organization_id=organization_id,
            user_id=user_id,
            action=f"approval.{rec.status}",
            resource_type="approval",
            resource_id=approval_id,
            details={"note": note},
        )
        return {
            "request_id": rec.request_id,
            "status": rec.status,
            "decision_note": rec.decision_note,
        }

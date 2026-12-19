"""Versioned /api/v1 REST API router with server-side JWT Auth, RBAC, and Org Isolation."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from finpilot.agents.orchestrator import FinPilotBrain
from finpilot.ai.client import GeminiService, GeminiServiceError
from finpilot.db.database import get_db
from finpilot.db.models import (
    AIConversation,
    AgentExecution,
    Alert,
    ApprovalRequestRecord,
    AuditLog,
    Budget,
    Customer,
    DocumentRecord,
    FinancialStatement,
    Investigation,
    InvoiceRecord,
    Organization,
    PurchaseOrder,
    ReconciliationRecord,
    Role,
    TransactionRecord,
    User,
    Vendor,
    Workflow,
    WorkflowExecution,
)
from finpilot.documents.posting import post_verified_document
from finpilot.documents.processor import DocumentProcessor, build_document_preview_payload
from finpilot.security.auth import (
    AuthenticatedPrincipal,
    PromptInjectionError,
    create_access_token,
    get_current_principal,
    hash_password,
    record_audit_log,
    require_permission,
    sanitize_user_prompt,
    verify_password,
)
from finpilot.services.analytics import detect_anomalies_and_leakage, generate_metric_forecast
from finpilot.services.financial_sql import FinancialSQLService, SQLValidationError
from finpilot.services.investigation import InvestigationService
from finpilot.services.reconciliation import run_reconciliation_engine
from finpilot.services.workflows import WorkflowEngine
from finpilot.tools.financial_engine import (
    analyze_cash_flow_metrics,
    calculate_aging_schedule,
    calculate_budget_variance,
    calculate_gst_summary,
    calculate_profitability_metrics,
    calculate_working_capital_metrics,
    compute_financial_summary,
    detect_duplicate_invoice_records,
    query_transactions,
)


# --- Pydantic Request Schemas ---


class RegisterRequest(BaseModel):
    email: str = Field(min_length=4, max_length=160)
    full_name: str = Field(min_length=2, max_length=128)
    password: str = Field(min_length=8, max_length=128)
    organization_name: str = Field(min_length=2, max_length=160)
    currency: str = Field(default="USD", min_length=3, max_length=8)


class LoginRequest(BaseModel):
    email: str
    password: str


class ChatRequest(BaseModel):
    query: str = Field(min_length=2, max_length=4000)
    agent_id: Optional[str] = None
    conversation_id: Optional[str] = None


class InvestigateRequest(BaseModel):
    transaction_ref: str = Field(min_length=2, max_length=64)
    create_case: bool = True


class ExplainMetricRequest(BaseModel):
    metric_name: Literal[
        "net_profit",
        "working_capital",
        "cash_flow",
        "gst_summary",
        "budget_variance",
    ]


class SQLQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    max_rows: int = Field(default=25, ge=1, le=100)


class AgentExecuteRequest(BaseModel):
    payload: dict[str, Any]


class DocumentVerifyRequest(BaseModel):
    approved: bool = True
    linked_transaction_id: Optional[int] = None
    direction: Optional[Literal["payable", "receivable"]] = None
    category: Optional[str] = Field(default=None, max_length=64)
    corrected_fields: Optional[dict[str, Any]] = None


class ReportGenerateRequest(BaseModel):
    report_type: Literal["executive_pnl", "balance_sheet", "cash_flow", "tax_summary"]
    period_code: str = Field(default="2026-Q4", max_length=32)


class WorkflowExecuteRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    idempotency_key: Optional[str] = Field(default=None, max_length=96)


class ApprovalDecisionRequest(BaseModel):
    note: str = Field(default="", max_length=256)


class BudgetCreateRequest(BaseModel):
    period_code: str = Field(default="2026-Q4", min_length=2, max_length=32)
    category: str = Field(min_length=2, max_length=64)
    allocated_amount: Decimal = Field(gt=Decimal("0.00"))


class ScenarioSimulateRequest(BaseModel):
    revenue_change_pct: float = Field(default=0.0, ge=-100.0, le=500.0)
    expense_change_pct: float = Field(default=0.0, ge=-100.0, le=500.0)
    hiring_cost_monthly_usd: float = Field(default=0.0, ge=0.0, le=10_000_000.0)
    payment_delay_days: int = Field(default=0, ge=0, le=180)
    horizon_months: int = Field(default=3, ge=1, le=24)


class InvestigationUpdateRequest(BaseModel):
    status: Literal["new", "open", "under_review", "awaiting_approval", "resolved", "dismissed"]
    note: Optional[str] = Field(default=None, max_length=1000)


class AlertUpdateRequest(BaseModel):
    status: Literal["open", "acknowledged", "resolved"]


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=3, max_length=128)
    trigger_type: str = Field(min_length=2, max_length=64)
    agent_id: str = Field(min_length=2, max_length=64)
    requires_approval: bool = True


class OrganizationUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    default_currency: Optional[str] = Field(default=None, min_length=3, max_length=8)
    tax_id: Optional[str] = Field(default=None, max_length=64)


def build_v1_router(
    *,
    gemini_service: GeminiService,
    brain: FinPilotBrain,
    doc_processor: DocumentProcessor,
) -> APIRouter:
    """Create the versioned /api/v1 router wired to all FinPilot services."""
    router = APIRouter(prefix="/api/v1", tags=["v1"])
    sql_service = FinancialSQLService(gemini_service=gemini_service)
    investigation_service = InvestigationService(gemini_service=gemini_service)
    workflow_engine = WorkflowEngine(brain=brain)

    # =========================================================================
    # Authentication & Identity
    # =========================================================================

    @router.post("/auth/register", status_code=status.HTTP_201_CREATED)
    def register(req: RegisterRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
        existing = db.scalar(select(User).where(User.email == req.email))
        if existing is not None:
            raise HTTPException(status_code=409, detail="Email is already registered.")

        cfo_role = db.scalar(select(Role).where(Role.name == "cfo"))
        if cfo_role is None:
            cfo_role = Role(name="cfo", description="Chief Financial Officer")
            db.add(cfo_role)
            db.flush()

        org_code = f"org-{uuid.uuid4().hex[:8]}"
        org = Organization(
            org_code=org_code,
            name=req.organization_name,
            default_currency=req.currency.upper(),
        )
        db.add(org)
        db.flush()

        user = User(
            organization_id=org.id,
            role_id=cfo_role.id,
            email=req.email,
            full_name=req.full_name,
            password_hash=hash_password(req.password),
        )
        db.add(user)
        db.commit()

        token = create_access_token(
            user_id=user.id, organization_id=org.id, role_name=cfo_role.name
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user.id,
            "organization_id": org.id,
            "role": cfo_role.name,
        }

    @router.post("/auth/login")
    def login(req: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
        user = db.scalar(
            select(User).where(
                User.email == req.email,
                User.is_active.is_(True),
                User.is_deleted.is_(False),
            )
        )
        if user is None or not verify_password(req.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        role = db.scalar(select(Role).where(Role.id == user.role_id))
        role_name = role.name if role else "viewer"
        token = create_access_token(
            user_id=user.id, organization_id=user.organization_id, role_name=role_name
        )
        record_audit_log(
            db,
            organization_id=user.organization_id,
            user_id=user.id,
            action="auth.login",
            resource_type="user",
            resource_id=str(user.id),
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user.id,
            "organization_id": user.organization_id,
            "role": role_name,
        }

    @router.get("/auth/me")
    def auth_me(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> dict[str, Any]:
        return {
            "user_id": principal.user_id,
            "email": principal.email,
            "full_name": principal.full_name,
            "organization_id": principal.organization_id,
            "role": principal.role_name,
            "permissions": sorted(principal.permissions),
        }

    @router.get("/users")
    def list_users(
        principal: AuthenticatedPrincipal = Depends(require_permission("admin:users")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        users = list(
            db.scalars(
                select(User).where(
                    User.organization_id == principal.organization_id,
                    User.is_deleted.is_(False),
                )
            )
        )
        return {
            "organization_id": principal.organization_id,
            "users": [
                {
                    "id": u.id,
                    "email": u.email,
                    "full_name": u.full_name,
                    "is_active": u.is_active,
                }
                for u in users
            ],
        }

    @router.get("/organizations")
    def get_my_organization(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org = db.scalar(
            select(Organization).where(Organization.id == principal.organization_id)
        )
        if org is None:
            raise HTTPException(status_code=404, detail="Organization not found.")
        return {
            "id": org.id,
            "org_code": org.org_code,
            "name": org.name,
            "default_currency": org.default_currency,
            "tax_id": org.tax_id,
        }

    # =========================================================================
    # Dashboard
    # =========================================================================

    @router.get("/dashboard/overview")
    def dashboard_overview(
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org_id = principal.organization_id
        tx_stmt = select(TransactionRecord).where(
            TransactionRecord.organization_id == org_id,
            TransactionRecord.is_deleted.is_(False),
        )
        if start_date:
            tx_stmt = tx_stmt.where(TransactionRecord.tx_date >= start_date)
        if end_date:
            tx_stmt = tx_stmt.where(TransactionRecord.tx_date <= end_date)
        txs = list(db.scalars(tx_stmt))

        expense_by_cat: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        vendor_spend: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        customer_rev: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        for t in txs:
            if t.tx_type == "expense":
                expense_by_cat[t.category] += t.amount
                vendor_spend[t.counterparty] += t.amount
            elif t.tx_type == "revenue":
                customer_rev[t.counterparty] += t.amount

        return {
            "summary": compute_financial_summary(
                db, organization_id=org_id, start_date=start_date, end_date=end_date
            ),
            "profitability": calculate_profitability_metrics(
                db, organization_id=org_id, start_date=start_date, end_date=end_date
            ),
            "cash_flow": analyze_cash_flow_metrics(
                db, organization_id=org_id, start_date=start_date, end_date=end_date
            ),
            "duplicates": detect_duplicate_invoice_records(db, organization_id=org_id),
            "expense_breakdown": [
                {"category": k, "amount_usd": float(v)}
                for k, v in sorted(expense_by_cat.items(), key=lambda x: -x[1])
            ],
            "vendor_spending": [
                {"vendor": k, "amount_usd": float(v)}
                for k, v in sorted(vendor_spend.items(), key=lambda x: -x[1])
            ],
            "customer_revenue": [
                {"customer": k, "amount_usd": float(v)}
                for k, v in sorted(customer_rev.items(), key=lambda x: -x[1])
            ],
        }

    @router.get("/dashboard/financial-health")
    def dashboard_health(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org_id = principal.organization_id
        return {
            "working_capital": calculate_working_capital_metrics(db, organization_id=org_id),
            "budget_variance": calculate_budget_variance(db, organization_id=org_id),
            "gst": calculate_gst_summary(db, organization_id=org_id),
            "anomalies_and_leakage": detect_anomalies_and_leakage(db, organization_id=org_id),
        }

    # =========================================================================
    # AI Copilot & Financial SQL
    # =========================================================================

    @router.post("/ai/chat")
    def ai_chat(
        req: ChatRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        try:
            safe_q = sanitize_user_prompt(req.query)
        except PromptInjectionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        conv: Optional[AIConversation] = None
        prev_id: Optional[str] = None
        if req.conversation_id:
            conv = db.scalar(
                select(AIConversation).where(
                    AIConversation.organization_id == principal.organization_id,
                    AIConversation.conversation_id == req.conversation_id,
                )
            )
            if conv is not None:
                prev_id = conv.last_interaction_id

        try:
            route, result = brain.ask_copilot(
                query=safe_q,
                db=db,
                user_ctx=principal.to_user_context(),
                agent_id=req.agent_id,
                previous_interaction_id=prev_id,
            )
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        conv_id = req.conversation_id or f"CONV-{uuid.uuid4().hex[:8].upper()}"
        interaction_id = result.response.metadata.interaction_id
        out_data = (
            result.output.model_dump(mode="json")
            if isinstance(result.output, BaseModel)
            else result.output
        )
        meta_data = result.response.metadata.model_dump(mode="json")
        new_turns = [
            {"id": f"{uuid.uuid4().hex[:8]}-u", "role": "user", "text": safe_q},
            {
                "id": f"{uuid.uuid4().hex[:8]}-ai",
                "role": "assistant",
                "text": (out_data.get("summary", "") if isinstance(out_data, dict) else str(out_data)),
                "structured": out_data if isinstance(out_data, dict) else None,
                "metadata": meta_data,
                "routedAgent": result.agent_id,
            },
        ]
        if conv is None:
            conv = AIConversation(
                organization_id=principal.organization_id,
                user_id=principal.user_id,
                conversation_id=conv_id,
                last_interaction_id=interaction_id,
                title=safe_q[:120],
                messages_json=json.dumps(new_turns),
            )
            db.add(conv)
        else:
            conv.last_interaction_id = interaction_id
            try:
                existing_turns = json.loads(conv.messages_json or "[]")
            except json.JSONDecodeError:
                existing_turns = []
            conv.messages_json = json.dumps(existing_turns + new_turns)
        db.commit()

        return {
            "conversation_id": conv_id,
            "routed_to": route.model_dump(mode="json"),
            "agent_id": result.agent_id,
            "output": out_data,
            "metadata": meta_data,
        }

    @router.get("/ai/conversations")
    def list_conversations(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(AIConversation)
                .where(
                    AIConversation.organization_id == principal.organization_id,
                    AIConversation.user_id == principal.user_id,
                )
                .order_by(AIConversation.created_at.desc())
            )
        )
        return {
            "conversations": [
                {
                    "conversation_id": c.conversation_id,
                    "title": c.title,
                    "created_at": c.created_at.isoformat(),
                }
                for c in rows
            ]
        }

    @router.get("/ai/conversations/{conversation_id}")
    def get_conversation_detail(
        conversation_id: str,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        conv = db.scalar(
            select(AIConversation).where(
                AIConversation.organization_id == principal.organization_id,
                AIConversation.user_id == principal.user_id,
                AIConversation.conversation_id == conversation_id,
            )
        )
        if conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        try:
            messages = json.loads(conv.messages_json or "[]")
        except json.JSONDecodeError:
            messages = []
        return {
            "conversation_id": conv.conversation_id,
            "title": conv.title,
            "created_at": conv.created_at.isoformat(),
            "messages": messages,
        }

    @router.post("/ai/investigate")
    def ai_investigate(
        req: InvestigateRequest,
        principal: AuthenticatedPrincipal = Depends(
            require_permission("investigations:write")
        ),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        try:
            return investigation_service.investigate_transaction(
                db,
                organization_id=principal.organization_id,
                user_id=principal.user_id,
                transaction_ref=req.transaction_ref,
                create_case=req.create_case,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.post("/ai/explain-metric")
    def ai_explain_metric(
        req: ExplainMetricRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org_id = principal.organization_id
        metric_map = {
            "net_profit": compute_financial_summary(db, organization_id=org_id),
            "working_capital": calculate_working_capital_metrics(db, organization_id=org_id),
            "cash_flow": analyze_cash_flow_metrics(db, organization_id=org_id),
            "gst_summary": calculate_gst_summary(db, organization_id=org_id),
            "budget_variance": calculate_budget_variance(db, organization_id=org_id),
        }
        data = metric_map[req.metric_name]
        try:
            resp = gemini_service.generate_text(
                prompt=f"Explain these verified {req.metric_name} metrics concisely for an executive:\n{json.dumps(data)}",
                agent_name="ai_financial_analyst",
                system_instruction="Never alter the calculated numbers. Explain drivers and implications clearly.",
                use_cache=False,
            )
            return {
                "metric_name": req.metric_name,
                "calculated_data": data,
                "explanation": resp.text,
                "metadata": resp.metadata.model_dump(mode="json"),
            }
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.post("/ai/sql")
    def ai_financial_sql(
        req: SQLQueryRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        try:
            safe_q = sanitize_user_prompt(req.question)
            return sql_service.query_from_natural_language(
                db=db,
                question=safe_q,
                organization_id=principal.organization_id,
                max_rows=req.max_rows,
            )
        except (PromptInjectionError, SQLValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    # =========================================================================
    # Agents
    # =========================================================================

    @router.get("/agents")
    def v1_list_agents(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
    ) -> dict[str, Any]:
        return {
            "count": len(brain.agents),
            "agents": [
                {
                    "agent_id": a.agent_id,
                    "display_name": a.display_name,
                    "domain": a.domain,
                    "description": a.description,
                    "permitted_tools": a.permitted_tools,
                }
                for a in brain.agents.values()
            ],
        }

    @router.post("/agents/{agent_id}/execute")
    def v1_execute_agent(
        agent_id: str,
        req: AgentExecuteRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        agent = brain.agents.get(agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail=f"Unknown agent '{agent_id}'.")
        try:
            res = agent.run(
                payload=req.payload,
                db=db,
                user_ctx=principal.to_user_context(),
            )
            out_data = (
                res.output.model_dump(mode="json")
                if isinstance(res.output, BaseModel)
                else res.output
            )
            return {
                "agent_id": res.agent_id,
                "display_name": res.display_name,
                "output": out_data,
                "metadata": res.response.metadata.model_dump(mode="json"),
            }
        except PromptInjectionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.get("/agents/executions")
    def v1_agent_executions(
        limit: int = Query(default=25, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(AgentExecution)
                .where(AgentExecution.organization_id == principal.organization_id)
                .order_by(AgentExecution.created_at.desc())
                .limit(limit)
            )
        )
        return {
            "executions": [
                {
                    "agent_id": r.agent_id,
                    "model_name": r.model_name,
                    "request_type": r.request_type,
                    "total_tokens": r.total_tokens,
                    "duration_ms": str(r.duration_ms),
                    "status": r.status,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        }

    # =========================================================================
    # Documents
    # =========================================================================

    @router.post("/documents/upload")
    async def v1_upload_document(
        file: UploadFile = File(...),
        document_type: str = Form("invoice"),
        instructions: str = Form("Extract structured financial fields accurately."),
        principal: AuthenticatedPrincipal = Depends(require_permission("documents:upload")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        raw = await file.read()
        try:
            record, result = doc_processor.process_upload(
                db=db,
                filename=file.filename or "upload.bin",
                mime_type=file.content_type or "application/octet-stream",
                content_bytes=raw,
                document_type=document_type,
                instructions=instructions,
                user_ctx=principal.to_user_context(),
            )
            out_data = (
                result.output.model_dump(mode="json")
                if isinstance(result.output, BaseModel)
                else result.output
            )
            return {
                "document_id": record.document_id,
                "filename": record.filename,
                "mime_type": record.mime_type,
                "confidence_score": str(record.confidence_score),
                "verification_status": record.verification_status,
                "extracted": out_data,
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.get("/documents")
    def v1_list_documents(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        docs = list(
            db.scalars(
                select(DocumentRecord)
                .where(
                    DocumentRecord.organization_id == principal.organization_id,
                    DocumentRecord.is_deleted.is_(False),
                )
                .order_by(DocumentRecord.created_at.desc())
            )
        )
        return {
            "documents": [
                {
                    "document_id": d.document_id,
                    "filename": d.filename,
                    "document_type": d.document_type,
                    "confidence_score": str(d.confidence_score),
                    "verification_status": d.verification_status,
                    "linked_transaction_id": d.linked_transaction_id,
                }
                for d in docs
            ]
        }

    @router.get("/documents/{document_id}")
    def v1_get_document(
        document_id: str,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        doc = db.scalar(
            select(DocumentRecord).where(
                DocumentRecord.organization_id == principal.organization_id,
                DocumentRecord.document_id == document_id,
                DocumentRecord.is_deleted.is_(False),
            )
        )
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        return {
            "document_id": doc.document_id,
            "filename": doc.filename,
            "mime_type": doc.mime_type,
            "document_type": doc.document_type,
            "verification_status": doc.verification_status,
            "confidence_score": str(doc.confidence_score),
            "extracted": json.loads(doc.extracted_json),
        }

    @router.get("/documents/{document_id}/preview")
    def v1_preview_document(
        document_id: str,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        doc = db.scalar(
            select(DocumentRecord).where(
                DocumentRecord.organization_id == principal.organization_id,
                DocumentRecord.document_id == document_id,
                DocumentRecord.is_deleted.is_(False),
            )
        )
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        try:
            return build_document_preview_payload(doc)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/documents/{document_id}/file")
    def v1_download_document_file(
        document_id: str,
        download: bool = False,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> FileResponse:
        doc = db.scalar(
            select(DocumentRecord).where(
                DocumentRecord.organization_id == principal.organization_id,
                DocumentRecord.document_id == document_id,
                DocumentRecord.is_deleted.is_(False),
            )
        )
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        from pathlib import Path

        path = Path(doc.storage_path)
        if not path.exists():
            raise HTTPException(status_code=404, detail="Stored file not found.")
        disposition = "attachment" if download else "inline"
        return FileResponse(
            path=path,
            media_type=doc.mime_type,
            filename=doc.filename,
            headers={"Content-Disposition": f'{disposition}; filename="{doc.filename}"'},
        )

    @router.post("/documents/{document_id}/extract")
    def v1_extract_document(
        document_id: str,
        principal: AuthenticatedPrincipal = Depends(require_permission("documents:upload")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        doc = db.scalar(
            select(DocumentRecord).where(
                DocumentRecord.organization_id == principal.organization_id,
                DocumentRecord.document_id == document_id,
                DocumentRecord.is_deleted.is_(False),
            )
        )
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        return {
            "document_id": doc.document_id,
            "extracted": json.loads(doc.extracted_json),
        }

    @router.post("/documents/{document_id}/verify")
    def v1_verify_document(
        document_id: str,
        req: DocumentVerifyRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("documents:verify")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        doc = db.scalar(
            select(DocumentRecord).where(
                DocumentRecord.organization_id == principal.organization_id,
                DocumentRecord.document_id == document_id,
                DocumentRecord.is_deleted.is_(False),
            )
        )
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        doc.verification_status = "verified" if req.approved else "rejected"
        doc.verified_by_user_id = principal.user_id
        posting_result: dict[str, Any] = {"posted": False}
        if req.linked_transaction_id is not None:
            tx = db.scalar(
                select(TransactionRecord).where(
                    TransactionRecord.id == req.linked_transaction_id,
                    TransactionRecord.organization_id == principal.organization_id,
                )
            )
            if tx is None:
                raise HTTPException(status_code=404, detail="Linked transaction not found in org.")
            doc.linked_transaction_id = tx.id
            db.commit()
        elif req.approved:
            posting_result = post_verified_document(
                db,
                doc=doc,
                organization_id=principal.organization_id,
                direction=req.direction,
                category=req.category,
                corrected_fields=req.corrected_fields,
            )
        else:
            db.commit()

        record_audit_log(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user_id,
            action=f"document.{doc.verification_status}",
            resource_type="document",
            resource_id=doc.document_id,
            details=posting_result,
        )
        return {
            "document_id": doc.document_id,
            "verification_status": doc.verification_status,
            "linked_transaction_id": doc.linked_transaction_id,
            "posting": posting_result,
        }

    # =========================================================================
    # Transactions & Reconciliation
    # =========================================================================

    @router.get("/transactions")
    def v1_list_transactions(
        tx_type: Optional[str] = None,
        status_filter: Optional[str] = Query(default=None, alias="status"),
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = query_transactions(
            db,
            organization_id=principal.organization_id,
            tx_type=tx_type,
            status=status_filter,
            limit=limit,
        )
        return {"count": len(rows), "transactions": rows}

    @router.get("/transactions/{transaction_ref}")
    def v1_get_transaction(
        transaction_ref: str,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        tx = db.scalar(
            select(TransactionRecord).where(
                TransactionRecord.organization_id == principal.organization_id,
                TransactionRecord.tx_ref == transaction_ref,
                TransactionRecord.is_deleted.is_(False),
            )
        )
        if tx is None:
            raise HTTPException(status_code=404, detail="Transaction not found.")
        return {
            "tx_ref": tx.tx_ref,
            "tx_date": tx.tx_date.isoformat(),
            "tx_type": tx.tx_type,
            "category": tx.category,
            "counterparty": tx.counterparty,
            "amount_usd": str(tx.amount),
            "tax_amount_usd": str(tx.tax_amount),
            "status": tx.status,
            "reconciled": tx.reconciled,
        }

    @router.post("/transactions/{transaction_ref}/investigate")
    def v1_investigate_tx(
        transaction_ref: str,
        principal: AuthenticatedPrincipal = Depends(
            require_permission("investigations:write")
        ),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        try:
            return investigation_service.investigate_transaction(
                db,
                organization_id=principal.organization_id,
                user_id=principal.user_id,
                transaction_ref=transaction_ref,
                create_case=True,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.get("/reconciliation")
    def v1_reconciliation_records(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(ReconciliationRecord)
                .where(ReconciliationRecord.organization_id == principal.organization_id)
                .order_by(ReconciliationRecord.created_at.desc())
            )
        )
        return {
            "count": len(rows),
            "records": [
                {
                    "id": r.id,
                    "tx_ref": r.tx_ref,
                    "bank_ref": r.bank_ref,
                    "match_status": r.match_status,
                    "confidence": str(r.match_confidence),
                    "methodology": r.methodology,
                    "variance_amount": str(r.variance_amount),
                    "unmatched_reason": r.unmatched_reason,
                }
                for r in rows
            ],
        }

    @router.post("/reconciliation/run")
    def v1_run_reconciliation(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:reconcile")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return run_reconciliation_engine(
            db, organization_id=principal.organization_id, persist_records=True
        )

    @router.get("/reconciliation/exceptions")
    def v1_reconciliation_exceptions(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(ReconciliationRecord).where(
                    ReconciliationRecord.organization_id == principal.organization_id,
                    ReconciliationRecord.match_status != "matched",
                )
            )
        )
        return {
            "exceptions": [
                {
                    "tx_ref": r.tx_ref,
                    "bank_ref": r.bank_ref,
                    "match_status": r.match_status,
                    "variance_amount": str(r.variance_amount),
                    "reason": r.unmatched_reason,
                }
                for r in rows
            ]
        }

    # =========================================================================
    # Accounts Payable & Receivable
    # =========================================================================

    @router.get("/payables")
    def v1_payables(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        invs = list(
            db.scalars(
                select(InvoiceRecord).where(
                    InvoiceRecord.organization_id == principal.organization_id,
                    InvoiceRecord.direction == "payable",
                    InvoiceRecord.is_deleted.is_(False),
                )
            )
        )
        return {
            "payables": [
                {
                    "invoice_number": i.invoice_number,
                    "vendor": i.counterparty_name,
                    "total_amount_usd": str(i.total_amount),
                    "due_date": i.due_date.isoformat(),
                    "status": i.status,
                }
                for i in invs
            ]
        }

    @router.get("/payables/aging")
    def v1_payables_aging(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return calculate_aging_schedule(
            db, organization_id=principal.organization_id, direction="payable"
        )

    @router.get("/payables/approvals")
    def v1_payables_approvals(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(ApprovalRequestRecord).where(
                    ApprovalRequestRecord.organization_id == principal.organization_id
                )
            )
        )
        return {
            "approvals": [
                {
                    "request_id": a.request_id,
                    "action_type": a.action_type,
                    "amount_usd": str(a.amount) if a.amount is not None else None,
                    "status": a.status,
                    "summary": a.summary,
                }
                for a in rows
            ]
        }

    @router.get("/receivables")
    def v1_receivables(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        invs = list(
            db.scalars(
                select(InvoiceRecord).where(
                    InvoiceRecord.organization_id == principal.organization_id,
                    InvoiceRecord.direction == "receivable",
                    InvoiceRecord.is_deleted.is_(False),
                )
            )
        )
        return {
            "receivables": [
                {
                    "invoice_number": i.invoice_number,
                    "customer": i.counterparty_name,
                    "total_amount_usd": str(i.total_amount),
                    "due_date": i.due_date.isoformat(),
                    "status": i.status,
                }
                for i in invs
            ]
        }

    @router.get("/receivables/aging")
    def v1_receivables_aging(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return calculate_aging_schedule(
            db, organization_id=principal.organization_id, direction="receivable"
        )

    @router.get("/receivables/collections")
    def v1_receivables_collections(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        overdue = list(
            db.scalars(
                select(InvoiceRecord).where(
                    InvoiceRecord.organization_id == principal.organization_id,
                    InvoiceRecord.direction == "receivable",
                    InvoiceRecord.status == "overdue",
                    InvoiceRecord.is_deleted.is_(False),
                )
            )
        )
        return {
            "overdue_count": len(overdue),
            "collection_queue": [
                {
                    "invoice_number": i.invoice_number,
                    "customer": i.counterparty_name,
                    "outstanding_usd": str(i.total_amount - i.paid_amount),
                    "due_date": i.due_date.isoformat(),
                }
                for i in overdue
            ],
        }

    # =========================================================================
    # Analytics & Reports
    # =========================================================================

    @router.get("/analytics/revenue")
    def v1_analytics_revenue(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return {
            "summary": compute_financial_summary(db, organization_id=principal.organization_id),
            "revenue_transactions": query_transactions(
                db, organization_id=principal.organization_id, tx_type="revenue"
            ),
        }

    @router.get("/analytics/expenses")
    def v1_analytics_expenses(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return {
            "budget_variance": calculate_budget_variance(
                db, organization_id=principal.organization_id
            ),
            "expense_transactions": query_transactions(
                db, organization_id=principal.organization_id, tx_type="expense"
            ),
        }

    @router.get("/analytics/cash-flow")
    def v1_analytics_cash_flow(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return analyze_cash_flow_metrics(db, organization_id=principal.organization_id)

    @router.get("/analytics/profitability")
    def v1_analytics_profitability(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return calculate_profitability_metrics(
            db, organization_id=principal.organization_id
        )

    @router.get("/analytics/forecast")
    def v1_analytics_forecast(
        metric: Literal["revenue", "expense", "net_cash_flow"] = "revenue",
        horizon_months: int = Query(default=3, ge=1, le=24),
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return generate_metric_forecast(
            db,
            organization_id=principal.organization_id,
            metric_name=metric,
            horizon_months=horizon_months,
            persist=True,
        )

    @router.get("/reports")
    def v1_list_reports(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(FinancialStatement)
                .where(FinancialStatement.organization_id == principal.organization_id)
                .order_by(FinancialStatement.created_at.desc())
            )
        )
        return {
            "reports": [
                {
                    "statement_id": r.statement_id,
                    "statement_type": r.statement_type,
                    "period_code": r.period_code,
                    "currency": r.currency,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        }

    @router.post("/reports/generate")
    def v1_generate_report(
        req: ReportGenerateRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:report")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org_id = principal.organization_id
        payload = {
            "summary": compute_financial_summary(db, organization_id=org_id),
            "profitability": calculate_profitability_metrics(db, organization_id=org_id),
            "working_capital": calculate_working_capital_metrics(db, organization_id=org_id),
            "cash_flow": analyze_cash_flow_metrics(db, organization_id=org_id),
            "gst": calculate_gst_summary(db, organization_id=org_id),
        }
        stmt_id = f"RPT-{uuid.uuid4().hex[:8].upper()}"
        db.add(
            FinancialStatement(
                organization_id=org_id,
                statement_id=stmt_id,
                statement_type=req.report_type,
                period_code=req.period_code,
                currency=payload["summary"]["currency"],
                payload_json=json.dumps(payload),
                narrative_summary=f"Deterministic {req.report_type} generated for {req.period_code}.",
            )
        )
        db.commit()
        return {"statement_id": stmt_id, "report_type": req.report_type, "data": payload}

    @router.get("/reports/export")
    def v1_export_report(
        statement_id: str,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:report")),
        db: Session = Depends(get_db),
    ) -> PlainTextResponse:
        stmt = db.scalar(
            select(FinancialStatement).where(
                FinancialStatement.organization_id == principal.organization_id,
                FinancialStatement.statement_id == statement_id,
            )
        )
        if stmt is None:
            raise HTTPException(status_code=404, detail="Report not found.")
        return PlainTextResponse(stmt.payload_json, media_type="application/json")

    # =========================================================================
    # Workflows & Approvals
    # =========================================================================

    @router.get("/workflows")
    def v1_list_workflows(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        wfs = list(
            db.scalars(
                select(Workflow).where(Workflow.organization_id == principal.organization_id)
            )
        )
        return {
            "workflows": [
                {
                    "id": w.id,
                    "workflow_key": w.workflow_key,
                    "name": w.name,
                    "agent_id": w.agent_id,
                    "requires_approval": w.requires_approval,
                }
                for w in wfs
            ]
        }

    @router.post("/workflows/{workflow_id}/execute")
    def v1_execute_workflow(
        workflow_id: int,
        req: WorkflowExecuteRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("workflow:execute")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        try:
            return workflow_engine.execute_workflow(
                db,
                organization_id=principal.organization_id,
                user_ctx=principal.to_user_context(),
                workflow_id=workflow_id,
                query=req.query,
                idempotency_key=req.idempotency_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.get("/workflows/executions")
    def v1_list_workflow_executions(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(WorkflowExecution)
                .where(WorkflowExecution.organization_id == principal.organization_id)
                .order_by(WorkflowExecution.created_at.desc())
            )
        )
        return {
            "executions": [
                {
                    "execution_id": r.execution_id,
                    "workflow_id": r.workflow_id,
                    "status": r.status,
                    "approval_id": r.approval_id,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        }

    @router.get("/approvals")
    def v1_list_approvals(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(ApprovalRequestRecord)
                .where(ApprovalRequestRecord.organization_id == principal.organization_id)
                .order_by(ApprovalRequestRecord.created_at.desc())
            )
        )
        return {
            "approvals": [
                {
                    "request_id": r.request_id,
                    "action_type": r.action_type,
                    "requested_by_agent": r.requested_by_agent,
                    "summary": r.summary,
                    "amount_usd": str(r.amount) if r.amount is not None else None,
                    "status": r.status,
                }
                for r in rows
            ]
        }

    @router.post("/approvals/{approval_id}/approve")
    def v1_approve(
        approval_id: str,
        req: ApprovalDecisionRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("workflow:decide")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        try:
            return workflow_engine.decide_approval(
                db,
                organization_id=principal.organization_id,
                user_id=principal.user_id,
                approval_id=approval_id,
                approve=True,
                note=req.note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/approvals/{approval_id}/reject")
    def v1_reject(
        approval_id: str,
        req: ApprovalDecisionRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("workflow:decide")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        try:
            return workflow_engine.decide_approval(
                db,
                organization_id=principal.organization_id,
                user_id=principal.user_id,
                approval_id=approval_id,
                approve=False,
                note=req.note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # =========================================================================
    # Extended Domain Endpoints (Vendors, Customers, Budgets, Simulation, Alerts, Investigations, Audit, Integrations)
    # =========================================================================

    @router.post("/ai/chat/stream")
    def ai_chat_stream(
        req: ChatRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> StreamingResponse:
        try:
            safe_q = sanitize_user_prompt(req.query)
        except PromptInjectionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        def _gen():
            yield from brain.stream_copilot(
                query=safe_q,
                db=db,
                organization_id=principal.organization_id,
            )

        return StreamingResponse(_gen(), media_type="text/plain")

    @router.get("/ai/usage")
    def v1_ai_usage(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(AgentExecution).where(
                    AgentExecution.organization_id == principal.organization_id
                )
            )
        )
        return {
            "in_memory_dashboard": gemini_service.usage_dashboard().model_dump(mode="json"),
            "persisted_executions_count": len(rows),
            "persisted_total_tokens": sum(r.total_tokens for r in rows),
        }

    @router.patch("/organizations")
    def v1_update_organization(
        req: OrganizationUpdateRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("admin:users")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org = db.scalar(
            select(Organization).where(Organization.id == principal.organization_id)
        )
        if org is None:
            raise HTTPException(status_code=404, detail="Organization not found.")
        if req.name is not None:
            org.name = req.name
        if req.default_currency is not None:
            org.default_currency = req.default_currency.upper()
        if req.tax_id is not None:
            org.tax_id = req.tax_id
        db.commit()
        record_audit_log(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user_id,
            action="organization.updated",
            resource_type="organization",
            resource_id=str(org.id),
        )
        return {
            "id": org.id,
            "org_code": org.org_code,
            "name": org.name,
            "default_currency": org.default_currency,
            "tax_id": org.tax_id,
        }

    @router.delete("/documents/{document_id}")
    def v1_delete_document(
        document_id: str,
        principal: AuthenticatedPrincipal = Depends(require_permission("documents:verify")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        doc = db.scalar(
            select(DocumentRecord).where(
                DocumentRecord.organization_id == principal.organization_id,
                DocumentRecord.document_id == document_id,
                DocumentRecord.is_deleted.is_(False),
            )
        )
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        doc.is_deleted = True
        db.commit()
        record_audit_log(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user_id,
            action="document.deleted",
            resource_type="document",
            resource_id=document_id,
        )
        return {"document_id": document_id, "deleted": True}

    @router.get("/vendors")
    def v1_vendors(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(Vendor).where(
                    Vendor.organization_id == principal.organization_id,
                    Vendor.is_deleted.is_(False),
                )
            )
        )
        return {
            "vendors": [
                {
                    "id": v.id,
                    "name": v.name,
                    "tax_id": v.tax_id,
                    "email": v.email,
                    "payment_terms_days": v.payment_terms_days,
                    "risk_rating": v.risk_rating,
                }
                for v in rows
            ]
        }

    @router.get("/customers")
    def v1_customers(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(Customer).where(
                    Customer.organization_id == principal.organization_id,
                    Customer.is_deleted.is_(False),
                )
            )
        )
        return {
            "customers": [
                {
                    "id": c.id,
                    "name": c.name,
                    "tax_id": c.tax_id,
                    "email": c.email,
                    "credit_limit_usd": str(c.credit_limit),
                    "credit_risk_score": c.credit_risk_score,
                }
                for c in rows
            ]
        }

    @router.get("/expenses")
    def v1_expenses(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return {
            "expenses": query_transactions(
                db, organization_id=principal.organization_id, tx_type="expense", limit=100
            ),
            "budget_variance": calculate_budget_variance(
                db, organization_id=principal.organization_id
            ),
        }

    @router.get("/purchase-orders")
    def v1_purchase_orders(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(PurchaseOrder).where(
                    PurchaseOrder.organization_id == principal.organization_id
                )
            )
        )
        return {
            "purchase_orders": [
                {
                    "po_number": p.po_number,
                    "order_date": p.order_date.isoformat(),
                    "total_amount_usd": str(p.total_amount),
                    "currency": p.currency,
                    "status": p.status,
                }
                for p in rows
            ]
        }

    @router.get("/budgets")
    def v1_get_budgets(
        period_code: str = "2026-Q4",
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        return calculate_budget_variance(
            db, organization_id=principal.organization_id, period_code=period_code
        )

    @router.post("/budgets", status_code=status.HTTP_201_CREATED)
    def v1_create_budget(
        req: BudgetCreateRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:write")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        existing = db.scalar(
            select(Budget).where(
                Budget.organization_id == principal.organization_id,
                Budget.period_code == req.period_code,
                Budget.category == req.category,
            )
        )
        if existing is not None:
            existing.allocated_amount = req.allocated_amount
        else:
            db.add(
                Budget(
                    organization_id=principal.organization_id,
                    period_code=req.period_code,
                    category=req.category,
                    allocated_amount=req.allocated_amount,
                )
            )
        db.commit()
        return calculate_budget_variance(
            db, organization_id=principal.organization_id, period_code=req.period_code
        )

    @router.post("/analytics/simulate")
    def v1_simulate_scenario(
        req: ScenarioSimulateRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org_id = principal.organization_id
        summary = compute_financial_summary(db, organization_id=org_id)
        cash = analyze_cash_flow_metrics(db, organization_id=org_id)

        base_rev = Decimal(summary["revenue_usd"])
        base_exp = Decimal(summary["expenses_usd"])
        base_profit = Decimal(summary["net_profit_usd"])
        cash_reserve = Decimal(summary["cash_balance_usd"])

        rev_factor = Decimal("1") + (Decimal(str(req.revenue_change_pct)) / Decimal("100"))
        exp_factor = Decimal("1") + (Decimal(str(req.expense_change_pct)) / Decimal("100"))
        extra_hiring = Decimal(str(req.hiring_cost_monthly_usd)) * Decimal(str(req.horizon_months))

        sim_rev = (base_rev * rev_factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        sim_exp = (base_exp * exp_factor + extra_hiring).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        sim_profit = (sim_rev - sim_exp).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        sim_margin = (
            ((sim_profit / sim_rev) * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if sim_rev > Decimal("0")
            else Decimal("0.00")
        )
        delay_cash_impact = (
            (Decimal(summary["open_accounts_receivable_usd"]) * Decimal(str(req.payment_delay_days)) / Decimal("90"))
            .quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
        projected_cash = (cash_reserve + sim_profit - delay_cash_impact).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        avg_sim_monthly_burn = sim_exp / Decimal(str(max(req.horizon_months, 1)))
        sim_runway = (
            (max(Decimal("0.00"), projected_cash) / avg_sim_monthly_burn).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
            if avg_sim_monthly_burn > Decimal("0")
            else Decimal("999.0")
        )

        return {
            "organization_id": org_id,
            "currency": summary["currency"],
            "assumptions": req.model_dump(),
            "baseline": {
                "revenue_usd": str(base_rev),
                "expenses_usd": str(base_exp),
                "net_profit_usd": str(base_profit),
                "net_margin_pct": summary["net_margin_pct"],
                "cash_balance_usd": str(cash_reserve),
                "runway_months": cash["estimated_gross_runway_months"],
            },
            "simulated": {
                "revenue_usd": str(sim_rev),
                "expenses_usd": str(sim_exp),
                "net_profit_usd": str(sim_profit),
                "net_margin_pct": str(sim_margin),
                "projected_cash_usd": str(projected_cash),
                "runway_months": str(sim_runway),
                "receivables_delay_drag_usd": str(delay_cash_impact),
            },
        }

    @router.get("/investigations")
    def v1_list_investigations(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(Investigation)
                .where(Investigation.organization_id == principal.organization_id)
                .order_by(Investigation.created_at.desc())
            )
        )
        return {
            "investigations": [
                {
                    "case_id": r.case_id,
                    "transaction_ref": r.transaction_ref,
                    "severity": r.severity,
                    "summary": r.summary,
                    "status": r.status,
                    "evidence": json.loads(r.evidence_json or "{}"),
                    "findings": json.loads(r.findings_json or "{}"),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        }

    @router.patch("/investigations/{case_id}")
    def v1_update_investigation(
        case_id: str,
        req: InvestigationUpdateRequest,
        principal: AuthenticatedPrincipal = Depends(
            require_permission("investigations:write")
        ),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        inv = db.scalar(
            select(Investigation).where(
                Investigation.organization_id == principal.organization_id,
                Investigation.case_id == case_id,
            )
        )
        if inv is None:
            raise HTTPException(status_code=404, detail="Investigation case not found.")
        inv.status = req.status
        if req.note:
            findings = json.loads(inv.findings_json or "{}")
            notes = findings.get("notes", [])
            notes.append(f"[{principal.email}] {req.note}")
            findings["notes"] = notes
            inv.findings_json = json.dumps(findings)
        db.commit()
        return {"case_id": inv.case_id, "status": inv.status}

    @router.get("/alerts")
    def v1_list_alerts(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        org_id = principal.organization_id
        persisted = list(
            db.scalars(
                select(Alert)
                .where(Alert.organization_id == org_id)
                .order_by(Alert.created_at.desc())
            )
        )
        anomalies = detect_anomalies_and_leakage(db, organization_id=org_id)
        dups = detect_duplicate_invoice_records(db, organization_id=org_id)
        dynamic_alerts: list[dict[str, Any]] = []
        for dup in dups["duplicates"]:
            dynamic_alerts.append(
                {
                    "id": f"dup-{dup['fingerprint']}",
                    "alert_type": "duplicate_invoice",
                    "severity": "high",
                    "title": f"Potential duplicate invoice: {dup['counterparty']}",
                    "description": f"Invoices {', '.join(dup['invoice_numbers'])} share amount ${dup['total_amount_usd']}.",
                    "status": "open",
                    "link": "/operations/payables",
                }
            )
        for leak in anomalies["revenue_leakage_signals"]:
            dynamic_alerts.append(
                {
                    "id": f"leak-{leak['tx_ref']}",
                    "alert_type": "revenue_leakage",
                    "severity": "medium",
                    "title": f"Bank short-pay variance on {leak['tx_ref']}",
                    "description": f"Expected ${leak['expected_usd']} vs received ${leak['received_usd']} ({leak['counterparty']}).",
                    "status": "open",
                    "link": "/operations/reconciliation",
                }
            )
        for ar in anomalies["high_risk_overdue_customers"]:
            dynamic_alerts.append(
                {
                    "id": f"ar-{ar['invoice_number']}",
                    "alert_type": "overdue_receivable",
                    "severity": "medium",
                    "title": f"Overdue receivable {ar['invoice_number']}",
                    "description": f"{ar['customer']} owes ${ar['amount_usd']} (due {ar['due_date']}).",
                    "status": "open",
                    "link": "/operations/receivables",
                }
            )

        return {
            "alerts": [
                {
                    "id": str(a.id),
                    "alert_type": a.alert_type,
                    "severity": a.severity,
                    "title": a.title,
                    "description": a.description,
                    "status": a.status,
                    "link": "/risk",
                }
                for a in persisted
            ]
            + dynamic_alerts
        }

    @router.patch("/alerts/{alert_id}")
    def v1_update_alert(
        alert_id: int,
        req: AlertUpdateRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:write")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        alert = db.scalar(
            select(Alert).where(
                Alert.id == alert_id,
                Alert.organization_id == principal.organization_id,
            )
        )
        if alert is None:
            raise HTTPException(status_code=404, detail="Alert not found.")
        alert.status = req.status
        db.commit()
        return {"id": alert.id, "status": alert.status}

    @router.get("/audit-logs")
    def v1_audit_logs(
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(require_permission("audit:read")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(AuditLog)
                .where(AuditLog.organization_id == principal.organization_id)
                .order_by(AuditLog.created_at.desc())
                .limit(limit)
            )
        )
        return {
            "logs": [
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "action": r.action,
                    "resource_type": r.resource_type,
                    "resource_id": r.resource_id,
                    "details": json.loads(r.details_json or "{}"),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
        }

    @router.post("/workflows", status_code=status.HTTP_201_CREATED)
    def v1_create_workflow(
        req: WorkflowCreateRequest,
        principal: AuthenticatedPrincipal = Depends(require_permission("workflow:execute")),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        if req.agent_id not in brain.agents:
            raise HTTPException(status_code=400, detail=f"Unknown agent '{req.agent_id}'.")
        wf_key = f"wf_{uuid.uuid4().hex[:8]}"
        wf = Workflow(
            organization_id=principal.organization_id,
            workflow_key=wf_key,
            name=req.name,
            trigger_type=req.trigger_type,
            agent_id=req.agent_id,
            requires_approval=req.requires_approval,
            is_active=True,
        )
        db.add(wf)
        db.commit()
        return {
            "id": wf.id,
            "workflow_key": wf.workflow_key,
            "name": wf.name,
            "trigger_type": wf.trigger_type,
            "agent_id": wf.agent_id,
            "requires_approval": wf.requires_approval,
        }

    @router.get("/integrations/status")
    def v1_integrations_status(
        principal: AuthenticatedPrincipal = Depends(require_permission("finance:read")),
    ) -> dict[str, Any]:
        settings = gemini_service.settings
        gemini_configured = bool(settings.gemini_api_key) or (
            settings.ai_provider_mode == "vertex_ai" and bool(settings.gcp_project_id)
        )
        return {
            "integrations": [
                {
                    "id": "google_gemini",
                    "name": "Google Gemini API",
                    "category": "AI Engine",
                    "status": "connected" if gemini_configured else "configuration_required",
                    "details": f"Mode: {settings.ai_provider_mode}, Model: {settings.gemini_model}",
                },
                {
                    "id": "database",
                    "name": "PostgreSQL / Cloud SQL / SQLite",
                    "category": "Database",
                    "status": "connected",
                    "details": "Active SQLAlchemy persistence & Alembic migrations",
                },
                {
                    "id": "excel_csv",
                    "name": "Excel & CSV Ingestion",
                    "category": "Documents",
                    "status": "connected",
                    "details": "Native openpyxl + CSV parser active",
                },
                {
                    "id": "google_sheets",
                    "name": "Google Sheets",
                    "category": "Spreadsheets",
                    "status": "configuration_required",
                    "details": "OAuth / Workspace connector required",
                },
                {
                    "id": "tally",
                    "name": "Tally Prime",
                    "category": "Accounting ERP",
                    "status": "not_yet_supported",
                    "details": "Planned connector",
                },
                {
                    "id": "zoho_books",
                    "name": "Zoho Books",
                    "category": "Accounting ERP",
                    "status": "configuration_required",
                    "details": "API credentials required",
                },
                {
                    "id": "quickbooks",
                    "name": "QuickBooks Online",
                    "category": "Accounting ERP",
                    "status": "configuration_required",
                    "details": "OAuth client configuration required",
                },
                {
                    "id": "xero",
                    "name": "Xero",
                    "category": "Accounting ERP",
                    "status": "not_yet_supported",
                    "details": "Planned connector",
                },
                {
                    "id": "banking_feeds",
                    "name": "Banking Data Providers",
                    "category": "Open Banking",
                    "status": "configuration_required",
                    "details": "CSV/statement upload active; live bank feed credentials required",
                },
                {
                    "id": "payment_providers",
                    "name": "Payment Providers",
                    "category": "Payments",
                    "status": "configuration_required",
                    "details": "Payment preparation active; payout gateway keys required",
                },
            ]
        }

    return router

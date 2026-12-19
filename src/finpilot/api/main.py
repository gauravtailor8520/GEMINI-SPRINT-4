"""FastAPI backend application for FinPilot AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from finpilot.agents.orchestrator import FinPilotBrain
from finpilot.ai.client import GeminiService, GeminiServiceError, get_gemini_service
from finpilot.api.v1 import build_v1_router
from finpilot.config import get_settings
from finpilot.db.database import get_db, get_session_factory, init_db
from finpilot.db.seed import seed_sample_data
from finpilot.documents.processor import DocumentProcessor
from finpilot.tools.financial_engine import (
    compute_financial_summary,
    detect_duplicate_invoice_records,
    run_bank_reconciliation,
)
from finpilot.tools.registry import UserContext


class CopilotAskRequest(BaseModel):
    query: str = Field(min_length=2, max_length=4000)
    agent_id: Optional[str] = None
    previous_interaction_id: Optional[str] = None
    user_id: str = "demo_user"
    role: str = "cfo"


class AgentRunRequest(BaseModel):
    payload: dict[str, Any]
    user_id: str = "demo_user"
    role: str = "cfo"


def create_app(
    *,
    gemini_service: Optional[GeminiService] = None,
    seed_demo_data: bool = True,
) -> FastAPI:
    """Create the FinPilot AI FastAPI application."""
    service = gemini_service or get_gemini_service()
    brain = FinPilotBrain(gemini_service=service)
    doc_processor = DocumentProcessor(gemini_service=service)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db()
        if seed_demo_data:
            with get_session_factory()() as db:
                seed_sample_data(db)
        yield

    app = FastAPI(
        title="FinPilot AI",
        description="Unified Financial Intelligence Platform powered by Google Gemini API",
        version="0.2.0",
        lifespan=lifespan,
    )

    origins = [
        o.strip()
        for o in get_settings().cors_origins.split(",")
        if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(
        build_v1_router(
            gemini_service=service,
            brain=brain,
            doc_processor=doc_processor,
        )
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        settings = get_settings()
        return {
            "status": "ok",
            "app": "finpilot-ai",
            "ai_provider": settings.ai_provider_mode,
            "configured_model": settings.gemini_model,
            "fallback_model": settings.gemini_fallback_model,
            "agent_count": len(brain.agents),
        }

    @app.get("/ai/verify")
    def verify_gemini() -> dict[str, Any]:
        return service.verify_connection()

    @app.get("/ai/usage")
    def ai_usage_dashboard() -> dict[str, Any]:
        return service.usage_dashboard().model_dump(mode="json")

    @app.get("/agents")
    def list_agents() -> dict[str, Any]:
        return {
            "count": len(brain.agents),
            "agents": [
                {
                    "agent_id": a.agent_id,
                    "display_name": a.display_name,
                    "domain": a.domain,
                    "description": a.description,
                    "task_complexity": a.task_complexity.value,
                    "permitted_tools": a.permitted_tools,
                }
                for a in brain.agents.values()
            ],
        }

    @app.post("/copilot/ask")
    def copilot_ask(
        req: CopilotAskRequest, db: Session = Depends(get_db)
    ) -> dict[str, Any]:
        try:
            route, result = brain.ask_copilot(
                query=req.query,
                db=db,
                user_ctx=UserContext(user_id=req.user_id, role=req.role),
                agent_id=req.agent_id,
                previous_interaction_id=req.previous_interaction_id,
            )
            out_data = (
                result.output.model_dump(mode="json")
                if isinstance(result.output, BaseModel)
                else result.output
            )
            return {
                "routed_to": route.model_dump(mode="json"),
                "agent": {
                    "agent_id": result.agent_id,
                    "display_name": result.display_name,
                },
                "output": out_data,
                "metadata": result.response.metadata.model_dump(mode="json"),
            }
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/copilot/stream")
    def copilot_stream(
        req: CopilotAskRequest, db: Session = Depends(get_db)
    ) -> StreamingResponse:
        def _event_gen():
            for chunk in brain.stream_copilot(
                query=req.query,
                db=db,
                previous_interaction_id=req.previous_interaction_id,
            ):
                yield chunk

        return StreamingResponse(_event_gen(), media_type="text/plain")

    @app.post("/agents/{agent_id}/run")
    def run_specialist_agent(
        agent_id: str,
        req: AgentRunRequest,
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        agent = brain.agents.get(agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail=f"Unknown agent '{agent_id}'.")
        try:
            result = agent.run(
                payload=req.payload,
                db=db,
                user_ctx=UserContext(user_id=req.user_id, role=req.role),
            )
            out_data = (
                result.output.model_dump(mode="json")
                if isinstance(result.output, BaseModel)
                else result.output
            )
            return {
                "agent_id": result.agent_id,
                "display_name": result.display_name,
                "output": out_data,
                "metadata": result.response.metadata.model_dump(mode="json"),
            }
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/documents/analyze")
    async def analyze_document(
        file: UploadFile = File(...),
        document_type: str = Form("invoice"),
        instructions: str = Form("Extract structured financial fields accurately."),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        raw_bytes = await file.read()
        try:
            record, result = doc_processor.process_upload(
                db=db,
                filename=file.filename or "upload.bin",
                mime_type=file.content_type or "application/octet-stream",
                content_bytes=raw_bytes,
                document_type=document_type,
                instructions=instructions,
            )
            out_data = (
                result.output.model_dump(mode="json")
                if isinstance(result.output, BaseModel)
                else result.output
            )
            return {
                "document_id": record.document_id,
                "filename": record.filename,
                "extracted": out_data,
                "metadata": result.response.metadata.model_dump(mode="json"),
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/finance/summary")
    def finance_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
        return compute_financial_summary(db)

    @app.get("/finance/reconcile")
    def finance_reconcile(db: Session = Depends(get_db)) -> dict[str, Any]:
        return run_bank_reconciliation(db)

    @app.get("/finance/duplicates")
    def finance_duplicates(db: Session = Depends(get_db)) -> dict[str, Any]:
        return detect_duplicate_invoice_records(db)

    return app


app = create_app()

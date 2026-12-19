"""Base specialist agent connected exclusively to the centralized GeminiService."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Optional, Type

from pydantic import BaseModel
from sqlalchemy.orm import Session

from finpilot.ai.client import GeminiService
from finpilot.ai.models import (
    DocumentPart,
    GeminiStructuredResponse,
    GeminiTextResponse,
    TaskComplexity,
    ThinkingLevel,
)
from finpilot.db.models import AgentExecution
from finpilot.security.auth import mask_sensitive_text, sanitize_user_prompt
from finpilot.tools.financial_engine import fetch_financial_memory
from finpilot.tools.registry import ToolRegistry, UserContext


@dataclass
class AgentExecutionResult:
    """Unified execution result returned by any FinPilot specialist agent."""

    agent_id: str
    display_name: str
    output: BaseModel | str
    response: GeminiTextResponse | GeminiStructuredResponse[Any]


class BaseFinPilotAgent:
    """Base class for all FinPilot specialist agents."""

    def __init__(
        self,
        *,
        agent_id: str,
        display_name: str,
        domain: str = "general",
        description: str,
        system_instruction: str,
        permitted_tools: list[str],
        input_schema: Type[BaseModel],
        output_schema: Type[BaseModel],
        task_complexity: TaskComplexity = TaskComplexity.DEFAULT,
        thinking_level: Optional[ThinkingLevel] = ThinkingLevel.MEDIUM,
        gemini_service: GeminiService,
        tool_registry: ToolRegistry,
    ) -> None:
        self.agent_id = agent_id
        self.display_name = display_name
        self.domain = domain
        self.description = description
        self.system_instruction = system_instruction
        self.permitted_tools = permitted_tools
        self.input_schema = input_schema
        self.output_schema = output_schema
        self.task_complexity = task_complexity
        self.thinking_level = thinking_level
        self.gemini_service = gemini_service
        self.tool_registry = tool_registry

    def _build_grounded_instruction(self, db: Session, organization_id: int) -> str:
        memory_items = fetch_financial_memory(db, organization_id=organization_id)
        memory_block = ""
        if memory_items:
            lines = [f"- [{m['topic']}] {m['content']}" for m in memory_items]
            memory_block = "\n\nBusiness Context (Financial Memory):\n" + "\n".join(lines)
        return (
            f"{self.system_instruction}\n\n"
            "CRITICAL FINANCIAL RULE: Never invent or manually compute totals, taxes, "
            "ratios, or balances when a tool can compute them. Always rely on approved "
            "tools for exact numbers and focus Gemini reasoning on interpretation, "
            "explanation, and actionable guidance."
            f"{memory_block}"
        )

    @staticmethod
    def _log_execution(
        db: Session,
        *,
        organization_id: int,
        user_id: Optional[int],
        agent_id: str,
        model_name: str,
        request_type: str,
        input_tokens: int,
        output_tokens: int,
        total_tokens: int,
        duration_ms: float,
        status: str,
        error_details: Optional[str] = None,
    ) -> None:
        try:
            db.add(
                AgentExecution(
                    organization_id=organization_id,
                    user_id=user_id,
                    agent_id=agent_id,
                    model_name=model_name,
                    request_type=request_type,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=total_tokens,
                    duration_ms=Decimal(str(round(duration_ms, 2))),
                    status=status,
                    error_details=mask_sensitive_text(error_details)[:500]
                    if error_details
                    else None,
                )
            )
            db.commit()
        except Exception:
            db.rollback()

    def run(
        self,
        *,
        payload: dict[str, Any],
        db: Session,
        user_ctx: Optional[UserContext] = None,
        documents: Optional[list[DocumentPart]] = None,
    ) -> AgentExecutionResult:
        """Validate input, enforce tool permissions, execute via GeminiService, and log to DB."""
        validated_input = self.input_schema.model_validate(payload)
        if hasattr(validated_input, "query"):
            sanitize_user_prompt(getattr(validated_input, "query"))

        caller = user_ctx or UserContext()
        user_id_int = int(caller.user_id) if caller.user_id.isdigit() else None
        full_instruction = self._build_grounded_instruction(db, caller.organization_id)
        selected_model = self.gemini_service.select_model(self.task_complexity)
        request_type = "document_extraction" if documents else (
            "tool_calling" if self.permitted_tools else "structured_generation"
        )
        t0 = time.perf_counter()

        try:
            if documents:
                doc_prompt = json.dumps(validated_input.model_dump(mode="json"), indent=2)
                res = self.gemini_service.analyze_document(
                    prompt=doc_prompt,
                    documents=documents,
                    agent_name=self.agent_id,
                    response_schema=self.output_schema,
                    system_instruction=full_instruction,
                    task_complexity=self.task_complexity,
                )
            else:
                prompt_text = (
                    f"Agent Role: {self.display_name}\n"
                    f"Validated Request Input:\n{json.dumps(validated_input.model_dump(mode='json'), indent=2)}"
                )
                prev_id = getattr(validated_input, "previous_interaction_id", None)

                if self.permitted_tools:
                    declarations = self.tool_registry.gemini_declarations(self.permitted_tools)

                    def _execute_tool(
                        tool_name: str, args: dict[str, Any], call_id: str
                    ) -> tuple[Any, Any]:
                        return self.tool_registry.execute(
                            db=db,
                            user_ctx=caller,
                            agent_name=self.agent_id,
                            allowed_tools=self.permitted_tools,
                            tool_name=tool_name,
                            raw_arguments=args,
                            call_id=call_id,
                        )

                    res = self.gemini_service.run_with_tools(
                        prompt=prompt_text,
                        tools=declarations,
                        tool_executor=_execute_tool,
                        agent_name=self.agent_id,
                        system_instruction=full_instruction,
                        response_schema=self.output_schema,
                        task_complexity=self.task_complexity,
                        previous_interaction_id=prev_id,
                        thinking_level=self.thinking_level,
                    )
                else:
                    res = self.gemini_service.generate_structured(
                        prompt=prompt_text,
                        response_schema=self.output_schema,
                        agent_name=self.agent_id,
                        system_instruction=full_instruction,
                        task_complexity=self.task_complexity,
                        previous_interaction_id=prev_id,
                        thinking_level=self.thinking_level,
                    )

            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            usage = res.metadata.usage
            self._log_execution(
                db,
                organization_id=caller.organization_id,
                user_id=user_id_int,
                agent_id=self.agent_id,
                model_name=res.metadata.model,
                request_type=request_type,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                total_tokens=usage.total_tokens,
                duration_ms=duration_ms,
                status="success",
            )
            output_val = res.data if isinstance(res, GeminiStructuredResponse) else res.text
            return AgentExecutionResult(
                agent_id=self.agent_id,
                display_name=self.display_name,
                output=output_val,
                response=res,
            )
        except Exception as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self._log_execution(
                db,
                organization_id=caller.organization_id,
                user_id=user_id_int,
                agent_id=self.agent_id,
                model_name=selected_model,
                request_type=request_type,
                input_tokens=0,
                output_tokens=0,
                total_tokens=0,
                duration_ms=duration_ms,
                status="failed",
                error_details=str(exc),
            )
            raise

    def to_adk_agent(self, db: Session, user_ctx: Optional[UserContext] = None) -> Any:
        """Optional Google ADK LlmAgent bridge for multi-agent ADK orchestration."""
        try:
            from google.adk.agents import LlmAgent
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "google-adk is not installed. Install optional extra `pip install finpilot-ai[adk]`."
            ) from exc

        caller = user_ctx or UserContext()
        model_id = self.gemini_service.select_model(self.task_complexity)
        return LlmAgent(
            name=self.agent_id,
            model=model_id,
            instruction=self._build_grounded_instruction(db, caller.organization_id),
            description=self.description,
        )

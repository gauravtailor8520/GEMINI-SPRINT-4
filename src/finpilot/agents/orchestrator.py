"""Central AI Brain & Finance Copilot orchestrator powered by GeminiService."""

from __future__ import annotations

from typing import Iterator, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from finpilot.agents.base import AgentExecutionResult, BaseFinPilotAgent
from finpilot.agents.catalog import build_agent_catalog
from finpilot.ai.client import GeminiService, get_gemini_service
from finpilot.ai.models import TaskComplexity, ThinkingLevel
from finpilot.security.auth import sanitize_user_prompt
from finpilot.tools.approved_tools import build_default_tool_registry
from finpilot.tools.financial_engine import compute_financial_summary
from finpilot.tools.registry import ToolRegistry, UserContext


class RouteDecision(BaseModel):
    """Structured routing decision made by the Central AI Brain."""

    agent_id: str = Field(description="Exact agent_id from the available catalog.")
    reasoning: str = Field(description="Brief rationale for selecting this specialist.")


class FinPilotBrain:
    """Central AI Brain routing Finance Copilot queries to specialist agents."""

    def __init__(
        self,
        gemini_service: Optional[GeminiService] = None,
        tool_registry: Optional[ToolRegistry] = None,
    ) -> None:
        self.gemini_service = gemini_service or get_gemini_service()
        self.tool_registry = tool_registry or build_default_tool_registry()
        self.agents: dict[str, BaseFinPilotAgent] = build_agent_catalog(
            gemini_service=self.gemini_service,
            tool_registry=self.tool_registry,
        )

    def route_query(self, query: str) -> RouteDecision:
        """Select the best specialist agent for a natural-language financial question."""
        safe_query = sanitize_user_prompt(query)
        catalog_summary = "\n".join(
            f"- {aid} ({agent.domain}): {agent.description}"
            for aid, agent in self.agents.items()
            if aid != "document_intelligence"
        )
        decision = self.gemini_service.generate_structured(
            prompt=(
                f"Route the following user financial request to the single best specialist agent.\n\n"
                f"Available Agents:\n{catalog_summary}\n\n"
                f"User Request: {safe_query}"
            ),
            response_schema=RouteDecision,
            agent_name="central_ai_brain",
            system_instruction=(
                "You are the FinPilot Central AI Brain router. Choose the most accurate "
                "agent_id from the provided list. Default to 'ai_finance_copilot' for "
                "general questions."
            ),
            task_complexity=TaskComplexity.FAST_CONVERSATIONAL,
            thinking_level=ThinkingLevel.LOW,
        )
        chosen = decision.data
        if chosen.agent_id not in self.agents:
            return RouteDecision(
                agent_id="ai_finance_copilot",
                reasoning=f"Fallback to ai_finance_copilot (unknown routed id '{chosen.agent_id}').",
            )
        return chosen

    def ask_copilot(
        self,
        *,
        query: str,
        db: Session,
        user_ctx: Optional[UserContext] = None,
        agent_id: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> tuple[RouteDecision, AgentExecutionResult]:
        """Route (or directly invoke) a specialist agent to answer a Copilot request."""
        safe_query = sanitize_user_prompt(query)
        if agent_id and agent_id in self.agents:
            route = RouteDecision(
                agent_id=agent_id, reasoning="Explicitly selected by caller."
            )
        else:
            route = self.route_query(safe_query)

        agent = self.agents[route.agent_id]
        result = agent.run(
            payload={
                "query": safe_query,
                "previous_interaction_id": previous_interaction_id,
            },
            db=db,
            user_ctx=user_ctx,
        )
        return route, result

    def stream_copilot(
        self,
        *,
        query: str,
        db: Session,
        organization_id: int = 1,
        previous_interaction_id: Optional[str] = None,
    ) -> Iterator[str]:
        """Stream a concise executive response grounded in org-isolated financial summary."""
        safe_query = sanitize_user_prompt(query)
        verified_summary = compute_financial_summary(db, organization_id=organization_id)
        prompt = (
            f"Verified Financial Snapshot (source of truth):\n{verified_summary}\n\n"
            f"User Question: {safe_query}"
        )
        yield from self.gemini_service.stream_text(
            prompt=prompt,
            agent_name="ai_finance_copilot",
            system_instruction=(
                "You are FinPilot Finance Copilot. Answer clearly using only the "
                "verified financial snapshot numbers provided."
            ),
            task_complexity=TaskComplexity.FAST_CONVERSATIONAL,
            previous_interaction_id=previous_interaction_id,
        )

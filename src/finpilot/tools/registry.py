"""Strict tool registry with Pydantic validation and authorization checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Type

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from finpilot.ai.models import ToolCallAudit


class ToolAuthorizationError(PermissionError):
    """Raised when a user or agent is not authorized to invoke an approved tool."""


class ToolValidationError(ValueError):
    """Raised when tool arguments fail strict Pydantic schema validation."""


@dataclass(frozen=True)
class UserContext:
    """Authenticated caller context for authorization and org-isolation checks."""

    user_id: str = "system_demo"
    role: str = "cfo"
    organization_id: int = 1
    permissions: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {
                "finance:read",
                "finance:write",
                "finance:reconcile",
                "finance:report",
                "documents:upload",
                "documents:verify",
                "investigations:write",
                "workflow:execute",
                "workflow:approve_request",
                "workflow:decide",
                "tax:read",
                "audit:read",
            }
        )
    )


@dataclass(frozen=True)
class ApprovedTool:
    """Registered application tool exposed to Gemini via function calling."""

    name: str
    description: str
    args_schema: Type[BaseModel]
    required_permission: str
    handler: Callable[[Session, UserContext, BaseModel, str], dict[str, Any]]

    def to_gemini_declaration(self) -> dict[str, Any]:
        schema = self.args_schema.model_json_schema()
        schema.pop("title", None)
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": schema,
        }


class ToolRegistry:
    """Central registry enforcing schema validation and RBAC on every tool call."""

    def __init__(self) -> None:
        self._tools: dict[str, ApprovedTool] = {}

    def register(self, tool: ApprovedTool) -> None:
        self._tools[tool.name] = tool

    def list_names(self) -> list[str]:
        return sorted(self._tools.keys())

    def get(self, name: str) -> Optional[ApprovedTool]:
        return self._tools.get(name)

    def gemini_declarations(self, allowed_names: list[str]) -> list[dict[str, Any]]:
        declarations: list[dict[str, Any]] = []
        for name in allowed_names:
            tool = self._tools.get(name)
            if tool is not None:
                declarations.append(tool.to_gemini_declaration())
        return declarations

    def execute(
        self,
        *,
        db: Session,
        user_ctx: UserContext,
        agent_name: str,
        allowed_tools: list[str],
        tool_name: str,
        raw_arguments: dict[str, Any],
        call_id: str,
    ) -> tuple[dict[str, Any], ToolCallAudit]:
        """Validate, authorize, and execute an approved tool."""
        if tool_name not in allowed_tools:
            err = f"Agent '{agent_name}' is not permitted to invoke tool '{tool_name}'."
            return (
                {"error": err, "authorized": False},
                ToolCallAudit(
                    tool_name=tool_name,
                    call_id=call_id,
                    arguments=raw_arguments,
                    authorized=False,
                    succeeded=False,
                    error=err,
                ),
            )

        tool = self._tools.get(tool_name)
        if tool is None:
            err = f"Tool '{tool_name}' is not an approved FinPilot tool."
            return (
                {"error": err, "authorized": False},
                ToolCallAudit(
                    tool_name=tool_name,
                    call_id=call_id,
                    arguments=raw_arguments,
                    authorized=False,
                    succeeded=False,
                    error=err,
                ),
            )

        if tool.required_permission not in user_ctx.permissions:
            err = (
                f"User '{user_ctx.user_id}' (role={user_ctx.role}) lacks required "
                f"permission '{tool.required_permission}' for '{tool_name}'."
            )
            return (
                {"error": err, "authorized": False},
                ToolCallAudit(
                    tool_name=tool_name,
                    call_id=call_id,
                    arguments=raw_arguments,
                    authorized=False,
                    succeeded=False,
                    error=err,
                ),
            )

        try:
            validated_args = tool.args_schema.model_validate(raw_arguments)
        except ValidationError as exc:
            err = f"Invalid arguments for '{tool_name}': {exc}"
            return (
                {"error": err, "validated": False},
                ToolCallAudit(
                    tool_name=tool_name,
                    call_id=call_id,
                    arguments=raw_arguments,
                    authorized=True,
                    succeeded=False,
                    error=err,
                ),
            )

        try:
            result = tool.handler(db, user_ctx, validated_args, agent_name)
            return (
                result,
                ToolCallAudit(
                    tool_name=tool_name,
                    call_id=call_id,
                    arguments=validated_args.model_dump(mode="json"),
                    authorized=True,
                    succeeded=True,
                ),
            )
        except Exception as exc:
            err = f"Tool execution error in '{tool_name}': {exc}"
            return (
                {"error": err},
                ToolCallAudit(
                    tool_name=tool_name,
                    call_id=call_id,
                    arguments=validated_args.model_dump(mode="json"),
                    authorized=True,
                    succeeded=False,
                    error=err,
                ),
            )

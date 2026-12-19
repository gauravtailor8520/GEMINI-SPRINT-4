"""Data models for the centralized Gemini AI integration layer."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class TaskComplexity(str, Enum):
    """Task complexity profiles mapped to configured Gemini models."""

    DEFAULT = "default"
    COMPLEX_REASONING = "complex_reasoning"
    FAST_CONVERSATIONAL = "fast_conversational"
    DOCUMENT_EXTRACTION = "document_extraction"
    SUMMARIZATION = "summarization"


class ThinkingLevel(str, Enum):
    """Supported Gemini 4 thinking levels (note: 'minimal' is unsupported on Gemini 4)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"


class TokenUsage(BaseModel):
    """Token counts extracted from Gemini Interactions API usage metadata."""

    input_tokens: int = 0
    output_tokens: int = 0
    thought_tokens: int = 0
    cached_tokens: int = 0
    tool_use_tokens: int = 0
    total_tokens: int = 0


class ToolCallAudit(BaseModel):
    """Audit record of a tool executed during an interaction."""

    tool_name: str
    call_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    authorized: bool = True
    succeeded: bool = True
    error: Optional[str] = None


class AIResponseMetadata(BaseModel):
    """Full provenance, cost, and reliability metadata for every Gemini call."""

    provider: Literal["gemini_api", "vertex_ai"]
    model: str
    requested_model: str
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    agent_name: str
    interaction_id: Optional[str] = None
    latency_ms: float = 0.0
    cached: bool = False
    usage: TokenUsage = Field(default_factory=TokenUsage)
    estimated_cost_usd: float = 0.0
    tool_calls: list[ToolCallAudit] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GeminiTextResponse(BaseModel):
    """Standard text response from GeminiService."""

    text: str
    metadata: AIResponseMetadata


class GeminiStructuredResponse(BaseModel, Generic[T]):
    """Typed structured output response validated against a Pydantic schema."""

    data: T
    raw_json: str
    metadata: AIResponseMetadata


class DocumentPart(BaseModel):
    """Multimodal document or image payload passed to GeminiService."""

    kind: Literal["document", "image"] = "document"
    mime_type: str
    data_bytes: Optional[bytes] = None
    file_path: Optional[str] = None
    uri: Optional[str] = None


class AgentUsageStats(BaseModel):
    """Aggregated token and cost statistics for a single agent."""

    agent_name: str
    requests: int = 0
    failures: int = 0
    cache_hits: int = 0
    fallback_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    thought_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0


class FailedRequestRecord(BaseModel):
    """Record of a failed Gemini API request for observability."""

    agent_name: str
    model: str
    provider: str
    error_type: str
    error_message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UsageDashboardSummary(BaseModel):
    """Global and per-agent usage dashboard payload."""

    total_requests: int = 0
    total_failures: int = 0
    total_cache_hits: int = 0
    total_fallbacks: int = 0
    total_tokens: int = 0
    total_estimated_cost_usd: float = 0.0
    by_agent: dict[str, AgentUsageStats] = Field(default_factory=dict)
    recent_failures: list[FailedRequestRecord] = Field(default_factory=list)

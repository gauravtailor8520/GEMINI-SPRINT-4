"""Centralized Google Gemini AI Service for FinPilot AI.

All specialized AI agents MUST route requests through `GeminiService` instead of
instantiating separate SDK clients or hardcoding API keys/models.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterator, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from finpilot.ai.cost_tracker import (
    CostAndUsageTracker,
    RateLimitExceededError,
    SafeTTLCache,
    SlidingWindowRateLimiter,
)
from finpilot.ai.models import (
    AIResponseMetadata,
    DocumentPart,
    GeminiStructuredResponse,
    GeminiTextResponse,
    TaskComplexity,
    ThinkingLevel,
    TokenUsage,
    ToolCallAudit,
    UsageDashboardSummary,
)
from finpilot.config import Settings, get_settings

logger = logging.getLogger("finpilot.ai.gemini")

TModel = TypeVar("TModel", bound=BaseModel)

# Tool executor callback signature:
# (tool_name: str, arguments: dict[str, Any], call_id: str) -> tuple[Any, ToolCallAudit]
ToolExecutor = Callable[[str, dict[str, Any], str], tuple[Any, ToolCallAudit]]


class GeminiServiceError(RuntimeError):
    """Raised when the centralized Gemini service cannot complete a request."""


class GeminiService:
    """Reusable, centralized Google Gemini API integration layer."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        *,
        sdk_client: Optional[Any] = None,
        tracker: Optional[CostAndUsageTracker] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._sdk_client = sdk_client
        self.tracker = tracker or CostAndUsageTracker()
        self._rate_limiter = SlidingWindowRateLimiter(
            self.settings.gemini_rate_limit_rpm
        )
        self._cache = SafeTTLCache(
            ttl_seconds=(
                self.settings.gemini_cache_ttl_seconds
                if self.settings.gemini_enable_cache
                else 0
            )
        )

    def _get_client(self) -> Any:
        """Lazily construct and reuse the single official google-genai Client."""
        if self._sdk_client is not None:
            return self._sdk_client

        try:
            from google import genai
        except ImportError as exc:  # pragma: no cover
            raise GeminiServiceError(
                "google-genai SDK is not installed. Run `pip install -r requirements.txt`."
            ) from exc

        timeout_ms = int(self.settings.gemini_timeout_seconds * 1000)
        http_options = {"timeout": timeout_ms}

        if self.settings.ai_provider_mode == "vertex_ai":
            if not self.settings.gcp_project_id:
                raise GeminiServiceError(
                    "AI_PROVIDER_MODE=vertex_ai requires GCP_PROJECT_ID to be configured."
                )
            logger.info(
                "Initializing centralized Gemini client in Vertex AI mode (project=%s, location=%s).",
                self.settings.gcp_project_id,
                self.settings.gcp_location,
            )
            self._sdk_client = genai.Client(
                vertexai=True,
                project=self.settings.gcp_project_id,
                location=self.settings.gcp_location,
                http_options=http_options,
            )
            return self._sdk_client

        if not self.settings.gemini_api_key:
            raise GeminiServiceError(
                "GEMINI_API_KEY is not configured. Obtain a key from "
                "https://aistudio.google.com/apikey and set GEMINI_API_KEY in your .env file."
            )

        logger.info("Initializing centralized Gemini client in Gemini API mode.")
        self._sdk_client = genai.Client(
            api_key=self.settings.gemini_api_key,
            http_options=http_options,
        )
        return self._sdk_client

    def select_model(
        self,
        task_complexity: TaskComplexity = TaskComplexity.DEFAULT,
        override_model: Optional[str] = None,
    ) -> str:
        """Select a configured Gemini model based on task complexity."""
        if override_model:
            return override_model
        return self.settings.resolve_model_for_task(task_complexity.value)

    @staticmethod
    def _extract_usage(interaction: Any) -> TokenUsage:
        usage_obj = getattr(interaction, "usage", None)
        if usage_obj is None:
            return TokenUsage()
        return TokenUsage(
            input_tokens=int(getattr(usage_obj, "total_input_tokens", 0) or 0),
            output_tokens=int(getattr(usage_obj, "total_output_tokens", 0) or 0),
            thought_tokens=int(getattr(usage_obj, "total_thought_tokens", 0) or 0),
            cached_tokens=int(getattr(usage_obj, "total_cached_tokens", 0) or 0),
            tool_use_tokens=int(getattr(usage_obj, "total_tool_use_tokens", 0) or 0),
            total_tokens=int(getattr(usage_obj, "total_tokens", 0) or 0),
        )

    @staticmethod
    def _build_generation_config(
        thinking_level: Optional[ThinkingLevel],
        max_output_tokens: Optional[int],
    ) -> Optional[dict[str, Any]]:
        cfg: dict[str, Any] = {}
        if thinking_level is not None:
            cfg["thinking_level"] = thinking_level.value
        if max_output_tokens is not None:
            cfg["max_output_tokens"] = max_output_tokens
        return cfg or None

    @staticmethod
    def _is_retryable_error(exc: Exception) -> bool:
        if isinstance(exc, (RateLimitExceededError, ValidationError)):
            return False
        msg = str(exc).lower()
        retry_markers = (
            "429",
            "500",
            "502",
            "503",
            "504",
            "timeout",
            "timed out",
            "rate limit",
            "quota",
            "temporarily unavailable",
            "resource exhausted",
            "connection",
        )
        return any(marker in msg for marker in retry_markers)

    def _invoke_with_retry_and_fallback(
        self,
        *,
        agent_name: str,
        model: str,
        payload_kwargs: dict[str, Any],
        allow_fallback: bool = True,
    ) -> tuple[Any, str, bool, Optional[str]]:
        """Execute client.interactions.create with retries, backoff, and logged fallback."""
        client = self._get_client()
        max_retries = max(1, self.settings.gemini_max_retries)
        base_delay = self.settings.gemini_retry_base_delay_seconds

        last_exc: Optional[Exception] = None
        for attempt in range(max_retries):
            try:
                self._rate_limiter.acquire()
                interaction = client.interactions.create(model=model, **payload_kwargs)
                return interaction, model, False, None
            except Exception as exc:
                last_exc = exc
                self.tracker.record_failure(
                    agent_name=agent_name,
                    model=model,
                    provider=self.settings.ai_provider_mode,
                    exc=exc,
                )
                logger.warning(
                    "Gemini request failed (agent=%s, provider=%s, model=%s, attempt=%d/%d): %s",
                    agent_name,
                    self.settings.ai_provider_mode,
                    model,
                    attempt + 1,
                    max_retries,
                    exc,
                )
                if attempt + 1 < max_retries and self._is_retryable_error(exc):
                    sleep_for = base_delay * (2**attempt)
                    time.sleep(sleep_for)
                else:
                    break

        fallback_model = self.settings.gemini_fallback_model
        if allow_fallback and fallback_model and fallback_model != model:
            reason = f"Primary model '{model}' failed: {last_exc}"
            logger.warning(
                "Switching to configured fallback model (agent=%s, provider=%s, "
                "primary_model=%s, fallback_model=%s, reason=%s)",
                agent_name,
                self.settings.ai_provider_mode,
                model,
                fallback_model,
                reason,
            )
            try:
                self._rate_limiter.acquire()
                interaction = client.interactions.create(
                    model=fallback_model, **payload_kwargs
                )
                return interaction, fallback_model, True, reason
            except Exception as fb_exc:
                self.tracker.record_failure(
                    agent_name=agent_name,
                    model=fallback_model,
                    provider=self.settings.ai_provider_mode,
                    exc=fb_exc,
                )
                raise GeminiServiceError(
                    f"Both primary model '{model}' and fallback model '{fallback_model}' failed. "
                    f"Primary error: {last_exc}; Fallback error: {fb_exc}"
                ) from fb_exc

        raise GeminiServiceError(
            f"Gemini request failed for model '{model}': {last_exc}"
        ) from last_exc

    def verify_connection(self, agent_name: str = "system_health") -> dict[str, Any]:
        """Verify live connectivity to Google Gemini API with a minimal test request."""
        model = self.select_model(TaskComplexity.FAST_CONVERSATIONAL)
        try:
            response = self.generate_text(
                prompt="Reply with the single word OK to confirm connectivity.",
                agent_name=agent_name,
                system_instruction="You are a connectivity health probe. Reply concisely.",
                task_complexity=TaskComplexity.FAST_CONVERSATIONAL,
                thinking_level=ThinkingLevel.LOW,
                max_output_tokens=64,
                use_cache=False,
            )
            return {
                "connected": True,
                "provider": response.metadata.provider,
                "model": response.metadata.model,
                "fallback_used": response.metadata.fallback_used,
                "latency_ms": response.metadata.latency_ms,
                "reply": response.text.strip(),
            }
        except Exception as exc:
            return {
                "connected": False,
                "provider": self.settings.ai_provider_mode,
                "model": model,
                "error": str(exc),
            }

    def generate_text(
        self,
        *,
        prompt: str | list[dict[str, Any]],
        agent_name: str,
        system_instruction: Optional[str] = None,
        task_complexity: TaskComplexity = TaskComplexity.DEFAULT,
        model_override: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
        thinking_level: Optional[ThinkingLevel] = None,
        max_output_tokens: Optional[int] = None,
        use_cache: bool = True,
    ) -> GeminiTextResponse:
        """Generate text or answer financial questions through the centralized client."""
        target_model = self.select_model(task_complexity, model_override)
        gen_cfg = self._build_generation_config(thinking_level, max_output_tokens)

        cache_eligible = (
            use_cache
            and self.settings.gemini_enable_cache
            and previous_interaction_id is None
            and isinstance(prompt, str)
        )
        cache_key = ""
        if cache_eligible:
            cache_key = self._cache.build_key(
                {
                    "op": "text",
                    "model": target_model,
                    "system": system_instruction,
                    "prompt": prompt,
                    "gen_cfg": gen_cfg,
                }
            )
            cached_text = self._cache.get(cache_key)
            if cached_text is not None:
                self.tracker.record_success(
                    agent_name=agent_name,
                    model=target_model,
                    usage=TokenUsage(),
                    cached=True,
                )
                return GeminiTextResponse(
                    text=cached_text,
                    metadata=AIResponseMetadata(
                        provider=self.settings.ai_provider_mode,
                        model=target_model,
                        requested_model=target_model,
                        agent_name=agent_name,
                        cached=True,
                    ),
                )

        payload: dict[str, Any] = {"input": prompt}
        if system_instruction:
            payload["system_instruction"] = system_instruction
        if previous_interaction_id:
            payload["previous_interaction_id"] = previous_interaction_id
        if gen_cfg:
            payload["generation_config"] = gen_cfg

        start = time.perf_counter()
        interaction, used_model, fallback_used, fallback_reason = (
            self._invoke_with_retry_and_fallback(
                agent_name=agent_name,
                model=target_model,
                payload_kwargs=payload,
            )
        )
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        text = (getattr(interaction, "output_text", None) or "").strip()
        usage = self._extract_usage(interaction)
        cost = self.tracker.record_success(
            agent_name=agent_name,
            model=used_model,
            usage=usage,
            cached=False,
            fallback_used=fallback_used,
        )

        if cache_eligible and text:
            self._cache.set(cache_key, text)

        return GeminiTextResponse(
            text=text,
            metadata=AIResponseMetadata(
                provider=self.settings.ai_provider_mode,
                model=used_model,
                requested_model=target_model,
                fallback_used=fallback_used,
                fallback_reason=fallback_reason,
                agent_name=agent_name,
                interaction_id=getattr(interaction, "id", None),
                latency_ms=latency_ms,
                cached=False,
                usage=usage,
                estimated_cost_usd=cost,
            ),
        )

    @staticmethod
    def _strip_json_fences(raw: str) -> str:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return text

    def generate_structured(
        self,
        *,
        prompt: str | list[dict[str, Any]],
        response_schema: Type[TModel],
        agent_name: str,
        system_instruction: Optional[str] = None,
        task_complexity: TaskComplexity = TaskComplexity.DEFAULT,
        model_override: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
        thinking_level: Optional[ThinkingLevel] = None,
        max_output_tokens: Optional[int] = None,
    ) -> GeminiStructuredResponse[TModel]:
        """Generate and strictly validate structured JSON output against a Pydantic model."""
        target_model = self.select_model(task_complexity, model_override)
        gen_cfg = self._build_generation_config(thinking_level, max_output_tokens)

        payload: dict[str, Any] = {
            "input": prompt,
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": response_schema.model_json_schema(),
            },
        }
        if system_instruction:
            payload["system_instruction"] = system_instruction
        if previous_interaction_id:
            payload["previous_interaction_id"] = previous_interaction_id
        if gen_cfg:
            payload["generation_config"] = gen_cfg

        start = time.perf_counter()
        interaction, used_model, fallback_used, fallback_reason = (
            self._invoke_with_retry_and_fallback(
                agent_name=agent_name,
                model=target_model,
                payload_kwargs=payload,
            )
        )
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        raw_text = self._strip_json_fences(
            getattr(interaction, "output_text", None) or ""
        )

        try:
            validated = response_schema.model_validate_json(raw_text)
        except ValidationError as exc:
            self.tracker.record_failure(
                agent_name=agent_name,
                model=used_model,
                provider=self.settings.ai_provider_mode,
                exc=exc,
            )
            raise GeminiServiceError(
                f"Structured output validation failed for {response_schema.__name__}: {exc}"
            ) from exc

        usage = self._extract_usage(interaction)
        cost = self.tracker.record_success(
            agent_name=agent_name,
            model=used_model,
            usage=usage,
            fallback_used=fallback_used,
        )

        return GeminiStructuredResponse[TModel](
            data=validated,
            raw_json=raw_text,
            metadata=AIResponseMetadata(
                provider=self.settings.ai_provider_mode,
                model=used_model,
                requested_model=target_model,
                fallback_used=fallback_used,
                fallback_reason=fallback_reason,
                agent_name=agent_name,
                interaction_id=getattr(interaction, "id", None),
                latency_ms=latency_ms,
                usage=usage,
                estimated_cost_usd=cost,
            ),
        )

    def _build_document_input(
        self, prompt: str, documents: list[DocumentPart]
    ) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = []
        for doc in documents:
            if doc.uri:
                parts.append(
                    {"type": doc.kind, "uri": doc.uri, "mime_type": doc.mime_type}
                )
            else:
                raw_bytes = doc.data_bytes
                if raw_bytes is None and doc.file_path:
                    raw_bytes = Path(doc.file_path).read_bytes()
                if raw_bytes is None:
                    raise GeminiServiceError(
                        "DocumentPart must supply uri, data_bytes, or file_path."
                    )
                # Use Files API for large payloads (>10 MB) when running live client
                if len(raw_bytes) > 10 * 1024 * 1024 and doc.file_path:
                    uploaded = self._get_client().files.upload(
                        file=doc.file_path,
                        config={"mime_type": doc.mime_type},
                    )
                    parts.append(
                        {
                            "type": doc.kind,
                            "uri": uploaded.uri,
                            "mime_type": uploaded.mime_type,
                        }
                    )
                else:
                    parts.append(
                        {
                            "type": doc.kind,
                            "data": base64.b64encode(raw_bytes).decode("utf-8"),
                            "mime_type": doc.mime_type,
                        }
                    )
        parts.append({"type": "text", "text": prompt})
        return parts

    def analyze_document(
        self,
        *,
        prompt: str,
        documents: list[DocumentPart],
        agent_name: str,
        response_schema: Optional[Type[TModel]] = None,
        system_instruction: Optional[str] = None,
        task_complexity: TaskComplexity = TaskComplexity.DOCUMENT_EXTRACTION,
    ) -> GeminiTextResponse | GeminiStructuredResponse[TModel]:
        """Analyze PDFs, images, invoices, receipts, bank statements, or contracts."""
        input_parts = self._build_document_input(prompt, documents)
        if response_schema is not None:
            return self.generate_structured(
                prompt=input_parts,
                response_schema=response_schema,
                agent_name=agent_name,
                system_instruction=system_instruction,
                task_complexity=task_complexity,
            )
        return self.generate_text(
            prompt=input_parts,
            agent_name=agent_name,
            system_instruction=system_instruction,
            task_complexity=task_complexity,
            use_cache=False,
        )

    def run_with_tools(
        self,
        *,
        prompt: str,
        tools: list[dict[str, Any]],
        tool_executor: ToolExecutor,
        agent_name: str,
        system_instruction: Optional[str] = None,
        response_schema: Optional[Type[TModel]] = None,
        task_complexity: TaskComplexity = TaskComplexity.COMPLEX_REASONING,
        model_override: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
        thinking_level: Optional[ThinkingLevel] = None,
        max_tool_rounds: int = 6,
    ) -> GeminiTextResponse | GeminiStructuredResponse[TModel]:
        """Execute a Gemini function-calling loop with strict tool validation & auth."""
        target_model = self.select_model(task_complexity, model_override)
        gen_cfg = self._build_generation_config(thinking_level, None)

        total_usage = TokenUsage()
        total_cost = 0.0
        tool_audits: list[ToolCallAudit] = []
        used_model = target_model
        fallback_used = False
        fallback_reason: Optional[str] = None
        current_input: Any = prompt
        prev_id = previous_interaction_id

        start = time.perf_counter()
        interaction: Any = None

        for round_idx in range(max_tool_rounds):
            payload: dict[str, Any] = {
                "input": current_input,
                "tools": tools,
            }
            if system_instruction:
                payload["system_instruction"] = system_instruction
            if prev_id:
                payload["previous_interaction_id"] = prev_id
            if gen_cfg:
                payload["generation_config"] = gen_cfg
            # Apply structured response_format only when final answer is expected or
            # after tool execution if schema provided. Passing response_format alongside
            # tools works across Gemini 4, and we validate final text at loop exit.
            if response_schema is not None and round_idx > 0:
                payload["response_format"] = {
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": response_schema.model_json_schema(),
                }

            interaction, used_model, fb_used, fb_reason = (
                self._invoke_with_retry_and_fallback(
                    agent_name=agent_name,
                    model=target_model,
                    payload_kwargs=payload,
                )
            )
            if fb_used:
                fallback_used = True
                fallback_reason = fb_reason

            step_usage = self._extract_usage(interaction)
            total_usage.input_tokens += step_usage.input_tokens
            total_usage.output_tokens += step_usage.output_tokens
            total_usage.thought_tokens += step_usage.thought_tokens
            total_usage.tool_use_tokens += step_usage.tool_use_tokens
            total_usage.total_tokens += step_usage.total_tokens
            total_cost += self.tracker.record_success(
                agent_name=agent_name,
                model=used_model,
                usage=step_usage,
                fallback_used=fb_used,
            )

            prev_id = getattr(interaction, "id", None)
            steps = getattr(interaction, "steps", None) or []
            function_calls = [
                s for s in steps if getattr(s, "type", None) == "function_call"
            ]

            if not function_calls:
                break

            function_results: list[dict[str, Any]] = []
            for call in function_calls:
                call_name = getattr(call, "name", "")
                call_id = getattr(call, "id", "")
                raw_args = getattr(call, "arguments", None) or {}
                if isinstance(raw_args, str):
                    raw_args = json.loads(raw_args)

                output_obj, audit = tool_executor(call_name, dict(raw_args), call_id)
                tool_audits.append(audit)
                function_results.append(
                    {
                        "type": "function_result",
                        "name": call_name,
                        "call_id": call_id,
                        "result": [
                            {"type": "text", "text": json.dumps(output_obj, default=str)}
                        ],
                    }
                )
            current_input = function_results

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        raw_text = (getattr(interaction, "output_text", None) or "").strip()

        metadata = AIResponseMetadata(
            provider=self.settings.ai_provider_mode,
            model=used_model,
            requested_model=target_model,
            fallback_used=fallback_used,
            fallback_reason=fallback_reason,
            agent_name=agent_name,
            interaction_id=getattr(interaction, "id", None),
            latency_ms=latency_ms,
            usage=total_usage,
            estimated_cost_usd=round(total_cost, 8),
            tool_calls=tool_audits,
        )

        if response_schema is not None:
            cleaned = self._strip_json_fences(raw_text)
            try:
                validated = response_schema.model_validate_json(cleaned)
            except ValidationError:
                # One structured-formatting pass using the gathered context if the model
                # returned narrative prose on the final tool-calling turn.
                formatted = self.generate_structured(
                    prompt=(
                        "Convert the following verified analysis into the required JSON schema. "
                        "Do not alter any calculated numbers.\n\n" + raw_text
                    ),
                    response_schema=response_schema,
                    agent_name=agent_name,
                    system_instruction=system_instruction,
                    task_complexity=TaskComplexity.FAST_CONVERSATIONAL,
                )
                formatted.metadata.tool_calls = tool_audits
                return formatted

            return GeminiStructuredResponse[TModel](
                data=validated,
                raw_json=cleaned,
                metadata=metadata,
            )

        return GeminiTextResponse(text=raw_text, metadata=metadata)

    def stream_text(
        self,
        *,
        prompt: str,
        agent_name: str,
        system_instruction: Optional[str] = None,
        task_complexity: TaskComplexity = TaskComplexity.FAST_CONVERSATIONAL,
        previous_interaction_id: Optional[str] = None,
    ) -> Iterator[str]:
        """Stream incremental text deltas from Gemini Interactions API."""
        client = self._get_client()
        model = self.select_model(task_complexity)
        self._rate_limiter.acquire()

        payload: dict[str, Any] = {
            "input": prompt,
            "stream": True,
        }
        if system_instruction:
            payload["system_instruction"] = system_instruction
        if previous_interaction_id:
            payload["previous_interaction_id"] = previous_interaction_id

        try:
            stream = client.interactions.create(model=model, **payload)
            for event in stream:
                event_type = getattr(event, "event_type", None)
                if event_type == "step.delta":
                    delta = getattr(event, "delta", None)
                    if getattr(delta, "type", None) == "text":
                        chunk = getattr(delta, "text", "") or ""
                        if chunk:
                            yield chunk
                elif event_type == "interaction.completed":
                    interaction = getattr(event, "interaction", None)
                    usage = self._extract_usage(interaction)
                    self.tracker.record_success(
                        agent_name=agent_name,
                        model=model,
                        usage=usage,
                    )
        except Exception as exc:
            self.tracker.record_failure(
                agent_name=agent_name,
                model=model,
                provider=self.settings.ai_provider_mode,
                exc=exc,
            )
            raise GeminiServiceError(f"Streaming failed for model '{model}': {exc}") from exc

    def usage_dashboard(self) -> UsageDashboardSummary:
        """Return aggregated token, cost, cache, fallback, and error telemetry."""
        return self.tracker.summary()


@lru_cache(maxsize=1)
def get_gemini_service() -> GeminiService:
    """Return the shared singleton GeminiService instance."""
    return GeminiService(settings=get_settings())

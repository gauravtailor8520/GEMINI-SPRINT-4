"""Tests for the centralized GeminiService: retries, fallback logging, caching, structured output, and tool loop."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel

from finpilot.ai.client import GeminiService, GeminiServiceError
from finpilot.ai.models import DocumentPart, TaskComplexity, ToolCallAudit
from finpilot.config import Settings


class SampleSchema(BaseModel):
    answer: str
    score: int


class _FakeInteractions:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        next_item = self._responses.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return next_item


class _FakeSDKClient:
    def __init__(self, responses: list[Any]) -> None:
        self.interactions = _FakeInteractions(responses)


def _make_interaction(
    *,
    interaction_id: str = "int_1",
    output_text: str = "OK",
    steps: list[Any] | None = None,
    input_tokens: int = 100,
    output_tokens: int = 25,
) -> Any:
    return SimpleNamespace(
        id=interaction_id,
        output_text=output_text,
        steps=steps or [],
        usage=SimpleNamespace(
            total_input_tokens=input_tokens,
            total_output_tokens=output_tokens,
            total_thought_tokens=10,
            total_cached_tokens=0,
            total_tool_use_tokens=0,
            total_tokens=input_tokens + output_tokens + 10,
        ),
    )


def _test_settings() -> Settings:
    return Settings(
        GEMINI_API_KEY="test-key",
        GEMINI_MODEL="gemini-4-hydrogen",
        GEMINI_FALLBACK_MODEL="gemini-3.5-flash-lite",
        GEMINI_REASONING_MODEL="gemini-4-neon",
        GEMINI_FAST_MODEL="gemini-3.5-flash-lite",
        GEMINI_MAX_RETRIES=2,
        GEMINI_RETRY_BASE_DELAY_SECONDS=0.0,
        GEMINI_ENABLE_CACHE=True,
    )


def test_model_selection_from_config() -> None:
    svc = GeminiService(settings=_test_settings(), sdk_client=_FakeSDKClient([]))
    assert svc.select_model(TaskComplexity.DEFAULT) == "gemini-4-hydrogen"
    assert svc.select_model(TaskComplexity.COMPLEX_REASONING) == "gemini-4-neon"
    assert svc.select_model(TaskComplexity.FAST_CONVERSATIONAL) == "gemini-3.5-flash-lite"


def test_text_generation_caching_and_usage_tracking() -> None:
    fake_sdk = _FakeSDKClient([_make_interaction(output_text="Net margin is 42.19%.")])
    svc = GeminiService(settings=_test_settings(), sdk_client=fake_sdk)

    res1 = svc.generate_text(prompt="What is net margin?", agent_name="ai_cfo")
    res2 = svc.generate_text(prompt="What is net margin?", agent_name="ai_cfo")

    assert res1.text == "Net margin is 42.19%."
    assert res1.metadata.cached is False
    assert res2.metadata.cached is True
    assert len(fake_sdk.interactions.calls) == 1

    dashboard = svc.usage_dashboard()
    assert dashboard.total_requests == 2
    assert dashboard.total_cache_hits == 1
    assert dashboard.by_agent["ai_cfo"].input_tokens == 100


def test_retry_and_logged_fallback_on_transient_failure(caplog: pytest.LogCaptureFixture) -> None:
    fake_sdk = _FakeSDKClient(
        [
            RuntimeError("429 quota exceeded"),
            RuntimeError("503 temporarily unavailable"),
            _make_interaction(output_text="Recovered on fallback"),
        ]
    )
    svc = GeminiService(settings=_test_settings(), sdk_client=fake_sdk)

    with caplog.at_level("WARNING"):
        res = svc.generate_text(
            prompt="Analyze Q4",
            agent_name="ai_financial_analyst",
            use_cache=False,
        )

    assert res.text == "Recovered on fallback"
    assert res.metadata.fallback_used is True
    assert res.metadata.model == "gemini-3.5-flash-lite"
    assert res.metadata.requested_model == "gemini-4-hydrogen"
    assert "Switching to configured fallback model" in caplog.text


def test_structured_output_validation() -> None:
    valid_json = json.dumps({"answer": "Healthy liquidity", "score": 92})
    fake_sdk = _FakeSDKClient([_make_interaction(output_text=valid_json)])
    svc = GeminiService(settings=_test_settings(), sdk_client=fake_sdk)

    res = svc.generate_structured(
        prompt="Score liquidity",
        response_schema=SampleSchema,
        agent_name="risk_intelligence",
    )
    assert res.data.answer == "Healthy liquidity"
    assert res.data.score == 92


def test_structured_output_rejects_invalid_json() -> None:
    fake_sdk = _FakeSDKClient([_make_interaction(output_text="not valid json")])
    svc = GeminiService(settings=_test_settings(), sdk_client=fake_sdk)

    with pytest.raises(GeminiServiceError, match="Structured output validation failed"):
        svc.generate_structured(
            prompt="Score liquidity",
            response_schema=SampleSchema,
            agent_name="risk_intelligence",
        )


def test_function_calling_loop_executes_tool_and_chains_interaction() -> None:
    call_step = SimpleNamespace(
        type="function_call",
        id="call_123",
        name="get_financial_summary",
        arguments={"start_date": "2026-10-01"},
    )
    first = _make_interaction(interaction_id="int_step1", output_text="", steps=[call_step])
    second = _make_interaction(
        interaction_id="int_step2",
        output_text=json.dumps({"answer": "Revenue is 105000.00", "score": 95}),
    )
    fake_sdk = _FakeSDKClient([first, second])
    svc = GeminiService(settings=_test_settings(), sdk_client=fake_sdk)

    executed: list[tuple[str, dict[str, Any], str]] = []

    def _executor(name: str, args: dict[str, Any], call_id: str):
        executed.append((name, args, call_id))
        return {"revenue_usd": "105000.00"}, ToolCallAudit(
            tool_name=name,
            call_id=call_id,
            arguments=args,
            authorized=True,
            succeeded=True,
            error=None,
        )

    res = svc.run_with_tools(
        prompt="Summarize revenue",
        tools=[{"type": "function", "name": "get_financial_summary", "parameters": {}}],
        tool_executor=_executor,
        agent_name="ai_cfo",
        response_schema=SampleSchema,
    )

    assert len(executed) == 1
    assert executed[0] == ("get_financial_summary", {"start_date": "2026-10-01"}, "call_123")
    assert fake_sdk.interactions.calls[1]["previous_interaction_id"] == "int_step1"
    assert res.data.score == 95


def test_document_analysis_encodes_inline_bytes() -> None:
    fake_sdk = _FakeSDKClient(
        [_make_interaction(output_text=json.dumps({"answer": "Invoice parsed", "score": 100}))]
    )
    svc = GeminiService(settings=_test_settings(), sdk_client=fake_sdk)

    res = svc.analyze_document(
        prompt="Extract invoice",
        documents=[
            DocumentPart(
                kind="document",
                mime_type="application/pdf",
                data_bytes=b"%PDF-1.4 mock",
            )
        ],
        agent_name="document_intelligence",
        response_schema=SampleSchema,
    )

    sent_input = fake_sdk.interactions.calls[0]["input"]
    assert sent_input[0]["type"] == "document"
    assert sent_input[0]["mime_type"] == "application/pdf"
    assert res.data.answer == "Invoice parsed"

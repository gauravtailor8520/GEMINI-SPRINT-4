"""Token usage tracking, cost estimation, rate limiting, and safe request caching."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import deque
from typing import Any, Optional

from finpilot.ai.models import (
    AgentUsageStats,
    FailedRequestRecord,
    TokenUsage,
    UsageDashboardSummary,
)

# Indicative USD per 1M tokens for cost estimation & budgeting dashboards.
# Unknown models fall back to default balanced rates.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-4-carbon": (2.50, 15.00),
    "gemini-4-neon": (1.25, 10.00),
    "gemini-4-hydrogen": (0.30, 2.50),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.075, 0.30),
}
DEFAULT_PRICING_PER_1M = (0.30, 2.50)


class RateLimitExceededError(RuntimeError):
    """Raised when the local sliding-window rate limiter rejects a request."""


class SlidingWindowRateLimiter:
    """Thread-safe requests-per-minute limiter."""

    def __init__(self, max_requests_per_minute: int) -> None:
        self.max_requests_per_minute = max_requests_per_minute
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        if self.max_requests_per_minute <= 0:
            return
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            while self._timestamps and self._timestamps[0] < cutoff:
                self._timestamps.popleft()
            if len(self._timestamps) >= self.max_requests_per_minute:
                raise RateLimitExceededError(
                    f"Rate limit exceeded: max {self.max_requests_per_minute} requests/minute."
                )
            self._timestamps.append(now)


class SafeTTLCache:
    """In-memory TTL cache for deterministic, tool-free, single-turn Gemini prompts."""

    def __init__(self, ttl_seconds: int = 300, max_entries: int = 256) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def build_key(payload: dict[str, Any]) -> str:
        serialized = json.dumps(payload, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        if self.ttl_seconds <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        if self.ttl_seconds <= 0:
            return
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self.max_entries:
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                del self._store[oldest_key]
            self._store[key] = (now + self.ttl_seconds, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


class CostAndUsageTracker:
    """Tracks per-agent and global token consumption, costs, fallbacks, and failures."""

    def __init__(self, max_failure_history: int = 50) -> None:
        self._lock = threading.Lock()
        self._by_agent: dict[str, AgentUsageStats] = {}
        self._recent_failures: deque[FailedRequestRecord] = deque(
            maxlen=max_failure_history
        )

    @staticmethod
    def estimate_cost_usd(model: str, usage: TokenUsage) -> float:
        in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, DEFAULT_PRICING_PER_1M)
        billable_output = usage.output_tokens + usage.thought_tokens
        cost = (usage.input_tokens / 1_000_000.0) * in_rate + (
            billable_output / 1_000_000.0
        ) * out_rate
        return round(cost, 8)

    def record_success(
        self,
        agent_name: str,
        model: str,
        usage: TokenUsage,
        *,
        cached: bool = False,
        fallback_used: bool = False,
    ) -> float:
        cost = 0.0 if cached else self.estimate_cost_usd(model, usage)
        with self._lock:
            stats = self._by_agent.setdefault(
                agent_name, AgentUsageStats(agent_name=agent_name)
            )
            stats.requests += 1
            if cached:
                stats.cache_hits += 1
            if fallback_used:
                stats.fallback_count += 1
            if not cached:
                stats.input_tokens += usage.input_tokens
                stats.output_tokens += usage.output_tokens
                stats.thought_tokens += usage.thought_tokens
                stats.total_tokens += usage.total_tokens
                stats.estimated_cost_usd = round(stats.estimated_cost_usd + cost, 8)
        return cost

    def record_failure(
        self,
        agent_name: str,
        model: str,
        provider: str,
        exc: Exception,
    ) -> None:
        with self._lock:
            stats = self._by_agent.setdefault(
                agent_name, AgentUsageStats(agent_name=agent_name)
            )
            stats.failures += 1
            self._recent_failures.append(
                FailedRequestRecord(
                    agent_name=agent_name,
                    model=model,
                    provider=provider,
                    error_type=type(exc).__name__,
                    error_message=str(exc)[:500],
                )
            )

    def summary(self) -> UsageDashboardSummary:
        with self._lock:
            agents_copy = {k: v.model_copy() for k, v in self._by_agent.items()}
            failures_copy = list(self._recent_failures)
        return UsageDashboardSummary(
            total_requests=sum(a.requests for a in agents_copy.values()),
            total_failures=sum(a.failures for a in agents_copy.values()),
            total_cache_hits=sum(a.cache_hits for a in agents_copy.values()),
            total_fallbacks=sum(a.fallback_count for a in agents_copy.values()),
            total_tokens=sum(a.total_tokens for a in agents_copy.values()),
            total_estimated_cost_usd=round(
                sum(a.estimated_cost_usd for a in agents_copy.values()), 8
            ),
            by_agent=agents_copy,
            recent_failures=failures_copy,
        )

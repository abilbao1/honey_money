"""
src.llm.rate_limiter
====================
Concurrency semaphore, token budgeting, and exponential backoff with jitter
tailored for GroqCloud Free tier limits and resilient API operations.
"""

from __future__ import annotations
import random
import threading
import time
from typing import Optional


class ConcurrencyController:
    """Manages active concurrent requests to Groq/LLM endpoints to avoid rate limit bursts."""

    _instance: Optional["ConcurrencyController"] = None
    _lock = threading.Lock()

    def __init__(self, max_concurrency: int = 2):
        self.semaphore = threading.BoundedSemaphore(max_concurrency)
        self.max_concurrency = max_concurrency
        self.active_requests = 0
        self.stats_lock = threading.Lock()

    @classmethod
    def get_instance(cls, max_concurrency: int = 2) -> "ConcurrencyController":
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls(max_concurrency=max_concurrency)
            return cls._instance

    def acquire(self, timeout: Optional[float] = None) -> bool:
        acquired = self.semaphore.acquire(timeout=timeout)
        if acquired:
            with self.stats_lock:
                self.active_requests += 1
        return acquired

    def release(self) -> None:
        with self.stats_lock:
            self.active_requests = max(0, self.active_requests - 1)
        try:
            self.semaphore.release()
        except ValueError:
            pass


class ExponentialBackoffWithJitter:
    """Calculates backoff delays with full jitter and respects Retry-After headers."""

    def __init__(
        self,
        base_delay_seconds: float = 1.0,
        max_delay_seconds: float = 30.0,
        factor: float = 2.0,
        jitter_ratio: float = 0.3,
    ):
        self.base_delay = base_delay_seconds
        self.max_delay = max_delay_seconds
        self.factor = factor
        self.jitter_ratio = jitter_ratio

    def compute_delay(self, attempt: int, retry_after: Optional[float] = None) -> float:
        """Computes the sleep duration for a given retry attempt.
        If retry_after is provided, it takes precedence (with minor jitter).
        """
        if retry_after is not None and retry_after > 0:
            # Add small random jitter (0 to 0.5s) to avoid thundering herd on Retry-After
            return retry_after + random.uniform(0.05, 0.5)

        # Exponential backoff: base * (factor ^ attempt)
        raw_delay = self.base_delay * (self.factor ** attempt)
        clamped_delay = min(raw_delay, self.max_delay)

        # Apply jitter: [clamped * (1 - jitter_ratio), clamped * (1 + jitter_ratio)]
        jitter = random.uniform(-self.jitter_ratio, self.jitter_ratio) * clamped_delay
        return max(0.1, clamped_delay + jitter)


class TokenUsageTracker:
    """Tracks cumulative token and request metrics per run, model, and provider."""

    _instance: Optional["TokenUsageTracker"] = None
    _lock = threading.Lock()

    def __init__(self):
        self.records: list[dict] = []
        self._records_lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> "TokenUsageTracker":
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def record_usage(
        self,
        provider: str,
        model: str,
        agent_name: str,
        run_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        duration_ms: float,
        is_fallback: bool = False,
    ) -> None:
        with self._records_lock:
            self.records.append({
                "timestamp": time.time(),
                "provider": provider,
                "model": model,
                "agent_name": agent_name,
                "run_id": run_id,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
                "duration_ms": duration_ms,
                "is_fallback": is_fallback,
            })

    def get_summary(self, run_id: Optional[str] = None) -> dict:
        with self._records_lock:
            filtered = self.records if run_id is None else [r for r in self.records if r["run_id"] == run_id]
            total_prompt = sum(r["prompt_tokens"] for r in filtered)
            total_completion = sum(r["completion_tokens"] for r in filtered)
            total_requests = len(filtered)
            fallback_requests = sum(1 for r in filtered if r["is_fallback"])
            return {
                "total_requests": total_requests,
                "fallback_requests": fallback_requests,
                "total_prompt_tokens": total_prompt,
                "total_completion_tokens": total_completion,
                "total_tokens": total_prompt + total_completion,
            }

"""
tests/test_llm_layer.py
=======================
Comprehensive unit tests for the provider-agnostic LLM abstraction,
GroqCloud integration, Gemini fallback, rate limiting, and agent security.
All tests are 100% mocked and execute without real API quota consumption.
"""

import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Ensure federales root is on sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pydantic import BaseModel
from src.llm import (
    LLMAuthenticationError,
    LLMCapacityError,
    LLMDailyQuotaError,
    LLMInvalidRequestError,
    LLMMessage,
    LLMProviderUnavailableError,
    LLMRateLimitError,
    LLMRequest,
    LLMRouter,
    LLMStructuredOutputError,
    LLMTimeoutError,
)
from src.llm.config import LLMConfigManager, ResolvedAgentConfig, ToolsAllowed
from src.llm.providers.base import LLMProvider
from src.llm.providers.groq_provider import GroqProvider
from src.llm.rate_limiter import ConcurrencyController, ExponentialBackoffWithJitter, TokenUsageTracker


class DummySchema(BaseModel):
    score: float
    decision: str


class TestLLMConfigAndTaxonomy(unittest.TestCase):
    """Verifies declarative configuration, profile inheritance, and agent matrix."""

    def setUp(self):
        self.config_manager = LLMConfigManager()

    def test_profile_inheritance_deep(self):
        cfg = self.config_manager.resolve_agent_config("synthesizer_deep")
        self.assertEqual(cfg.profile, "deep")
        self.assertEqual(cfg.model, "openai/gpt-oss-120b")
        self.assertEqual(cfg.reasoning_effort, "high")
        self.assertEqual(cfg.reasoning_format, "hidden")
        self.assertEqual(cfg.temperature, 0.1)

    def test_synthesizer_deep_tool_restrictions(self):
        """synthesizer_deep MUST strictly prohibit web, write, and mcp tools."""
        cfg = self.config_manager.resolve_agent_config("synthesizer_deep")
        self.assertFalse(cfg.tools_allowed.web)
        self.assertFalse(cfg.tools_allowed.write)
        self.assertFalse(cfg.tools_allowed.mcp)

    def test_profile_inheritance_fast(self):
        cfg = self.config_manager.resolve_agent_config("validator")
        self.assertEqual(cfg.profile, "fast")
        self.assertEqual(cfg.model, "openai/gpt-oss-20b")
        self.assertEqual(cfg.temperature, 0.1)

    def test_profile_inheritance_standard(self):
        cfg = self.config_manager.resolve_agent_config("synthesizer_fast")
        self.assertEqual(cfg.profile, "standard")
        self.assertEqual(cfg.model, "openai/gpt-oss-120b")


class TestGroqSecurityAndParameters(unittest.TestCase):
    """Verifies that secrets are not leaked, parameters are sanitized, and errors are normalized."""

    def test_missing_api_key_fails_securely(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            provider = GroqProvider(api_key="")
            self.assertFalse(provider.is_available())
            with self.assertRaises(LLMAuthenticationError) as ctx:
                provider.generate(LLMRequest(agent_name="test", prompt="hello"))
            msg = str(ctx.exception)
            self.assertIn("GROQ_API_KEY", msg)
            self.assertNotIn("sk-", msg)

    def test_secret_is_never_in_exception_message(self):
        fake_secret = "gsk_supersecretkey1234567890"
        provider = GroqProvider(api_key=fake_secret)
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = Exception(f"Failed with key {fake_secret}")
        provider._client = mock_client

        req = LLMRequest(agent_name="test", prompt="hi")
        with self.assertRaises(LLMCapacityError) as ctx:
            provider.generate(req)
        self.assertNotIn(fake_secret, str(ctx.exception))
        self.assertIn("[REDACTED_API_KEY]", str(ctx.exception))

    def test_temperature_zero_clamped_for_groq(self):
        provider = GroqProvider(api_key="test-key")
        req = LLMRequest(agent_name="test", prompt="hi", temperature=0.0)
        provider.validate_parameters(req)
        self.assertGreater(req.temperature, 0.0)
        self.assertEqual(req.temperature, 0.01)

    def test_raw_reasoning_with_json_schema_rejected(self):
        provider = GroqProvider(api_key="test-key")
        req = LLMRequest(
            agent_name="test",
            prompt="hi",
            reasoning_format="raw",
            response_schema=DummySchema
        )
        with self.assertRaises(LLMInvalidRequestError):
            provider.validate_parameters(req)


class TestGroqStructuredOutputsAndRepair(unittest.TestCase):
    """Tests Pydantic validation and self-healing repair mechanism."""

    def test_structured_output_success_first_attempt(self):
        provider = GroqProvider(api_key="test-key")
        mock_client = MagicMock()
        mock_choice = MagicMock()
        mock_choice.message.content = '{"score": 85.5, "decision": "RUN_DEEP"}'
        mock_choice.message.tool_calls = None
        mock_completion = MagicMock()
        mock_completion.choices = [mock_choice]
        mock_completion.usage.prompt_tokens = 100
        mock_completion.usage.completion_tokens = 50
        mock_completion.usage.total_tokens = 150
        mock_client.chat.completions.create.return_value = mock_completion
        provider._client = mock_client

        req = LLMRequest(
            agent_name="synthesizer_fast",
            prompt="Evaluate company",
            response_schema=DummySchema
        )
        resp = provider.generate(req)
        self.assertIsNotNone(resp.structured_data)
        self.assertEqual(resp.structured_data.score, 85.5)
        self.assertEqual(resp.structured_data.decision, "RUN_DEEP")

    def test_structured_output_repair_retry_success(self):
        provider = GroqProvider(api_key="test-key")
        mock_client = MagicMock()

        # Attempt 1 returns invalid JSON (missing decision)
        mock_choice_fail = MagicMock()
        mock_choice_fail.message.content = '{"score": "not_a_number"}'
        mock_completion_fail = MagicMock()
        mock_completion_fail.choices = [mock_choice_fail]
        mock_completion_fail.usage.prompt_tokens = 100
        mock_completion_fail.usage.completion_tokens = 50
        mock_completion_fail.usage.total_tokens = 150

        # Attempt 2 returns valid JSON
        mock_choice_ok = MagicMock()
        mock_choice_ok.message.content = '{"score": 70.0, "decision": "MONITOR"}'
        mock_completion_ok = MagicMock()
        mock_completion_ok.choices = [mock_choice_ok]

        mock_client.chat.completions.create.side_effect = [mock_completion_fail, mock_completion_ok]
        provider._client = mock_client

        req = LLMRequest(
            agent_name="synthesizer_fast",
            prompt="Evaluate company",
            response_schema=DummySchema
        )
        resp = provider.generate(req)
        self.assertEqual(resp.structured_data.score, 70.0)
        self.assertEqual(resp.structured_data.decision, "MONITOR")
        self.assertEqual(mock_client.chat.completions.create.call_count, 2)


class TestRateLimiterAndBackoff(unittest.TestCase):
    """Verifies backoff, full jitter, and Retry-After handling."""

    def test_retry_after_takes_precedence(self):
        backoff = ExponentialBackoffWithJitter(base_delay_seconds=1.0)
        delay = backoff.compute_delay(attempt=1, retry_after=7.5)
        # Should be between 7.5 and 8.0 seconds
        self.assertGreaterEqual(delay, 7.5)
        self.assertLessEqual(delay, 8.5)

    def test_concurrency_controller(self):
        controller = ConcurrencyController(max_concurrency=2)
        self.assertTrue(controller.acquire(timeout=0.1))
        self.assertTrue(controller.acquire(timeout=0.1))
        # 3rd acquire should fail on zero timeout
        self.assertFalse(controller.acquire(timeout=0.01))
        controller.release()
        self.assertTrue(controller.acquire(timeout=0.1))
        controller.release()
        controller.release()


class TestLLMRouterAndFallback(unittest.TestCase):
    """Tests provider routing, retries, and fallback failover."""

    def test_router_falls_back_to_gemini_when_groq_fails(self):
        mock_groq = MagicMock()
        mock_groq.provider_name = "groq"
        mock_groq.is_available.return_value = True
        mock_groq.generate.side_effect = LLMCapacityError("Groq 503 Server Overload", provider="groq")

        mock_gemini = MagicMock()
        mock_gemini.provider_name = "gemini"
        mock_gemini.is_available.return_value = True
        from src.llm.types import LLMResponse, LLMUsage
        mock_gemini.generate.return_value = LLMResponse(
            content='{"score": 90.0, "decision": "RUN_DEEP"}',
            structured_data=DummySchema(score=90.0, decision="RUN_DEEP"),
            provider="gemini",
            model="gemini-3.6-flash",
            duration_ms=500.0,
            is_fallback=True,
        )

        mock_cfg = MagicMock()
        mock_cfg.fallback_mode = "fallback_enabled"
        mock_cfg.primary_provider = "groq"
        mock_cfg.fallback_providers = ["gemini"]
        mock_cfg.resolve_agent_config.return_value = ResolvedAgentConfig(
            agent_name="test",
            max_retries=1,
            model="openai/gpt-oss-120b",
            fallback_model="gemini-3.6-flash"
        )

        router = LLMRouter(
            config_manager=mock_cfg,
            groq_provider=mock_groq,
            gemini_provider=mock_gemini,
        )
        # Avoid sleeping in unit test
        router.backoff.compute_delay = MagicMock(return_value=0.001)

        req = LLMRequest(agent_name="test", prompt="hello", max_retries=1)
        resp = router.generate(req)

        self.assertEqual(resp.provider, "gemini")
        self.assertTrue(resp.is_fallback)
        self.assertEqual(resp.structured_data.score, 90.0)

    def test_router_raises_when_all_providers_unavailable(self):
        mock_groq = MagicMock()
        mock_groq.is_available.return_value = False
        mock_gemini = MagicMock()
        mock_gemini.is_available.return_value = False

        mock_cfg = MagicMock()
        mock_cfg.fallback_mode = "fallback_enabled"
        mock_cfg.primary_provider = "groq"
        mock_cfg.fallback_providers = ["gemini"]
        mock_cfg.resolve_agent_config.return_value = ResolvedAgentConfig(agent_name="test")

        router = LLMRouter(
            config_manager=mock_cfg,
            groq_provider=mock_groq,
            gemini_provider=mock_gemini,
        )

        req = LLMRequest(agent_name="test", prompt="hello")
        with self.assertRaises(LLMProviderUnavailableError):
            router.generate(req)


    def test_qwen_profile_configuration(self):
        cfg_mgr = LLMConfigManager()
        fast_qwen = cfg_mgr.get_qwen_config("fast")
        self.assertEqual(fast_qwen["model"], "qwen/qwen3.8-27b")
        self.assertEqual(fast_qwen["reasoning_effort"], "none")
        self.assertEqual(fast_qwen["reasoning_format"], "hidden")
        self.assertEqual(fast_qwen["temperature"], 0.1)

        std_qwen = cfg_mgr.get_qwen_config("standard")
        self.assertEqual(std_qwen["reasoning_effort"], "low")

        deep_qwen = cfg_mgr.get_qwen_config("deep")
        self.assertEqual(deep_qwen["reasoning_effort"], "medium")

    def test_model_fallback_to_qwen_on_structured_output_error(self):
        from src.llm.types import LLMResponse, LLMUsage
        mock_groq = MagicMock()
        mock_groq.provider_name = "groq"
        mock_groq.is_available.return_value = True

        # Call 1 (GPT-OSS): fails with LLMStructuredOutputError
        # Call 2 (Qwen): succeeds
        qwen_resp = LLMResponse(
            content='{"score": 88.0, "decision": "MONITOR"}',
            structured_data=DummySchema(score=88.0, decision="MONITOR"),
            provider="groq",
            model="qwen/qwen3.8-27b",
            duration_ms=250.0,
        )
        mock_groq.generate.side_effect = [
            LLMStructuredOutputError("Failed schema validation", provider="groq", model="openai/gpt-oss-120b"),
            qwen_resp,
        ]

        mock_gemini = MagicMock()
        mock_gemini.provider_name = "gemini"
        mock_gemini.is_available.return_value = True

        mock_cfg = MagicMock()
        mock_cfg.fallback_mode = "fallback_enabled"
        mock_cfg.primary_provider = "groq"
        mock_cfg.fallback_providers = ["gemini"]
        mock_cfg.resolve_agent_config.return_value = ResolvedAgentConfig(
            agent_name="test",
            profile="standard",
            model="openai/gpt-oss-120b",
            secondary_model="qwen/qwen3.8-27b",
        )
        mock_cfg.get_qwen_config.return_value = {
            "model": "qwen/qwen3.8-27b",
            "reasoning_effort": "low",
            "reasoning_format": "hidden",
            "temperature": 0.1,
        }

        router = LLMRouter(
            config_manager=mock_cfg,
            groq_provider=mock_groq,
            gemini_provider=mock_gemini,
        )

        req = LLMRequest(agent_name="test", prompt="Evaluate", response_schema=DummySchema)
        resp = router.generate(req)

        self.assertEqual(resp.provider, "groq")
        self.assertEqual(resp.requested_model, "openai/gpt-oss-120b")
        self.assertEqual(resp.actual_model, "qwen/qwen3.8-27b")
        self.assertTrue(resp.model_fallback_used)
        self.assertFalse(resp.provider_fallback_used)
        self.assertTrue(resp.is_fallback)
        self.assertIn("Failed schema validation", str(resp.fallback_reason))
        # Gemini should NOT have been called because Qwen resolved the structured output failure!
        mock_gemini.generate.assert_not_called()

    def test_no_qwen_on_provider_level_capacity_or_daily_quota(self):
        mock_groq = MagicMock()
        mock_groq.provider_name = "groq"
        mock_groq.is_available.return_value = True
        mock_groq.generate.side_effect = LLMDailyQuotaError("Groq daily quota exceeded", provider="groq")

        mock_gemini = MagicMock()
        mock_gemini.provider_name = "gemini"
        mock_gemini.is_available.return_value = True
        from src.llm.types import LLMResponse
        mock_gemini.generate.return_value = LLMResponse(
            content='{"score": 75.0, "decision": "HOLD"}',
            structured_data=DummySchema(score=75.0, decision="HOLD"),
            provider="gemini",
            model="gemini-3.6-flash",
            duration_ms=400.0,
        )

        mock_cfg = MagicMock()
        mock_cfg.fallback_mode = "fallback_enabled"
        mock_cfg.primary_provider = "groq"
        mock_cfg.fallback_providers = ["gemini"]
        mock_cfg.resolve_agent_config.return_value = ResolvedAgentConfig(
            agent_name="test",
            profile="standard",
            model="openai/gpt-oss-120b",
            secondary_model="qwen/qwen3.8-27b",
        )

        router = LLMRouter(
            config_manager=mock_cfg,
            groq_provider=mock_groq,
            gemini_provider=mock_gemini,
        )

        req = LLMRequest(agent_name="test", prompt="Evaluate")
        resp = router.generate(req)

        # Must NOT have called Qwen on Groq
        self.assertEqual(mock_groq.generate.call_count, 1)
        # Must have fallen back directly to Gemini
        self.assertEqual(resp.provider, "gemini")
        self.assertFalse(resp.model_fallback_used)
        self.assertTrue(resp.provider_fallback_used)


if __name__ == "__main__":
    unittest.main()

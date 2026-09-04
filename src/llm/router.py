"""
src.llm.router
==============
Central LLM Router.
Manages provider priority (Groq -> Gemini fallback), concurrency gating,
retry policies, and structured observability logging without leaking secrets.
"""

from __future__ import annotations
import logging
import time
from typing import Dict, List, Optional

from src.llm.config import LLMConfigManager, ResolvedAgentConfig
import copy
from src.llm.exceptions import (
    LLMAuthenticationError,
    LLMCapacityError,
    LLMDailyQuotaError,
    LLMError,
    LLMInvalidRequestError,
    LLMProviderUnavailableError,
    LLMRateLimitError,
    LLMStructuredOutputError,
    LLMTimeoutError,
)
from src.llm.providers.base import LLMProvider
from src.llm.providers.gemini_provider import GeminiProvider
from src.llm.providers.groq_provider import GroqProvider
from src.llm.rate_limiter import (
    ConcurrencyController,
    ExponentialBackoffWithJitter,
    TokenUsageTracker,
)
from src.llm.types import LLMRequest, LLMResponse

logger = logging.getLogger("src.llm.router")


class LLMRouter:
    """Central router for all LLM calls across the application."""

    _instance: Optional["LLMRouter"] = None

    def __init__(
        self,
        config_manager: Optional[LLMConfigManager] = None,
        groq_provider: Optional[LLMProvider] = None,
        gemini_provider: Optional[LLMProvider] = None,
    ):
        self.config = config_manager or LLMConfigManager.get_instance()
        self.providers: Dict[str, LLMProvider] = {
            "groq": groq_provider or GroqProvider(),
            "gemini": gemini_provider or GeminiProvider(),
        }
        self.concurrency = ConcurrencyController.get_instance(max_concurrency=2)
        self.backoff = ExponentialBackoffWithJitter(base_delay_seconds=1.0, max_delay_seconds=20.0)
        self.tracker = TokenUsageTracker.get_instance()

    @classmethod
    def get_instance(cls) -> "LLMRouter":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _resolve_provider_order(self) -> List[str]:
        mode = self.config.fallback_mode  # "only_primary", "fallback_enabled", "only_fallback"
        primary = self.config.primary_provider
        fallbacks = self.config.fallback_providers

        if mode == "only_primary":
            return [primary]
        elif mode == "only_fallback":
            return fallbacks
        else:  # "fallback_enabled"
            order = [primary]
            for fb in fallbacks:
                if fb != primary and fb not in order:
                    order.append(fb)
            return order

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Routes the LLMRequest with 3-tier fallback chain:
        1. Primary GPT-OSS model on Groq.
        2. qwen/qwen3.8-27b on Groq if failure is model/structured output/quality specific.
        3. Gemini provider fallback if Groq has capacity/availability/exhausted quota errors.
        """
        agent_cfg: ResolvedAgentConfig = self.config.resolve_agent_config(request.agent_name)

        # Apply agent declarative config if request parameters were not explicitly customized
        if not request.model:
            request.model = agent_cfg.model
        requested_model = request.model
        if request.temperature == 0.1 and agent_cfg.temperature != 0.1:
            request.temperature = agent_cfg.temperature
        if not request.max_output_tokens:
            request.max_output_tokens = agent_cfg.max_output_tokens
        if not request.reasoning_effort:
            request.reasoning_effort = agent_cfg.reasoning_effort
        if not request.reasoning_format:
            request.reasoning_format = agent_cfg.reasoning_format
        if request.timeout_seconds == 120.0 and agent_cfg.timeout_seconds != 120.0:
            request.timeout_seconds = agent_cfg.timeout_seconds
        request.max_retries = min(request.max_retries, agent_cfg.max_retries)

        # Enforcement: Synthesizer Deep MUST NOT receive tools or web access
        if request.agent_name == "synthesizer_deep":
            request.tools = None
            request.tool_choice = None

        provider_order = self._resolve_provider_order()
        last_error: Optional[Exception] = None

        for p_idx, provider_name in enumerate(provider_order):
            provider = self.providers.get(provider_name)
            if not provider:
                continue

            if not provider.is_available():
                logger.debug(f"Provider '{provider_name}' is not configured/available. Skipping.")
                continue

            is_fallback_call = (p_idx > 0)
            if is_fallback_call:
                logger.warning(
                    f"[{request.agent_name}] Failing over to fallback provider '{provider_name}'."
                )
                # Adjust model name for fallback if needed
                if provider_name == "gemini" and agent_cfg.fallback_model:
                    request.model = agent_cfg.fallback_model

            # Attempt execution with retries on the current provider
            max_attempts = 1 + request.max_retries
            for attempt in range(max_attempts):
                # Rate limit / concurrency acquisition
                self.concurrency.acquire()
                call_start = time.time()
                try:
                    logger.info(
                        f"[{request.run_id}][{request.agent_name}] Invoking {provider_name} "
                        f"(model={request.model}, attempt={attempt + 1}/{max_attempts}, fallback={is_fallback_call})"
                    )

                    response = provider.generate(request)
                    response.requested_model = requested_model
                    response.actual_model = response.model
                    response.model_fallback_used = False
                    response.provider_fallback_used = is_fallback_call
                    if is_fallback_call:
                        response.fallback_reason = f"Provider failover: {last_error}"
                    response.is_fallback = is_fallback_call

                    # Observability logging (safe: no secrets, no internal reasoning)
                    self.tracker.record_usage(
                        provider=provider_name,
                        model=response.model,
                        agent_name=request.agent_name,
                        run_id=request.run_id,
                        prompt_tokens=response.usage.prompt_tokens,
                        completion_tokens=response.usage.completion_tokens,
                        duration_ms=response.duration_ms,
                        is_fallback=is_fallback_call,
                    )
                    logger.info(
                        f"[{request.run_id}][{request.agent_name}] Success via {provider_name} "
                        f"in {response.duration_ms:.1f}ms (tokens: prompt={response.usage.prompt_tokens}, "
                        f"completion={response.usage.completion_tokens})"
                    )
                    return response

                except LLMStructuredOutputError as structured_err:
                    # Specific model failure on structured output / schema validation:
                    # Attempt Tier 2 model fallback to Qwen if on Groq
                    last_error = structured_err
                    qwen_cfg = self.config.get_qwen_config(agent_cfg.profile)
                    secondary_model = qwen_cfg["model"]
                    if provider_name == "groq" and request.model != secondary_model:
                        logger.warning(
                            f"[{request.agent_name}] Primary model '{request.model}' structured output error: {structured_err}. "
                            f"Attempting model fallback to secondary model '{secondary_model}' on Groq..."
                        )
                        qwen_request = copy.copy(request)
                        qwen_request.model = secondary_model
                        qwen_request.reasoning_effort = qwen_cfg["reasoning_effort"]
                        qwen_request.reasoning_format = qwen_cfg.get("reasoning_format", "hidden")
                        qwen_request.temperature = qwen_cfg.get("temperature", 0.1)

                        try:
                            logger.info(
                                f"[{qwen_request.run_id}][{qwen_request.agent_name}] Invoking {provider_name} "
                                f"(secondary model={secondary_model}, reasoning_effort={qwen_request.reasoning_effort})"
                            )
                            qwen_response = provider.generate(qwen_request)
                            qwen_response.requested_model = requested_model
                            qwen_response.actual_model = secondary_model
                            qwen_response.model_fallback_used = True
                            qwen_response.provider_fallback_used = False
                            qwen_response.fallback_reason = f"Model fallback after structured output failure: {structured_err}"
                            qwen_response.is_fallback = True

                            self.tracker.record_usage(
                                provider=provider_name,
                                model=qwen_response.model,
                                agent_name=request.agent_name,
                                run_id=request.run_id,
                                prompt_tokens=qwen_response.usage.prompt_tokens,
                                completion_tokens=qwen_response.usage.completion_tokens,
                                duration_ms=qwen_response.duration_ms,
                                is_fallback=True,
                            )
                            logger.info(
                                f"[{request.run_id}][{request.agent_name}] Success via secondary model {secondary_model} "
                                f"in {qwen_response.duration_ms:.1f}ms (tokens: prompt={qwen_response.usage.prompt_tokens}, "
                                f"completion={qwen_response.usage.completion_tokens})"
                            )
                            return qwen_response
                        except Exception as qwen_err:
                            logger.error(
                                f"[{request.agent_name}] Secondary model '{secondary_model}' also failed: {qwen_err}"
                            )
                            last_error = qwen_err
                    break  # Break to next provider (Gemini)

                except LLMAuthenticationError as auth_err:
                    # Authentication errors fail immediately without retrying or switching to Qwen
                    logger.error(f"[{request.agent_name}] Authentication error on {provider_name}: {auth_err}")
                    raise auth_err

                except LLMInvalidRequestError as non_retryable:
                    logger.error(f"[{request.agent_name}] Non-retryable error on {provider_name}: {non_retryable}")
                    last_error = non_retryable
                    break  # Break to next provider in fallback order

                except LLMDailyQuotaError as quota_err:
                    # Daily quota exhausted triggers immediate failover to fallback without calling Qwen
                    logger.warning(f"[{request.agent_name}] Daily quota exhausted on {provider_name}: {quota_err}")
                    last_error = quota_err
                    break  # Break to next provider immediately without retries

                except (LLMRateLimitError, LLMTimeoutError, LLMCapacityError) as retryable:
                    last_error = retryable
                    retry_after = getattr(retryable, "retry_after", None)
                    if attempt < max_attempts - 1:
                        delay = self.backoff.compute_delay(attempt=attempt, retry_after=retry_after)
                        logger.warning(
                            f"[{request.agent_name}] Retryable error on {provider_name} ({retryable}). "
                            f"Retrying in {delay:.2f}s (attempt {attempt + 1}/{max_attempts})..."
                        )
                        time.sleep(delay)
                    else:
                        logger.warning(
                            f"[{request.agent_name}] Exhausted {max_attempts} retries on {provider_name}."
                        )

                except Exception as unexpected:
                    logger.error(f"[{request.agent_name}] Unexpected error on {provider_name}: {unexpected}")
                    last_error = unexpected
                    break

                finally:
                    self.concurrency.release()

        # If all providers were exhausted without success
        raise LLMProviderUnavailableError(
            f"All configured LLM providers failed for agent '{request.agent_name}'. "
            f"Last error: {last_error}"
        ) from last_error

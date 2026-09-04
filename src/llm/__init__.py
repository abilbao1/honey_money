"""
src.llm
=======
Unified, provider-agnostic LLM interface for Investment OS.
Decouples agents from Groq, Gemini, and other underlying SDKs.
"""

from src.llm.types import (
    LLMMessage,
    LLMRequest,
    LLMResponse,
    LLMUsage,
)
from src.llm.exceptions import (
    LLMError,
    LLMAuthenticationError,
    LLMRateLimitError,
    LLMDailyQuotaError,
    LLMTimeoutError,
    LLMCapacityError,
    LLMInvalidRequestError,
    LLMStructuredOutputError,
    LLMToolExecutionError,
    LLMProviderUnavailableError,
)
from src.llm.config import LLMConfigManager, ResolvedAgentConfig
from src.llm.router import LLMRouter

__all__ = [
    "LLMMessage",
    "LLMRequest",
    "LLMResponse",
    "LLMUsage",
    "LLMError",
    "LLMAuthenticationError",
    "LLMRateLimitError",
    "LLMDailyQuotaError",
    "LLMTimeoutError",
    "LLMCapacityError",
    "LLMInvalidRequestError",
    "LLMStructuredOutputError",
    "LLMToolExecutionError",
    "LLMProviderUnavailableError",
    "LLMConfigManager",
    "ResolvedAgentConfig",
    "LLMRouter",
]

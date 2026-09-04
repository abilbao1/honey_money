"""
src.llm.exceptions
==================
Normalized exception hierarchy for all LLM providers.
Shields the rest of the application from provider-specific SDK exceptions.
"""

from typing import Optional


class LLMError(Exception):
    """Base exception for all LLM-related errors."""
    def __init__(self, message: str, provider: Optional[str] = None, model: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.model = model


class LLMAuthenticationError(LLMError):
    """Raised when API key is missing, invalid, or unauthorized (e.g. 401, 403). Non-retryable."""
    pass


class LLMRateLimitError(LLMError):
    """Raised on rate limits (HTTP 429). Includes retry_after if reported by provider."""
    def __init__(self, message: str, retry_after: Optional[float] = None, provider: Optional[str] = None, model: Optional[str] = None):
        super().__init__(message, provider=provider, model=model)
        self.retry_after = retry_after


class LLMDailyQuotaError(LLMError):
    """Raised when daily quota (RPD / TPD) is completely exhausted. Triggers fallback or abort."""
    pass


class LLMTimeoutError(LLMError):
    """Raised when an API call times out (HTTP 408 or client timeout)."""
    pass


class LLMCapacityError(LLMError):
    """Raised on provider server errors or temporary overload (HTTP 500, 502, 503, 504)."""
    pass


class LLMInvalidRequestError(LLMError):
    """Raised when request payload is malformed or parameters are rejected (HTTP 400). Non-retryable without fix."""
    pass


class LLMStructuredOutputError(LLMError):
    """Raised when response fails JSON schema validation or Pydantic parsing after retries."""
    def __init__(self, message: str, raw_response: Optional[str] = None, validation_errors: Optional[str] = None, provider: Optional[str] = None, model: Optional[str] = None):
        super().__init__(message, provider=provider, model=model)
        self.raw_response = raw_response
        self.validation_errors = validation_errors


class LLMToolExecutionError(LLMError):
    """Raised when tool execution or tool argument parsing fails."""
    pass


class LLMProviderUnavailableError(LLMError):
    """Raised when all configured providers (primary and fallbacks) fail or are unconfigured."""
    pass

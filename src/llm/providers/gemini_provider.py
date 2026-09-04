"""
src.llm.providers.gemini_provider
=================================
Google GenAI provider implementation acting as a temporary fallback during Groq migration.
Translates LLMRequest into Gemini models.generate_content calls.
"""

from __future__ import annotations
import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ValidationError

from google import genai
from google.genai import types
from google.genai.errors import APIError

from src.llm.exceptions import (
    LLMAuthenticationError,
    LLMCapacityError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMStructuredOutputError,
    LLMTimeoutError,
)
from src.llm.providers.base import LLMProvider
from src.llm.types import LLMMessage, LLMRequest, LLMResponse, LLMUsage

logger = logging.getLogger("src.llm.gemini")


class GeminiProvider(LLMProvider):
    """Temporary fallback provider adapter using Google GenAI SDK."""

    def __init__(self, api_key: Optional[str] = None):
        self._api_key = api_key or os.getenv("GEMINI_API_KEY")
        self._client: Optional[genai.Client] = None
        if self._api_key and self._api_key.strip():
            self._client = genai.Client(api_key=self._api_key.strip())

    @property
    def provider_name(self) -> str:
        return "gemini"

    def is_available(self) -> bool:
        return bool(self._api_key and self._api_key.strip())

    def _get_client(self) -> genai.Client:
        if not self.is_available():
            raise LLMAuthenticationError(
                "GEMINI_API_KEY environment variable is not configured or empty.",
                provider="gemini"
            )
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key.strip())
        return self._client

    def _map_gemini_exception(self, e: Exception, model: str) -> Exception:
        msg = str(e)
        if self._api_key and self._api_key in msg:
            msg = msg.replace(self._api_key, "[REDACTED_API_KEY]")

        code = getattr(e, "code", None)
        if code in (401, 403) or "API_KEY_INVALID" in msg:
            return LLMAuthenticationError(f"Gemini authentication failed: {msg}", provider="gemini", model=model)
        elif code == 429 or "RESOURCE_EXHAUSTED" in msg:
            return LLMRateLimitError(f"Gemini rate limit exceeded: {msg}", provider="gemini", model=model)
        elif code in (500, 502, 503, 504) or "UNAVAILABLE" in msg:
            return LLMCapacityError(f"Gemini capacity error: {msg}", provider="gemini", model=model)
        elif code == 400:
            return LLMInvalidRequestError(f"Gemini invalid request: {msg}", provider="gemini", model=model)
        else:
            return LLMCapacityError(f"Gemini error: {msg}", provider="gemini", model=model)

    def generate(self, request: LLMRequest) -> LLMResponse:
        client = self._get_client()

        # Model resolution for Gemini
        model_name = request.model or "gemini-3.6-flash"
        # If a Groq model name was mistakenly passed, map to Gemini default
        if "gpt-oss" in model_name or "openai" in model_name:
            model_name = "gemini-3.6-flash"

        effective_messages = request.get_effective_messages()
        system_instruction = ""
        user_contents: List[str] = []

        for m in effective_messages:
            if m.role == "system":
                system_instruction += (m.content + "\n\n")
            else:
                user_contents.append(f"[{m.role.upper()}]:\n{m.content}")

        combined_contents = "\n\n".join(user_contents)

        # Build config
        config_kwargs: Dict[str, Any] = {
            "temperature": max(0.0, request.temperature),
        }
        if system_instruction.strip():
            config_kwargs["system_instruction"] = system_instruction.strip()

        if request.response_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = request.response_schema
        elif request.response_format is not None:
            config_kwargs["response_mime_type"] = "application/json"

        config = types.GenerateContentConfig(**config_kwargs)

        start_time = time.time()
        try:
            res = client.models.generate_content(
                model=model_name,
                contents=combined_contents,
                config=config,
            )
        except Exception as e:
            raise self._map_gemini_exception(e, model_name)

        duration_ms = (time.time() - start_time) * 1000
        raw_content = res.text or ""

        # Usage metadata
        usage = LLMUsage()
        if hasattr(res, "usage_metadata") and res.usage_metadata:
            usage.prompt_tokens = getattr(res.usage_metadata, "prompt_token_count", 0) or 0
            usage.completion_tokens = getattr(res.usage_metadata, "candidates_token_count", 0) or 0
            usage.total_tokens = getattr(res.usage_metadata, "total_token_count", 0) or 0

        # Structured output parsing
        structured_data = None
        if request.response_schema is not None:
            cleaned = raw_content.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
                cleaned = re.sub(r"\s*```$", "", cleaned).strip()
            try:
                structured_data = request.response_schema.model_validate_json(cleaned)
            except ValidationError as ve:
                raise LLMStructuredOutputError(
                    f"Gemini output failed validation for {request.response_schema.__name__}: {ve}",
                    raw_response=raw_content,
                    validation_errors=str(ve),
                    provider="gemini",
                    model=model_name,
                )

        return LLMResponse(
            content=raw_content,
            structured_data=structured_data,
            tool_calls=[],
            usage=usage,
            provider="gemini",
            model=model_name,
            duration_ms=duration_ms,
            is_fallback=True,
            agent_name=request.agent_name,
            run_id=request.run_id,
        )

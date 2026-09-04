"""
src.llm.providers.groq_provider
===============================
Official Groq SDK provider implementation for GroqCloud.
Supports GPT-OSS models (120b, 20b), reasoning formats, structured JSON outputs,
and rate limit protection without leaking secrets.
"""

from __future__ import annotations
import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ValidationError

import groq
from groq import Groq

from src.llm.exceptions import (
    LLMAuthenticationError,
    LLMCapacityError,
    LLMDailyQuotaError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMStructuredOutputError,
    LLMTimeoutError,
)
from src.llm.providers.base import LLMProvider
from src.llm.types import LLMMessage, LLMRequest, LLMResponse, LLMUsage

logger = logging.getLogger("src.llm.groq")


class GroqProvider(LLMProvider):
    """GroqCloud LLM provider adapter using the official groq SDK."""

    def __init__(self, api_key: Optional[str] = None):
        self._api_key = api_key or os.getenv("GROQ_API_KEY")
        self._client: Optional[Groq] = None
        if self._api_key and self._api_key.strip():
            self._client = Groq(api_key=self._api_key.strip())

    @property
    def provider_name(self) -> str:
        return "groq"

    def is_available(self) -> bool:
        return bool(self._api_key and self._api_key.strip())

    def _get_client(self) -> Groq:
        if not self.is_available():
            raise LLMAuthenticationError(
                "GROQ_API_KEY environment variable is not configured or empty. "
                "Please set GROQ_API_KEY in your .env file.",
                provider="groq"
            )
        if self._client is None:
            self._client = Groq(api_key=self._api_key.strip())
        return self._client

    def validate_parameters(self, request: LLMRequest) -> None:
        """Validates parameter combinations before sending to Groq to prevent 400 errors."""
        # Check temperature
        if request.temperature <= 0:
            logger.warning(
                "Groq does not support temperature=0 exact. Clamping to 0.01."
            )
            request.temperature = 0.01

        # Check reasoning parameters compatibility
        if request.reasoning_format == "raw" and (request.response_format or request.response_schema):
            raise LLMInvalidRequestError(
                "Incompatible parameters: reasoning_format='raw' cannot be combined with structured JSON outputs.",
                provider="groq",
                model=request.model,
            )

    def _prepare_messages(self, request: LLMRequest) -> List[Dict[str, Any]]:
        raw_msgs = request.get_effective_messages()
        prepared: List[Dict[str, Any]] = []

        # If structured output schema is required, inject instructions into the system message
        schema_prompt_addon = ""
        if request.response_schema is not None:
            schema_json = json.dumps(request.response_schema.model_json_schema(), indent=2)
            schema_prompt_addon = (
                f"\n\nCRITICAL INSTRUCTION: You MUST output a strictly valid JSON object matching this schema:\n"
                f"{schema_json}\n"
                f"Do not include markdown fences (```json), commentary, or extra keys."
            )

        for i, m in enumerate(raw_msgs):
            content = m.content
            if i == 0 and m.role == "system" and schema_prompt_addon:
                content = content + schema_prompt_addon

            # Sanitize message payload for OpenAI/Groq compatibility
            # Avoid sending 'name' if not strictly necessary, or prefix content
            item: Dict[str, Any] = {"role": m.role, "content": content}
            if m.role == "tool" and m.tool_call_id:
                item["tool_call_id"] = m.tool_call_id
            if m.tool_calls:
                item["tool_calls"] = m.tool_calls
            prepared.append(item)

        # If no system message was present but schema was requested, prepend system message
        if schema_prompt_addon and not any(m.role == "system" for m in raw_msgs):
            prepared.insert(0, {
                "role": "system",
                "content": f"You are a structured financial analysis engine.{schema_prompt_addon}"
            })

        return prepared

    def _parse_retry_after(self, error_msg: str) -> Optional[float]:
        """Attempts to parse retry-after seconds from error string or headers."""
        match = re.search(r"try again in ([\d\.]+)s", error_msg, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        match_sec = re.search(r"retry after ([\d\.]+) seconds", error_msg, re.IGNORECASE)
        if match_sec:
            try:
                return float(match_sec.group(1))
            except ValueError:
                pass
        # If TPM rate limit exceeded without explicit retry header, wait for the minute window to slide
        lower = error_msg.lower()
        if "tokens per minute" in lower or "tpm" in lower or "rate_limit_exceeded" in lower:
            return 25.0
        return None

    def _is_daily_quota_exhausted(self, error_msg: str) -> bool:
        lower = error_msg.lower()
        return "daily limit" in lower or "tpd" in lower or "rpd" in lower or "quota exceeded" in lower

    def _map_groq_exception(self, e: Exception, model: str) -> Exception:
        msg = str(e)
        # Never leak secret keys in exception messages
        if self._api_key and self._api_key in msg:
            msg = msg.replace(self._api_key, "[REDACTED_API_KEY]")

        lower = msg.lower()
        is_tpm_or_rate = (
            isinstance(e, groq.RateLimitError)
            or "rate_limit_exceeded" in lower
            or "tokens per minute" in lower
            or "tpm" in lower
        )

        if isinstance(e, groq.AuthenticationError):
            return LLMAuthenticationError(f"Groq authentication failed: {msg}", provider="groq", model=model)
        elif is_tpm_or_rate:
            if self._is_daily_quota_exhausted(msg):
                return LLMDailyQuotaError(f"Groq daily quota exhausted: {msg}", provider="groq", model=model)
            retry_after = self._parse_retry_after(msg)
            return LLMRateLimitError(
                f"Groq rate limit exceeded: {msg}",
                retry_after=retry_after,
                provider="groq",
                model=model
            )
        elif isinstance(e, groq.APITimeoutError):
            return LLMTimeoutError(f"Groq request timed out: {msg}", provider="groq", model=model)
        elif isinstance(e, (groq.InternalServerError, groq.APIConnectionError)):
            return LLMCapacityError(f"Groq capacity/connection error: {msg}", provider="groq", model=model)
        elif isinstance(e, groq.BadRequestError):
            if "json_validate_failed" in lower or "failed to generate json" in lower:
                return LLMStructuredOutputError(
                    f"Groq model structured generation failed: {msg}",
                    provider="groq",
                    model=model,
                )
            return LLMInvalidRequestError(f"Groq invalid request (400): {msg}", provider="groq", model=model)
        else:
            return LLMCapacityError(f"Groq unexpected error: {msg}", provider="groq", model=model)

    def generate(self, request: LLMRequest) -> LLMResponse:
        client = self._get_client()
        self.validate_parameters(request)

        model_name = request.model or "openai/gpt-oss-120b"
        messages = self._prepare_messages(request)

        # Build payload kwargs
        kwargs: Dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "temperature": max(0.01, request.temperature),
            "timeout": request.timeout_seconds,
            "n": 1,
        }

        if request.max_output_tokens:
            kwargs["max_tokens"] = request.max_output_tokens

        # Structured output format
        if request.response_schema is not None or request.response_format is not None:
            kwargs["response_format"] = {"type": "json_object"}

        # Tools
        if request.tools:
            kwargs["tools"] = request.tools
            if request.tool_choice:
                kwargs["tool_choice"] = request.tool_choice

        # Reasoning configuration for GPT-OSS models
        if request.reasoning_effort:
            kwargs["reasoning_effort"] = request.reasoning_effort
        if request.reasoning_format and request.reasoning_format in ("hidden", "parsed"):
            kwargs["reasoning_format"] = request.reasoning_format

        start_time = time.time()
        try:
            chat_completion = client.chat.completions.create(**kwargs)
        except Exception as e:
            raise self._map_groq_exception(e, model_name)

        duration_ms = (time.time() - start_time) * 1000

        choice = chat_completion.choices[0]
        raw_content = choice.message.content or ""

        # Extract reasoning content if returned
        reasoning_content = getattr(choice.message, "reasoning", None)
        if request.reasoning_format == "hidden":
            # Guardrail: never expose internal reasoning in production output
            reasoning_content = None

        # Extract usage
        usage_info = chat_completion.usage
        usage = LLMUsage(
            prompt_tokens=getattr(usage_info, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage_info, "completion_tokens", 0) or 0,
            total_tokens=getattr(usage_info, "total_tokens", 0) or 0,
        )

        # Extract tool calls if any
        tool_calls: List[Dict[str, Any]] = []
        if getattr(choice.message, "tool_calls", None):
            for tc in choice.message.tool_calls:
                tool_calls.append({
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    }
                })

        # Structured output parsing and Pydantic validation
        structured_data = None
        if request.response_schema is not None:
            cleaned_content = raw_content.strip()
            # Clean possible markdown wrapping if model accidentally outputs ```json ... ```
            if cleaned_content.startswith("```"):
                cleaned_content = re.sub(r"^```(?:json)?\s*", "", cleaned_content)
                cleaned_content = re.sub(r"\s*```$", "", cleaned_content).strip()

            try:
                structured_data = request.response_schema.model_validate_json(cleaned_content)
            except ValidationError as ve:
                logger.warning(f"Validation failed on first attempt for {request.agent_name}: {ve}")
                # Single structured output repair retry
                structured_data = self._retry_structured_repair(
                    client=client,
                    kwargs=kwargs,
                    failed_output=cleaned_content,
                    validation_error=str(ve),
                    schema=request.response_schema,
                    model_name=model_name,
                )

        return LLMResponse(
            content=raw_content,
            structured_data=structured_data,
            reasoning_content=reasoning_content,
            tool_calls=tool_calls,
            usage=usage,
            provider="groq",
            model=model_name,
            duration_ms=duration_ms,
            is_fallback=False,
            agent_name=request.agent_name,
            run_id=request.run_id,
        )

    def _retry_structured_repair(
        self,
        client: Groq,
        kwargs: Dict[str, Any],
        failed_output: str,
        validation_error: str,
        schema: type[BaseModel],
        model_name: str,
    ) -> BaseModel:
        """One-shot retry incorporating schema validation error to self-heal malformed JSON."""
        repair_messages = list(kwargs["messages"])
        repair_messages.append({"role": "assistant", "content": failed_output})
        repair_messages.append({
            "role": "user",
            "content": (
                f"Your previous JSON output failed validation with the following error:\n{validation_error}\n"
                f"Please fix all schema violations and return ONLY the corrected, fully valid JSON object."
            )
        })

        repair_kwargs = dict(kwargs)
        repair_kwargs["messages"] = repair_messages

        try:
            completion = client.chat.completions.create(**repair_kwargs)
            raw = completion.choices[0].message.content or ""
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
                cleaned = re.sub(r"\s*```$", "", cleaned).strip()
            return schema.model_validate_json(cleaned)
        except Exception as e:
            raise LLMStructuredOutputError(
                f"Failed to produce valid structured output for {schema.__name__} after repair attempt: {e}",
                raw_response=failed_output,
                validation_errors=validation_error,
                provider="groq",
                model=model_name,
            )

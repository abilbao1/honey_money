"""
src.llm.providers.base
======================
Abstract Base Class for LLM providers.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any, Dict
from src.llm.types import LLMRequest, LLMResponse


class LLMProvider(ABC):
    """Abstract interface that all LLM provider adapters must implement."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Returns the canonical provider name (e.g. 'groq', 'gemini')."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Returns True if the provider is configured and credentials are validly present."""
        pass

    @abstractmethod
    def generate(self, request: LLMRequest) -> LLMResponse:
        """Executes the request against the provider and returns an LLMResponse.
        Must normalize exceptions to src.llm.exceptions hierarchy.
        """
        pass

    def validate_parameters(self, request: LLMRequest) -> None:
        """Validates and sanitizes request parameters for provider compatibility.
        Can raise LLMInvalidRequestError or issue warnings if incompatible combinations exist.
        """
        pass

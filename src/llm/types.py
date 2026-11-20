"""
src.llm.types
=============
Core data structures for the provider-agnostic LLM layer.
Decouples agents from any specific SDK (Groq, Gemini, etc.).
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type, Union
from pydantic import BaseModel


@dataclass
class LLMMessage:
    role: str  # "system", "user", "assistant", "tool", "developer"
    content: str
    name: Optional[str] = None
    tool_call_id: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name is not None:
            d["name"] = self.name
        if self.tool_call_id is not None:
            d["tool_call_id"] = self.tool_call_id
        if self.tool_calls is not None:
            d["tool_calls"] = self.tool_calls
        return d


@dataclass
class LLMRequest:
    agent_name: str  # label of the caller, used in logs
    profile: str = "standard"  # "fast", "standard" or "deep"
    messages: List[LLMMessage] = field(default_factory=list)
    system_instruction: Optional[str] = None
    prompt: Optional[str] = None  # Shorthand for a single user prompt
    model: Optional[str] = None
    temperature: float = 0.1
    max_output_tokens: Optional[int] = None
    reasoning_effort: Optional[str] = None  # "high", "medium", "low"
    reasoning_format: Optional[str] = "hidden"  # "hidden", "parsed"
    response_schema: Optional[Type[BaseModel]] = None
    response_format: Optional[Dict[str, Any]] = None
    tools: Optional[List[Dict[str, Any]]] = None
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None
    timeout_seconds: float = 120.0
    max_retries: int = 2
    run_id: str = "default"

    def get_effective_messages(self) -> List[LLMMessage]:
        """Returns the full sequence of messages, synthesizing system_instruction and prompt if provided."""
        effective: List[LLMMessage] = []
        if self.system_instruction:
            effective.append(LLMMessage(role="system", content=self.system_instruction))
        effective.extend(self.messages)
        if self.prompt:
            effective.append(LLMMessage(role="user", content=self.prompt))
        return effective


@dataclass
class LLMUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class LLMResponse:
    content: str
    structured_data: Optional[Any] = None
    reasoning_content: Optional[str] = None
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    usage: LLMUsage = field(default_factory=LLMUsage)
    provider: str = ""
    model: str = ""
    duration_ms: float = 0.0
    is_fallback: bool = False
    requested_model: str = ""
    actual_model: str = ""
    model_fallback_used: bool = False
    provider_fallback_used: bool = False
    fallback_reason: Optional[str] = None
    agent_name: str = ""
    run_id: str = ""

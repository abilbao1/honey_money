"""
src.llm.config
==============
LLM configuration: three built-in profiles (fast, standard, deep) plus environment
overrides from .env (provider order, fallback mode and model per profile).
"""

from __future__ import annotations
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ToolsAllowed:
    web: bool = False
    write: bool = False
    mcp: bool = False


@dataclass
class ResolvedAgentConfig:
    agent_name: str
    profile: str = "standard"  # "deep", "standard", "fast"
    provider: str = "groq"
    model: str = "openai/gpt-oss-120b"
    secondary_model: Optional[str] = "qwen/qwen3.8-27b"
    fallback_model: Optional[str] = None
    reasoning_effort: Optional[str] = "medium"
    reasoning_format: str = "hidden"  # "hidden", "parsed"
    temperature: float = 0.1
    max_output_tokens: int = 4000
    timeout_seconds: float = 120.0
    max_retries: int = 2
    tools_allowed: ToolsAllowed = field(default_factory=ToolsAllowed)


class LLMConfigManager:
    """Manages profile definitions, agent declarations, and runtime provider configuration."""

    _instance: Optional["LLMConfigManager"] = None

    def __init__(self, overrides: Optional[Dict[str, Any]] = None):
        # Optional in-code overrides with the same shape as the built-in defaults
        # ({"defaults": {...}, "profiles": {...}, "qwen_defaults": {...}}); mainly for tests.
        self.raw_config: Dict[str, Any] = dict(overrides or {})

    @classmethod
    def get_instance(cls) -> "LLMConfigManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @property
    def primary_provider(self) -> str:
        return os.getenv(
            "LLM_PRIMARY_PROVIDER",
            self.raw_config.get("defaults", {}).get("primary_provider", "groq")
        ).lower()

    @property
    def fallback_providers(self) -> List[str]:
        env_val = os.getenv("LLM_FALLBACK_PROVIDERS")
        if env_val:
            return [p.strip().lower() for p in env_val.split(",") if p.strip()]
        return [
            p.lower() for p in self.raw_config.get("defaults", {}).get("fallback_providers", ["gemini"])
        ]

    @property
    def fallback_mode(self) -> str:
        # options: "only_primary", "fallback_enabled", "only_fallback"
        return os.getenv(
            "LLM_FALLBACK_MODE",
            self.raw_config.get("defaults", {}).get("fallback_mode", "fallback_enabled")
        ).lower()

    @property
    def secondary_model(self) -> str:
        return os.getenv(
            "GROQ_SECONDARY_MODEL",
            self.raw_config.get("defaults", {}).get("secondary_model", "qwen/qwen3.8-27b")
        )

    def get_qwen_config(self, profile: str) -> Dict[str, Any]:
        """Returns the specific parameter configuration for Qwen as secondary model."""
        qwen_defs = self.raw_config.get("qwen_defaults", {})
        profile_efforts = {
            "fast": "none",
            "standard": "low",
            "deep": "medium",
        }
        effort = (
            qwen_defs.get("profiles", {}).get(profile, {}).get("reasoning_effort")
            or profile_efforts.get(profile, "low")
        )
        return {
            "model": self.secondary_model,
            "reasoning_effort": effort,
            "reasoning_format": qwen_defs.get("reasoning_format", "hidden"),
            "temperature": float(qwen_defs.get("temperature", 0.1)),
        }

    def get_profile_defaults(self, profile: str) -> Dict[str, Any]:
        profiles = self.raw_config.get("profiles", {})
        if profile in profiles:
            return dict(profiles[profile])

        # Built-in fallback profile definitions
        if profile == "deep":
            return {
                "provider": "groq",
                "model": "openai/gpt-oss-120b",
                "reasoning_effort": "high",
                "reasoning_format": "hidden",
                "temperature": 0.1,
                "max_output_tokens": 6000,
                "timeout_seconds": 180,
                "max_retries": 2,
                "tools_allowed": {"web": False, "write": False, "mcp": False},
            }
        elif profile == "fast":
            return {
                "provider": "groq",
                "model": "openai/gpt-oss-20b",
                "reasoning_effort": "low",
                "reasoning_format": "hidden",
                "temperature": 0.2,
                "max_output_tokens": 3000,
                "timeout_seconds": 60,
                "max_retries": 2,
                "tools_allowed": {"web": False, "write": False, "mcp": False},
            }
        else:  # standard
            return {
                "provider": "groq",
                "model": "openai/gpt-oss-120b",
                "reasoning_effort": "medium",
                "reasoning_format": "hidden",
                "temperature": 0.1,
                "max_output_tokens": 4000,
                "timeout_seconds": 120,
                "max_retries": 2,
                "tools_allowed": {"web": False, "write": False, "mcp": False},
            }

    def resolve_agent_config(self, agent_name: str, profile: str = "standard") -> ResolvedAgentConfig:
        """Resolve the configuration of one call. `agent_name` is only a label for logs."""
        merged = self.get_profile_defaults(profile)
        tools_data = merged.get("tools_allowed", {})
        tools = ToolsAllowed(
            web=bool(tools_data.get("web", False)),
            write=bool(tools_data.get("write", False)),
            mcp=bool(tools_data.get("mcp", False)),
        )

        resolved_provider = self.primary_provider
        resolved_model = merged.get("model", "openai/gpt-oss-120b")
        if resolved_provider == "groq":
            env_key = {"deep": "GROQ_DEEP_MODEL", "fast": "GROQ_FAST_MODEL"}.get(profile, "GROQ_DEFAULT_MODEL")
            resolved_model = os.getenv(env_key, resolved_model)
        elif resolved_provider == "gemini":
            resolved_model = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

        fallback_model = os.getenv("GEMINI_MODEL", "gemini-3.6-flash") if "gemini" in self.fallback_providers else None

        return ResolvedAgentConfig(
            agent_name=agent_name,
            profile=profile,
            provider=resolved_provider,
            model=resolved_model,
            secondary_model=self.secondary_model,
            fallback_model=fallback_model,
            reasoning_effort=merged.get("reasoning_effort"),
            reasoning_format=merged.get("reasoning_format", "hidden"),
            temperature=float(merged.get("temperature", 0.1)),
            max_output_tokens=int(merged.get("max_output_tokens", 4000)),
            timeout_seconds=float(merged.get("timeout_seconds", 120.0)),
            max_retries=int(merged.get("max_retries", 2)),
            tools_allowed=tools,
        )

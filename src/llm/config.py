"""
src.llm.config
==============
Declarative configuration management for agents, profiles, and LLM providers.
Loads from config/agents.yaml, agent front matter, and environment variables.
"""

from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml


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
    invokes_llm: bool = True
    migration_status: str = "phase_1"


class LLMConfigManager:
    """Manages profile definitions, agent declarations, and runtime provider configuration."""

    _instance: Optional["LLMConfigManager"] = None

    def __init__(self, config_path: Optional[Path] = None):
        self.project_root = Path(__file__).resolve().parent.parent.parent
        self.config_path = config_path or (self.project_root / "config" / "agents.yaml")
        self.raw_config: Dict[str, Any] = {}
        self._load_config_file()

    def _load_config_file(self) -> None:
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    self.raw_config = yaml.safe_load(f) or {}
            except Exception:
                self.raw_config = {}
        else:
            self.raw_config = {}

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

    def resolve_agent_config(self, agent_name: str) -> ResolvedAgentConfig:
        agent_data = self.raw_config.get("agents", {}).get(agent_name, {})
        profile_name = agent_data.get("profile", "standard")
        profile_defs = self.get_profile_defaults(profile_name)

        # Merge profile defaults with agent-specific overrides
        merged = dict(profile_defs)
        agent_llm = agent_data.get("llm", {})
        merged.update(agent_llm)

        tools_data = agent_data.get("tools_allowed", merged.get("tools_allowed", {}))
        tools = ToolsAllowed(
            web=bool(tools_data.get("web", False)),
            write=bool(tools_data.get("write", False)),
            mcp=bool(tools_data.get("mcp", False)),
        )

        # Environment variable overrides
        resolved_provider = self.primary_provider
        resolved_model = merged.get("model", "openai/gpt-oss-120b")

        # Map environment model overrides
        if resolved_provider == "groq":
            if profile_name == "deep":
                resolved_model = os.getenv("GROQ_DEEP_MODEL", resolved_model)
            elif profile_name == "fast":
                resolved_model = os.getenv("GROQ_FAST_MODEL", resolved_model)
            else:
                resolved_model = os.getenv("GROQ_DEFAULT_MODEL", resolved_model)
        elif resolved_provider == "gemini":
            # Gemini fallback model mapping
            if agent_name == "context_fast":
                resolved_model = os.getenv("CONTEXT_MODEL", "gemini-3.6-flash")
            elif agent_name == "synthesizer_fast":
                resolved_model = os.getenv("SYNTHESIZER_MODEL", "gemini-3.6-flash")
            elif agent_name == "validator":
                resolved_model = os.getenv("VALIDATOR_MODEL", "gemini-3.6-flash")

        # Determine fallback model if Groq is primary
        fallback_model = None
        if "gemini" in self.fallback_providers:
            if agent_name == "context_fast":
                fallback_model = os.getenv("CONTEXT_MODEL", "gemini-3.6-flash")
            elif agent_name == "synthesizer_fast":
                fallback_model = os.getenv("SYNTHESIZER_MODEL", "gemini-3.6-flash")
            elif agent_name == "validator":
                fallback_model = os.getenv("VALIDATOR_MODEL", "gemini-3.6-flash")
            else:
                fallback_model = "gemini-3.6-flash"

        # Special architectural constraint for synthesizer_deep:
        # MUST NEVER allow web, write, or mcp tools
        if agent_name == "synthesizer_deep":
            tools = ToolsAllowed(web=False, write=False, mcp=False)

        return ResolvedAgentConfig(
            agent_name=agent_name,
            profile=profile_name,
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
            invokes_llm=bool(agent_data.get("invokes_llm", True)),
            migration_status=agent_data.get("migration_status", "phase_1"),
        )

"""The LLM as DEEP sees it: a JSON answer to a (system, user) prompt, asked at most once.

Every answer is kept in the `llm_call` table under the hash of its stage and prompt, so the same
prompt is never asked twice: a run without new documents spends no tokens.

Backends (chosen in Ajustes; else environment variable DEEP_LLM_BACKEND; else config/deep.json):
- api:   src/llm (Groq, Gemini... configurable). If the daily quota runs out, DEEP stops and the next
         run continues where it left off.
- skill: the prompt is written to data/deep/queue/<key>.request.json and the run goes on with what
         it can; the project skill `deep-llm` writes <key>.response.json; the next run picks it up.
- none:  no LLM at all. DEEP stops after the Python figures with a basic sheet (src/deep/run.basic_sheet).
"""
import hashlib
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from src.db import upsert
from src.deep.config import load
from src.screening.config.settings import settings


class QuotaExhausted(RuntimeError):
    """The provider's daily quota is used up: stop and resume another day."""


class Unavailable(RuntimeError):
    """No provider could answer this request now (too large for the plan, overloaded): the company
    stays at its stage and the next one goes on."""


def env_or_config_backend() -> str:
    cfg = load()["llm"]
    return os.getenv(cfg["backend_env"], cfg["default_backend"]).strip().lower()


def backend() -> str:
    """skill, api or none. The mode chosen in Ajustes wins over DEEP_LLM_BACKEND and config/deep.json."""
    from src import user_settings
    return user_settings.stored().get("deep_llm_mode") or env_or_config_backend()


def queue_dir() -> Path:
    return settings.DATA_DIR / "deep" / "queue"


def _key(stage: str, system: str, user: str) -> str:
    return hashlib.sha256(f"{stage}\n{system}\n{user}".encode("utf-8")).hexdigest()[:32]


def parse_json(text: str) -> Dict[str, Any]:
    """The JSON object of an answer (tolerates code fences and text around it)."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        i, j = t.find("{"), t.rfind("}")
        if i < 0 or j <= i:
            raise
        return json.loads(t[i:j + 1])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cached(conn: sqlite3.Connection, key: str) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT response FROM llm_call WHERE key=?", (key,)).fetchone()
    return json.loads(row["response"]) if row else None


def ask(conn: sqlite3.Connection, stage: str, system: str, user: str) -> tuple:
    """(key, answer); answer is None while the skill has not answered yet."""
    key = _key(stage, system, user)
    hit = cached(conn, key)
    if hit is not None:
        return key, hit
    if backend() == "none":
        raise Unavailable("modo sin LLM elegido en Ajustes")
    cpt = load()["reading"]["chars_per_token"]
    if backend() == "skill":
        q = queue_dir()
        req, resp = q / f"{key}.request.json", q / f"{key}.response.json"
        if resp.is_file():
            answer = parse_json(resp.read_text(encoding="utf-8"))
            _store(conn, key, stage, "skill", "claude-code", "skill", len(system + user) // cpt,
                   len(resp.read_text(encoding="utf-8")) // cpt, None, answer)
            req.unlink(missing_ok=True)
            resp.unlink(missing_ok=True)
            return key, answer
        if not req.is_file():
            q.mkdir(parents=True, exist_ok=True)
            req.write_text(json.dumps({"key": key, "stage": stage, "system": system, "user": user,
                                       "created_at": _now()}, ensure_ascii=False, indent=1), encoding="utf-8")
        return key, None
    return key, _ask_api(conn, key, stage, system, user)


def _ask_api(conn, key, stage, system, user) -> Dict[str, Any]:
    from src.llm import LLMRequest, LLMRouter
    from src.llm.exceptions import LLMDailyQuotaError, LLMProviderUnavailableError

    profile = load()["llm"]["profiles"].get(stage.split(":")[0], "standard")
    start = time.time()
    try:
        r = LLMRouter.get_instance().generate(LLMRequest(
            agent_name=f"deep_{stage.split(':')[0]}", profile=profile, system_instruction=system, prompt=user,
            response_format={"type": "json_object"}))
    except LLMDailyQuotaError as e:
        raise QuotaExhausted(str(e)) from e
    except LLMProviderUnavailableError as e:
        raise Unavailable(str(e)) from e
    answer = parse_json(r.content)
    _store(conn, key, stage, "api", r.provider, r.model, r.usage.prompt_tokens, r.usage.completion_tokens,
           time.time() - start, answer)
    return answer


def _store(conn, key, stage, backend_name, provider, model, tin, tout, seconds, answer) -> None:
    upsert(conn, "llm_call", {"key": key, "stage": stage, "backend": backend_name, "provider": provider,
                              "model": model, "tokens_in": tin, "tokens_out": tout, "seconds": seconds,
                              "created_at": _now(), "response": json.dumps(answer, ensure_ascii=False)}, ["key"])
    conn.commit()


def pending() -> int:
    q = queue_dir()
    return len(list(q.glob("*.request.json"))) if q.is_dir() else 0


def answered() -> int:
    """Answers the skill has written that no DEEP run has picked up yet."""
    q = queue_dir()
    return len(list(q.glob("*.response.json"))) if q.is_dir() else 0

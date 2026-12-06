"""Single source of truth for user-facing Spanish labels across the entire app.

Internal identifiers (MID_LARGE_COMPOUNDER, NO_VALID_ENTRY, fast_candidate, …) never leak into
templates or messages: every screen reads display names from here.
"""
from __future__ import annotations

from typing import Dict, Optional

# Canonical strategy keys (CLI / config file stem / DB strategy_id)
STRATEGY_SPECS = (
    {
        "strategy_id": "VALUE_INVESTING",
        "cli_key": "value-investing",
        "config_file": "value_investing.json",
        "default_label": "Value Investing",
    },
    {
        "strategy_id": "MID_LARGE_COMPOUNDER",
        "cli_key": "mid-large",
        "config_file": "mid_large.json",
        "default_label": "Compounders",
    },
    {
        "strategy_id": "SMALL_CAP_ASYMMETRY",
        "cli_key": "small",
        "config_file": "small_cap.json",
        "default_label": "Small Caps",
    },
)

VALID_STRATEGIES = tuple(s["strategy_id"] for s in STRATEGY_SPECS)
CLI_KEY_BY_STRATEGY: Dict[str, str] = {s["strategy_id"]: s["cli_key"] for s in STRATEGY_SPECS}
STRATEGY_BY_CLI_KEY: Dict[str, str] = {
    s["cli_key"]: s["strategy_id"] for s in STRATEGY_SPECS
}
STRATEGY_BY_CLI_KEY.update({
    "value_investing": "VALUE_INVESTING",
    "value": "VALUE_INVESTING",
    "mid_large": "MID_LARGE_COMPOUNDER",
    "mid_large_compounder": "MID_LARGE_COMPOUNDER",
    "small_cap": "SMALL_CAP_ASYMMETRY",
    "small-cap": "SMALL_CAP_ASYMMETRY",
    "small_cap_asymmetry": "SMALL_CAP_ASYMMETRY",
})

STAGE_LABELS: Dict[str, str] = {
    "fast_blocked": "Descartada en FAST",
    "fast_candidate": "Candidata FAST",
    "deep_in_progress": "DEEP en curso",
    "deep_done": "DEEP completado",
    "technical_done": "Plan técnico disponible",
    "watchlist": "En Watchlist",
    "portfolio": "En Cartera",
    "exited": "Posición cerrada",
}

STAGE_COLORS: Dict[str, str] = {
    "fast_blocked": "none",
    "fast_candidate": "blue",
    "deep_in_progress": "amber",
    "deep_done": "blue",
    "technical_done": "blue",
    "watchlist": "blue",
    "portfolio": "green",
    "exited": "none",
}

DEEP_STAGE_LABELS: Dict[str, str] = {
    "collect": "Recogiendo documentos",
    "reading": "Leyendo informes SEC",
    "news": "Analizando noticias",
    "growth_bottom_up": "Estimando crecimiento (abajo arriba)",
    "growth_top_down": "Estimando crecimiento (sector)",
    "thesis": "Construyendo tesis",
    "antithesis": "Construyendo antítesis",
    "smell_test": "Prueba de coherencia",
    "write": "Redactando ficha",
    "done": "Completado",
}

FAST_GATE_LABELS: Dict[str, str] = {
    "auto": "Selección automática",
    "manual": "Elegible manualmente",
    "blocked": "No elegible",
}

ACTION_LABELS: Dict[str, str] = {
    "run_deep": "Analizar DEEP",
    "continue_deep": "Continuar DEEP",
    "review_deep": "Revisar DEEP",
    "run_technical": "Calcular análisis técnico",
    "investable": "Añadir a Cartera o Watchlist",
    "watchlist_or_technical": "Añadir a Watchlist o calcular análisis técnico",
    "monitor": "Seguimiento activo",
    "none": "Sin acción disponible",
}

REVIEW_KIND_LABELS: Dict[str, str] = {
    "none": "Al día",
    "price_only": "Solo ajuste de precio",
    "deep_required": "Requiere revisar DEEP",
}

THESIS_STATE_LABELS: Dict[str, str] = {
    "intacta": "Tesis intacta",
    "reforzada": "Tesis reforzada",
    "debilitada": "Tesis debilitada",
    "rota": "Tesis rota",
}

TASK_STATUS_LABELS: Dict[str, str] = {
    "running": "En curso",
    "done": "Completada",
    "error": "Error",
    "cancelled": "Cancelada",
}

EXTERNAL_STRATEGY_ID = "EXTERNAL"


def strategy_label(strategy_id: Optional[str]) -> str:
    """User-facing Spanish name of a strategy (reads `config/portfolio.json` `strategies`)."""
    from src.portfolio.config import load as load_pf_cfg

    raw = (strategy_id or "").strip().upper().replace("-", "_")
    if not raw or raw in ("UNASSIGNED", "EXTERNAL"):
        return load_pf_cfg().get("strategies", {}).get("EXTERNAL", "Externa (sin análisis)")
    mapping = load_pf_cfg().get("strategies") or {}
    if raw in mapping:
        return str(mapping[raw])
    norm = STRATEGY_BY_CLI_KEY.get(raw.lower())
    if norm and norm in mapping:
        return str(mapping[norm])
    return raw.replace("_", " ").title()


def strategy_cli_key(strategy_id: Optional[str]) -> str:
    """Canonical CLI key (`value-investing`, `mid-large`, `small`) for a strategy id or alias."""
    raw = (strategy_id or "").strip()
    low = raw.lower()
    if low in ("value-investing", "mid-large", "small"):
        return low
    sid = STRATEGY_BY_CLI_KEY.get(low) or STRATEGY_BY_CLI_KEY.get(low.replace("-", "_")) or raw.upper()
    return CLI_KEY_BY_STRATEGY.get(sid, low)


def normalize_strategy_id(raw: Optional[str], allow_external: bool = True) -> str:
    """Normalizes any strategy alias into the canonical uppercase ID."""
    if not raw or not str(raw).strip():
        return EXTERNAL_STRATEGY_ID if allow_external else ""
    low = str(raw).strip().lower()
    if low in ("external", "externa", "unassigned", "sin_tesis", "sin_analisis"):
        return EXTERNAL_STRATEGY_ID if allow_external else ""
    sid = STRATEGY_BY_CLI_KEY.get(low) or STRATEGY_BY_CLI_KEY.get(low.replace("-", "_"))
    if sid:
        return sid
    up = str(raw).strip().upper().replace("-", "_")
    return up


def stage_label(stage: Optional[str]) -> str:
    return STAGE_LABELS.get(str(stage or ""), str(stage or "—"))


def stage_color(stage: Optional[str]) -> str:
    return STAGE_COLORS.get(str(stage or ""), "none")


def deep_stage_label(stage: Optional[str]) -> str:
    return DEEP_STAGE_LABELS.get(str(stage or ""), str(stage or "—"))


def action_label(action: Optional[str]) -> str:
    return ACTION_LABELS.get(str(action or ""), str(action or "—"))


def review_kind_label(kind: Optional[str]) -> str:
    return REVIEW_KIND_LABELS.get(str(kind or ""), str(kind or "—"))


def fast_gate_label(gate: Optional[str]) -> str:
    return FAST_GATE_LABELS.get(str(gate or ""), str(gate or "—"))

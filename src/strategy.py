"""A strategy: one JSON file (config/strategies/<name>.json) that defines every stage of FAST for it.

    hygiene   what is not analysed: SIC codes and sector profiles left out, foreign issuers, required metrics
    mandate   the strategy's hard rules (src/screening/rules.py)

The file is read and checked once: unknown keys of a section, malformed rules and metrics that are not in
the catalog stop the run with a clear error. A strategy is named by its key (mid-large, small) or by the
path of its file, so a new strategy needs no code.
"""
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from src.financials.catalog import require
from src.screening import rules
from src.screening.sectors import profile_names

STRATEGIES_DIR = Path(__file__).resolve().parents[1] / "config" / "strategies"
STRATEGY_FILES = {"mid-large": "mid_large.json", "small": "small_cap.json"}
SCHEMA_VERSION = "3"
HYGIENE_KEYS = {"description", "exclude_sic", "exclude_profiles", "exclude_foreign_issuers", "required_metrics"}


class StrategyError(ValueError):
    pass


def path_of(name: str) -> Path:
    if name in STRATEGY_FILES:
        return STRATEGIES_DIR / STRATEGY_FILES[name]
    p = Path(name)
    if p.suffix == ".json" and p.is_file():
        return p.resolve()
    raise StrategyError(f"Unknown strategy {name!r}: use one of {sorted(STRATEGY_FILES)} or the path of a strategy file")


def key_of(name: str) -> str:
    """Short name used in file names: the CLI key, or the file name of a strategy given by path."""
    return name if name in STRATEGY_FILES else Path(name).stem


@lru_cache(maxsize=None)
def load(name: str) -> Dict[str, Any]:
    path = path_of(name)
    data = json.loads(path.read_text(encoding="utf-8"))
    where = f"Strategy {path.name}"
    for key in ("strategy_id", "strategy_version", "schema_version", "hygiene", "mandate"):
        if key not in data:
            raise StrategyError(f"{where}: missing '{key}'")
    if str(data["schema_version"]) != SCHEMA_VERSION:
        raise StrategyError(f"{where}: schema_version {data['schema_version']!r}, expected {SCHEMA_VERSION!r}")
    hyg = data["hygiene"]
    unknown = set(hyg) - HYGIENE_KEYS
    if unknown:
        raise StrategyError(f"{where}: unknown keys in hygiene: {sorted(unknown)}")
    bad = set(hyg.get("exclude_profiles", [])) - set(profile_names())
    if bad:
        raise StrategyError(f"{where}: hygiene.exclude_profiles names unknown profiles {sorted(bad)}")
    try:
        rules.validate(data["mandate"], profile_names(), "mandate")
    except rules.RuleError as e:
        raise StrategyError(f"{where}: {e}") from None
    require(metric_names(data), where)
    return data


def metric_names(data: Dict[str, Any]) -> List[str]:
    return sorted(set(rules.metrics_of(data["mandate"])) | set(data["hygiene"].get("required_metrics", [])))

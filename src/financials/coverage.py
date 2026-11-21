"""Coverage of every catalog metric in a run: how many companies have it and why the rest do not.

Written into the run folder as metric_coverage.json, one section per population (universe,
survivors of the filter, scored companies).
"""
import json
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, Mapping

from src.financials.catalog import REASONS, catalog

FILE = "metric_coverage.json"


def statuses(values: Mapping) -> Dict[str, str]:
    """{metric: status} of one company (what the coverage counts)."""
    return {name: v.status for name, v in values.items()}


def count(per_company: Iterable[Dict[str, str]]) -> Dict[str, Dict[str, int]]:
    counters: Dict[str, Counter] = {}
    n = 0
    for st in per_company:
        n += 1
        for name, status in st.items():
            counters.setdefault(name, Counter())[status] += 1
    return {"companies": n, "metrics": {name: dict(c) for name, c in sorted(counters.items())}}


def write(run_dir: str, population: str, per_company: Iterable[Dict[str, str]]) -> None:
    """Adds (or replaces) one population's section in the run's metric_coverage.json."""
    path = Path(run_dir) / FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    data.setdefault("reasons", REASONS)
    data.setdefault("definitions", {m.name: {"definition": m.definition, "window": m.window, "unit": m.unit}
                                    for m in catalog().values()})
    data[population] = count(per_company)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

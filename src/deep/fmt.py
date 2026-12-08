"""Spanish number formatting for DEEP (texts, tables, charts and markers).

Format:
- Thousands separator `.` and decimal `,`: `5.577 M$`, `6,3 %`, `77,94 $`.
- Differences between two percentages in `puntos` (`3,3 puntos`, `-6,1 puntos`), not `%`.
"""
import re
from typing import Optional

from src.deep.config import load


def num(v: Optional[float], decimals: int = 0, sign: bool = False) -> Optional[str]:
    if v is None:
        return None
    if abs(v) < 0.5 * 10 ** (-decimals):
        v = 0.0
    fmt = f"{v:+,.{decimals}f}" if sign else f"{v:,.{decimals}f}"
    return fmt.replace(",", "_").replace(".", ",").replace("_", ".")


def pct(v: Optional[float], decimals: int = 1, sign: bool = False) -> Optional[str]:
    if v is None:
        return None
    return f"{num(v * 100, decimals, sign)} %"


def pts(v: Optional[float], decimals: int = 1, sign: bool = False) -> Optional[str]:
    if v is None:
        return None
    val = v * 100
    word = "punto" if decimals == 0 and abs(round(val)) == 1 else "puntos"
    return f"{num(val, decimals, sign)} {word}"


def usd(v: Optional[float], decimals: int = 0, sign: bool = False) -> Optional[str]:
    if v is None:
        return None
    return f"{num(v / 1e6, decimals, sign)} M$"


def price(v: Optional[float], decimals: int = 2) -> Optional[str]:
    if v is None:
        return None
    return f"{num(v, decimals)} $"


def millions(v: Optional[float], decimals: int = 1) -> Optional[str]:
    if v is None:
        return None
    return f"{num(v / 1e6, decimals)} M"


def unit(name: str) -> str:
    v = load()["variables"]
    return (v.get(name) or v.get(name.split(":")[0] + ":*") or {}).get("unit", "pct")


def signal_value(name: str, v: Optional[float]) -> str:
    if v is None:
        return "sin dato"
    u = unit(name)
    if u == "days":
        return f"{num(v, 0)} días"
    if u == "months":
        return f"{num(v, 0)} meses"
    if u == "price":
        return price(v, 2)
    if u == "usd":
        return usd(v, 0)
    if u == "count":
        return num(v, 0) if abs(v - round(v)) < 1e-9 else num(v, 2)
    if u == "ratio":
        return num(v, 2)
    if u == "percentile":
        return f"percentil {num(v * 100, 0)}"
    if u == "pts":
        return pts(v, 1)
    return pct(v, 1)


_CITATION = re.compile(r"\s*[\[(]\s*(?:[A-Z]{1,2}:[\w.\-]+|F\d+)(?:\s*,\s*(?:[A-Z]{1,2}:[\w.\-]+|F\d+))*\s*[\])]")
_EN_DECIMAL = re.compile(r"(?<![\d.,])(\d+)\.(\d{1,2})(?![\d.])")
_PCT_NO_SPACE = re.compile(r"(\d)%")


def clean_text(s: Optional[str]) -> str:
    """LLM-written prose for the screen: drops internal citation markers (`[S:dso_days]`,
    `(S:dio_days, F1922)`) and writes decimals the Spanish way (`12.0%` -> `12,0 %`)."""
    if not s:
        return ""
    out = _CITATION.sub("", s)
    out = _EN_DECIMAL.sub(r"\1,\2", out)
    out = _PCT_NO_SPACE.sub(r"\1 %", out)
    return re.sub(r"\s+([.,;:])", r"\1", out).strip()

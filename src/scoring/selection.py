"""Selection for DEEP: quality and price combined, with a cap and a retention margin.

strategy["selection"]:
    min_quality        quality (after penalties) needed to be considered
    quality_exponent   a in S = Q^a × V^(1−a) (geometric: a very dear company is not saved by being excellent,
                       nor a very cheap one by being cheap; a = 1 is quality only)
    max_companies      how many go to DEEP (its LLM is free and limited)
    retention_rank     a company selected in the previous run of the strategy stays while it is eligible and
                       ranks within max_companies + retention_rank, so the selection does not change by noise
Eligible: survivor of the filter and of distress, quality coverage complete, quality >= min_quality, a
valuation score and not held back by the contrast with its 10-K (src/scoring/contrast.py).
"""
from typing import Any, Dict, Iterable, List, Optional


def combined(q: Optional[float], v: Optional[float], a: float) -> Optional[float]:
    if q is None or v is None:
        return None
    return round((max(q, 0.0) ** a) * (max(v, 0.0) ** (1.0 - a)), 2)


def select(companies: List[Dict[str, Any]], sel: Dict[str, Any], previous: Iterable[str] = (),
           held: Optional[Dict[str, str]] = None) -> Dict[str, Dict[str, Any]]:
    """companies: [{"ticker", "quality", "valuation", "covered"}] (survivors); held: {ticker: reason} kept out.
    Returns {ticker: decision}."""
    a, n, buf, qmin = sel["quality_exponent"], sel["max_companies"], sel["retention_rank"], sel["min_quality"]
    previous = set(previous)
    out, eligible = {}, []
    for c in companies:
        s = combined(c["quality"], c["valuation"], a)
        why = []
        if not c["covered"]:
            why.append("quality coverage incomplete (a pillar without enough data)")
        if c["quality"] is None or c["quality"] < qmin:
            why.append(f"quality {c['quality']} < {qmin:g}")
        if c["valuation"] is None:
            why.append("no valuation score")
        if held and c["ticker"] in held:
            why.append(held[c["ticker"]])
        out[c["ticker"]] = {"combined": s, "rank": None, "selected": False, "previous": c["ticker"] in previous,
                            "reason": "; ".join(why)}
        if not why:
            eligible.append((s, c["ticker"]))
    eligible.sort(key=lambda x: (-x[0], x[1]))
    for i, (_, t) in enumerate(eligible, 1):
        out[t]["rank"] = i
    kept = [t for _, t in eligible if t in previous and out[t]["rank"] <= n + buf]
    chosen = kept[:n]
    for _, t in eligible:
        if len(chosen) >= n:
            break
        if t not in chosen:
            chosen.append(t)
    for t in chosen:
        d = out[t]
        d["selected"] = True
        d["reason"] = (f"rank {d['rank']}, kept from the previous run (within {n} + {buf})" if d["rank"] > n
                       else f"rank {d['rank']} of {len(eligible)} eligible")
    for _, t in eligible:
        if not out[t]["selected"]:
            out[t]["reason"] = f"rank {out[t]['rank']}: outside the {n} selected"
    return out

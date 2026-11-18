from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def classify_and_resolve_issuer_securities(sec_list: List[dict], cik: str) -> Dict[str, Any]:
    """
    Classifies securities for a single CIK into eligible common equity share classes
    and excluded non-common securities (warrants, units, rights, preferreds, debt/baby-bonds).
    
    Zero company-specific rules: strictly driven by pattern and suffix heuristics.
    """
    cik_norm = str(cik or "").strip().zfill(10)
    eligible: List[dict] = []
    excluded: List[dict] = []

    for s in sec_list:
        sym = str(s.get("symbol", "")).strip().upper()
        if not sym:
            continue

        category: Optional[str] = None
        if sym.endswith(("-WT", ".WT", "WS", "WW", "+", "/WS")) or (sym.endswith("W") and len(sym) > 3):
            category = "EQUITY_WARRANT"
        elif sym.endswith(("-UN", ".UN", "-U", "=")) or (sym.endswith("U") and len(sym) > 3):
            category = "UNIT"
        elif sym.endswith(("-RT", ".RT", "VR")) or (sym.endswith("R") and len(sym) > 4):
            category = "RIGHT"
        elif any(p in sym for p in ["-P", ".PR", "-PR", "/PR"]) or (sym.endswith("P") and len(sym) > 4):
            category = "PREFERRED_STOCK"

        if category:
            excluded.append({"symbol": sym, "reason": category})
        else:
            eligible.append(s)

    # Debt / Senior Note / Baby-bond filter when multiple candidates share CIK
    if len(eligible) > 1:
        symbols = [str(e.get("symbol", "")).strip().upper() for e in eligible]
        shortest = min(symbols, key=lambda s: (len(s), s))
        clean_eligible: List[dict] = []
        for e in eligible:
            sym = str(e.get("symbol", "")).strip().upper()
            is_debt = False
            if sym != shortest and sym.startswith(shortest):
                suffix = sym[len(shortest):]
                standard_suffixes = {
                    "-A", ".A", "/A", "A", "L",
                    "-B", ".B", "/B", "B",
                    "-C", ".C", "/C", "C",
                    "-K", ".K", "K",
                }
                if suffix not in standard_suffixes:
                    is_debt = True
            elif len(shortest) == 4 and len(sym) == 4 and sym[:2] == shortest[:2] and sym.endswith(("BG", "NT", "NO")):
                is_debt = True

            if is_debt:
                excluded.append({"symbol": sym, "reason": "DEBT_NOTE"})
            else:
                clean_eligible.append(e)
        eligible = clean_eligible

    if not eligible:
        return {
            "canonical_issuer_key": cik_norm,
            "canonical_security_key": None,
            "winner": None,
            "classes_included": [],
            "excluded_non_common_securities": excluded,
            "secondary_securities": [str(s.get("symbol", "")).strip().upper() for s in sec_list],
            "is_multi_class": False,
        }

    def _precedence_rank(cand: dict) -> int:
        sym = str(cand.get("symbol", "")).strip().upper()
        if sym.endswith("A") or sym.endswith("L"):
            return 0
        if sym.endswith("B") or sym.endswith("C"):
            return 2
        return 1

    eligible.sort(
        key=lambda x: (
            _precedence_rank(x),
            len(str(x.get("symbol", "")).strip()),
            str(x.get("symbol", "")).strip().upper(),
        )
    )

    winner = eligible[0]
    classes_included = [str(e.get("symbol", "")).strip().upper() for e in eligible]
    winner_sym = str(winner.get("symbol", "")).strip().upper()

    return {
        "canonical_issuer_key": cik_norm,
        "canonical_security_key": winner_sym,
        "winner": winner,
        "classes_included": classes_included,
        "excluded_non_common_securities": excluded,
        "secondary_securities": [
            str(s.get("symbol", "")).strip().upper()
            for s in sec_list
            if str(s.get("symbol", "")).strip().upper() != winner_sym
        ],
        "is_multi_class": len(classes_included) > 1,
    }


def _split_sep_common_root(symbol: str) -> Tuple[str, str]:
    """Splits explicit class suffixes (-A/-B/-C/-K/-V, .A, /A) from a common equity symbol."""
    sym = str(symbol or "").strip().upper()
    for sep in ("-", ".", "/"):
        if sep in sym:
            base, suf = sym.rsplit(sep, 1)
            if base and suf in {"A", "B", "C", "K", "V"}:
                return base, suf
            return sym, ""
    return sym, ""


def _same_common_root_pair(sym_a: str, sym_b: str) -> bool:
    """Returns True when two non-excluded equity symbols share a common-stock ticker root."""
    a = str(sym_a or "").strip().upper()
    b = str(sym_b or "").strip().upper()
    if not a or not b or a == b:
        return a == b and bool(a)

    base_a, suf_a = _split_sep_common_root(a)
    base_b, suf_b = _split_sep_common_root(b)
    if suf_a or suf_b:
        return base_a == base_b

    class_letters = {"A", "B", "C", "K", "L", "V"}
    if len(a) >= 3 and len(b) == len(a) + 1 and b.startswith(a) and b[-1] in class_letters:
        return True
    if len(b) >= 3 and len(a) == len(b) + 1 and a.startswith(b) and a[-1] in class_letters:
        return True
    if (
        len(a) >= 5
        and len(a) == len(b)
        and a[:-1] == b[:-1]
        and a[-1] in {"A", "B", "C", "K", "L"}
        and b[-1] in {"A", "B", "C", "K", "L"}
    ):
        return True
    return False


def resolve_same_root_common_classes(
    symbols: List[str],
    cik: str = "0000000000",
    primary_symbol: Optional[str] = None,
) -> List[str]:
    """Resolves same-root common share classes symmetrically regardless of input order."""
    ordered_syms = list(
        dict.fromkeys(str(s or "").strip().upper() for s in symbols if str(s or "").strip())
    )
    if not ordered_syms:
        return []

    sec_list = [{"symbol": s} for s in ordered_syms]
    res = classify_and_resolve_issuer_securities(sec_list, cik)
    eligible = list(res.get("classes_included") or [])
    if not eligible:
        return []

    anchor = str(primary_symbol or "").strip().upper()
    if not anchor or anchor not in eligible:
        anchor = res.get("canonical_security_key") or eligible[0]

    same_root = [anchor]
    for s in ordered_syms:
        if s != anchor and s in eligible and _same_common_root_pair(anchor, s):
            same_root.append(s)
    return same_root


def resolve_common_share_classes_from_universe_entry(entry: Dict[str, Any]) -> List[str]:
    """Resolves same-root common share classes from a canonical universe entry."""
    primary = str(entry.get("symbol") or entry.get("ticker") or "").strip().upper()
    cik = str(entry.get("cik") or "0000000000").strip().zfill(10)
    combined: List[str] = []
    if primary:
        combined.append(primary)
    for item in entry.get("classes_included") or []:
        s = str(item or "").strip().upper()
        if s and s not in combined:
            combined.append(s)
    for item in entry.get("secondary_securities") or []:
        s = str(item or "").strip().upper()
        if s and s not in combined:
            combined.append(s)
    if len(combined) <= 1:
        return combined
    resolved = resolve_same_root_common_classes(combined, cik=cik, primary_symbol=primary or None)
    return resolved or ([primary] if primary else [])


def deduplicate_candidates_by_cik(candidates: List[Any]) -> Tuple[List[Any], List[Dict[str, Any]]]:
    """
    Groups candidates by 10-digit normalized CIK and ensures strictly 1 candidate per unique CIK
    using classify_and_resolve_issuer_securities.
    """
    from collections import defaultdict

    def _get_item_cik_sym(item: Any) -> Tuple[str, str]:
        if isinstance(item, dict):
            sym = item.get("symbol") or item.get("ticker") or ""
            cik = item.get("cik") or ""
        elif hasattr(item, "candidate"):
            sym = getattr(item.candidate, "ticker", "") or getattr(item.candidate, "symbol", "")
            cik = getattr(item.candidate, "cik", "")
        else:
            sym = getattr(item, "ticker", "") or getattr(item, "symbol", "")
            cik = getattr(item, "cik", "")
        return str(cik or "").strip().zfill(10), str(sym or "").strip().upper()

    by_cik = defaultdict(list)
    for c in candidates:
        cik_norm, sym = _get_item_cik_sym(c)
        by_cik[cik_norm].append((c, sym))

    deduplicated_candidates: List[Any] = []
    excluded_duplicates: List[Dict[str, Any]] = []

    for cik_norm in sorted(by_cik.keys()):
        items_with_sym = by_cik[cik_norm]
        sec_list = [{"symbol": sym, "_orig": item} for item, sym in items_with_sym]
        res = classify_and_resolve_issuer_securities(sec_list, cik_norm)
        winner_sym = res.get("canonical_security_key")

        if winner_sym:
            winner_item = next(item for item, sym in items_with_sym if sym == winner_sym)
            deduplicated_candidates.append(winner_item)
            for item, sym in items_with_sym:
                if sym != winner_sym:
                    reason = "SECONDARY_COMMON_CLASS" if sym in res["classes_included"] else "EXCLUDED_NON_COMMON"
                    excluded_duplicates.append({
                        "cik": cik_norm,
                        "symbol": sym,
                        "reason": reason,
                        "canonical_security": winner_sym,
                    })
        else:
            for item, sym in items_with_sym:
                excluded_duplicates.append({
                    "cik": cik_norm,
                    "symbol": sym,
                    "reason": "ALL_DERIVATIVES",
                    "canonical_security": None,
                })

    return deduplicated_candidates, excluded_duplicates


def resolve_issuer_capitalization(
    canonical_issuer_key: str,
    canonical_security_key: str,
    classes_included: Optional[List[str]] = None,
    class_shares: Optional[Dict[str, Optional[float]]] = None,
    class_prices: Optional[Dict[str, Optional[float]]] = None,
    unlisted_convertible_classes: Optional[Dict[str, str]] = None,
    point_in_time_share_facts: Optional[List[dict]] = None,
    basic_weighted_avg_share_facts: Optional[List[dict]] = None,
    diluted_weighted_avg_share_facts: Optional[List[dict]] = None,
    primary_price: Optional[float] = None,
    primary_price_effective_at: str = "",
    primary_price_source: str = "MARKET_DATA",
    data_cutoff: str = "",
) -> Dict[str, Any]:
    """
    Deterministically resolves issuer-level total shares, common classes, and reconciled market capitalization.
    Enforces that multi-class issuers sum class_shares * class_price across all common classes,
    and returns INSUFFICIENT_MULTI_CLASS_DATA when class shares or class prices are missing.
    """
    cik_norm = str(canonical_issuer_key or "").strip().zfill(10)
    sec_key = str(canonical_security_key or "").strip().upper()

    raw_classes = classes_included or ([sec_key] if sec_key else [])
    cls_list = list(dict.fromkeys([str(c).strip().upper() for c in raw_classes if str(c).strip()]))
    if not cls_list and sec_key:
        cls_list = [sec_key]

    norm_cutoff = str(data_cutoff or "")[:10]

    def _filter_and_sort(facts: Optional[List[dict]]) -> List[dict]:
        if not facts:
            return []
        filtered: List[dict] = []
        for f in facts:
            if not isinstance(f, dict):
                continue
            filed = str(f.get("filed") or "")[:10]
            if norm_cutoff and filed and filed > norm_cutoff:
                continue
            if f.get("val") is not None and f.get("end"):
                filtered.append(f)
        filtered.sort(
            key=lambda x: (str(x.get("end") or "")[:10], str(x.get("filed") or "")[:10]),
            reverse=True,
        )
        return filtered

    clean_pit = _filter_and_sort(point_in_time_share_facts)
    clean_basic = _filter_and_sort(basic_weighted_avg_share_facts)
    clean_diluted = _filter_and_sort(diluted_weighted_avg_share_facts)

    if clean_pit:
        latest_pit = clean_pit[0]
        S_pit: Optional[float] = float(latest_pit.get("shares_adjusted", latest_pit["val"]))
        end_pit: Optional[str] = str(latest_pit.get("end") or "")[:10]
        pit_tag: Optional[str] = str(latest_pit.get("source_tag") or "")
    else:
        S_pit = None
        end_pit = None
        pit_tag = None

    if clean_basic:
        latest_basic = clean_basic[0]
        S_basic: Optional[float] = float(latest_basic.get("shares_adjusted", latest_basic["val"]))
        end_basic: Optional[str] = str(latest_basic.get("end") or "")[:10]
    elif clean_diluted:
        latest_basic = clean_diluted[0]
        S_basic = float(latest_basic.get("shares_adjusted", latest_basic["val"]))
        end_basic = str(latest_basic.get("end") or "")[:10]
    else:
        S_basic = None
        end_basic = None

    # Classify shares_scope_classification
    if S_pit is not None and S_pit > 0:
        if S_basic is not None and S_basic > 0 and end_pit and end_basic:
            try:
                d_pit = datetime.strptime(end_pit, "%Y-%m-%d").date()
                d_basic = datetime.strptime(end_basic, "%Y-%m-%d").date()
                days_lag = (d_basic - d_pit).days
                if days_lag > 365:
                    shares_scope_classification = "STALE_POINT_IN_TIME_SHARES"
                elif (S_pit / S_basic) < 0.85:
                    shares_scope_classification = "SINGLE_CLASS_PARTIAL_SHARES"
                    if len(cls_list) == 1:
                        cls_list.append("UNREPORTED_SECONDARY_COMMON_CLASS")
                else:
                    shares_scope_classification = "ISSUER_TOTAL_SHARES"
            except Exception:
                shares_scope_classification = "ISSUER_TOTAL_SHARES"
        else:
            shares_scope_classification = "ISSUER_TOTAL_SHARES"
    else:
        shares_scope_classification = "MISSING_POINT_IN_TIME_SHARES"

    # Build resolved_class_shares and resolved_class_prices
    resolved_class_shares: Dict[str, Optional[float]] = {}
    resolved_class_prices: Dict[str, Optional[float]] = {}

    if class_shares:
        for k, v in class_shares.items():
            uk = str(k).strip().upper()
            if uk not in cls_list:
                cls_list.append(uk)
            resolved_class_shares[uk] = float(v) if (v is not None and v > 0) else None

    if class_prices:
        for k, v in class_prices.items():
            uk = str(k).strip().upper()
            if uk not in cls_list:
                cls_list.append(uk)
            resolved_class_prices[uk] = float(v) if (v is not None and v > 0) else None

    for c in cls_list:
        resolved_class_shares.setdefault(c, None)
        resolved_class_prices.setdefault(c, None)

    if primary_price is not None and primary_price > 0 and resolved_class_prices.get(sec_key) is None:
        resolved_class_prices[sec_key] = float(primary_price)

    if unlisted_convertible_classes:
        for u_cls, ref_cls in unlisted_convertible_classes.items():
            u_k = str(u_cls).strip().upper()
            r_k = str(ref_cls).strip().upper()
            if u_k in resolved_class_prices and resolved_class_prices[u_k] is None and resolved_class_prices.get(r_k) is not None:
                resolved_class_prices[u_k] = float(resolved_class_prices[r_k])

    if len(cls_list) == 1 and shares_scope_classification == "ISSUER_TOTAL_SHARES" and S_pit is not None and S_pit > 0:
        if resolved_class_shares.get(sec_key) is None:
            resolved_class_shares[sec_key] = float(S_pit)

    # Resolution
    is_multi_class = (len(cls_list) > 1) or (shares_scope_classification == "SINGLE_CLASS_PARTIAL_SHARES")

    if is_multi_class:
        all_shares_present = all(
            resolved_class_shares.get(c) is not None and resolved_class_shares[c] > 0
            for c in cls_list
        )
        all_prices_present = all(
            resolved_class_prices.get(c) is not None and resolved_class_prices[c] > 0
            for c in cls_list
        )

        if all_shares_present and all_prices_present:
            issuer_total_shares: Optional[float] = float(sum(resolved_class_shares[c] for c in cls_list))
            class_market_caps = {
                c: float(resolved_class_shares[c]) * float(resolved_class_prices[c])
                for c in cls_list
            }
            issuer_market_cap: Optional[float] = float(sum(class_market_caps.values()))
            market_cap_reconciliation_status = "RECONCILED_MULTI_CLASS_SUM"
            calculation_source = "SUM_OF_CLASS_SHARES_TIMES_CLASS_PRICES"
        else:
            if all_shares_present:
                issuer_total_shares = float(sum(resolved_class_shares[c] for c in cls_list))
            elif shares_scope_classification == "ISSUER_TOTAL_SHARES" and S_pit is not None and S_pit > 0:
                issuer_total_shares = float(S_pit)
            else:
                issuer_total_shares = None

            class_market_caps = {
                c: (
                    float(resolved_class_shares[c]) * float(resolved_class_prices[c])
                    if (
                        resolved_class_shares.get(c) is not None
                        and resolved_class_shares[c] > 0
                        and resolved_class_prices.get(c) is not None
                        and resolved_class_prices[c] > 0
                    )
                    else None
                )
                for c in cls_list
            }
            issuer_market_cap = None
            market_cap_reconciliation_status = "INSUFFICIENT_MULTI_CLASS_DATA"
            calculation_source = "INSUFFICIENT_MULTI_CLASS_DATA"
    else:
        # Single-class issuer
        sh_val = resolved_class_shares.get(sec_key)
        pr_val = resolved_class_prices.get(sec_key)
        if sh_val is not None and sh_val > 0:
            issuer_total_shares = float(sh_val)
            if pr_val is not None and pr_val > 0:
                issuer_market_cap = float(sh_val) * float(pr_val)
                class_market_caps = {sec_key: issuer_market_cap}
                market_cap_reconciliation_status = "RECONCILED_SINGLE_CLASS"
                calculation_source = "SINGLE_CLASS_SHARES_TIMES_PRICE"
            else:
                issuer_market_cap = None
                class_market_caps = {sec_key: None}
                market_cap_reconciliation_status = "NOT_POINT_IN_TIME_VERIFIED"
                calculation_source = "NOT_POINT_IN_TIME_VERIFIED"
        else:
            issuer_total_shares = None
            issuer_market_cap = None
            class_market_caps = {sec_key: None}
            if shares_scope_classification == "STALE_POINT_IN_TIME_SHARES":
                market_cap_reconciliation_status = "STALE_OR_MISSING_POINT_IN_TIME_SHARES"
            else:
                market_cap_reconciliation_status = "NOT_POINT_IN_TIME_VERIFIED"
            calculation_source = "NOT_POINT_IN_TIME_VERIFIED"

    return {
        "canonical_issuer_key": cik_norm,
        "canonical_security_key": sec_key,
        "classes_included": cls_list,
        "is_multi_class": is_multi_class,
        "class_shares": resolved_class_shares,
        "class_prices": resolved_class_prices,
        "class_market_caps": class_market_caps,
        "issuer_total_shares": issuer_total_shares,
        "issuer_basic_shares_reference": S_basic,
        "raw_point_in_time_shares": S_pit,
        "raw_point_in_time_shares_date": end_pit,
        "raw_point_in_time_shares_tag": pit_tag,
        "shares_scope_classification": shares_scope_classification,
        "issuer_market_cap": issuer_market_cap,
        "market_cap_reconciliation_status": market_cap_reconciliation_status,
        "calculation_source": calculation_source,
        "adr_treatment": "DEFERRED_TO_H5_FOREIGN_ISSUER_CONTRACT",
    }

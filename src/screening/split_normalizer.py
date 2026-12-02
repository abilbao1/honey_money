"""
Split Normalizer for SEC Financial Time Series.

Normalizes historical share observations (diluted weighted average, basic weighted average,
and point-in-time outstanding) across corporate split events to a consistent post-split basis at data_cutoff.
Enforces zero company-specific rules (company_specific_rules == 0).
"""

from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple


SPLIT_RATIO_TAGS = (
    "stockholdersequitynotestocksplitconversionratio1",
    "stockholdersequitynotestocksplitconversionratio",
)

SUPPORTED_SHARE_BASES = {
    "DILUTED_WEIGHTED_AVG": [
        "weightedaveragenumberofdilutedsharesoutstanding",
        "weightedaveragenumberofsharesoutstandingdiluted",
    ],
    "BASIC_WEIGHTED_AVG": [
        "weightedaveragenumberofsharesoutstandingbasic",
        "weightedaveragenumberofsharesoutstanding",
    ],
    "POINT_IN_TIME_OUTSTANDING": [
        "entitycommonstocksharesoutstanding",
        "commonstocksharesoutstanding",
        "numberofsharesoutstanding",
    ],
}


def _parse_iso_date(d_str: Optional[str]) -> Optional[datetime]:
    if not d_str:
        return None
    try:
        return datetime.strptime(d_str[:10], "%Y-%m-%d")
    except Exception:
        return None


def discover_split_events(
    split_facts: List[dict],
    share_facts: Optional[List[dict]] = None,
    data_cutoff: str = "",
) -> List[Dict[str, Any]]:
    """
    Discovers, clusters, and canonicalizes corporate stock split events from XBRL facts
    and comparative share restatements.
    
    Rules:
    1. Point-in-time filtering: exclude facts with filed > data_cutoff[:10].
    2. Valid positive ratio: 0.001 <= val <= 1000.0, val != 1.0, val > 0.
    3. Cluster facts with the same ratio (within 1e-4) belonging to the same split event
       (e.g., board approval instant date, distribution effective date, and subsequent footnote disclosures).
    4. Canonical split_effective_date is the latest instant end date in the cluster.
    5. First filed date is the earliest non-empty filed date in the cluster.
    6. Cross-verifies with share_facts for comparative restatement verification.
    """
    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else ""

    # 1. Point-in-time filter and ratio validity
    valid_facts: List[dict] = []
    for f in split_facts:
        filed = str(f.get("filed") or "")[:10]
        if norm_cutoff and filed and filed > norm_cutoff:
            continue
        val = f.get("val")
        if val is None:
            continue
        try:
            val_f = float(val)
        except (ValueError, TypeError):
            continue
        if val_f <= 0.0 or abs(val_f - 1.0) < 1e-4 or val_f < 0.001 or val_f > 1000.0:
            continue
        end = str(f.get("end") or "")[:10]
        if not end:
            continue
        valid_facts.append(f)

    # 2. Cluster facts by ratio and temporal proximity
    # Sort by end ascending, then filed ascending
    valid_facts.sort(key=lambda x: (str(x.get("end") or "")[:10], str(x.get("filed") or "")[:10]))

    clusters: List[List[dict]] = []
    for f in valid_facts:
        f_val = round(float(f["val"]), 4)
        f_end_dt = _parse_iso_date(f.get("end"))
        if not f_end_dt:
            continue

        assigned = False
        for cl in clusters:
            cl_val = round(float(cl[0]["val"]), 4)
            if cl_val != f_val:
                continue
            # Check proximity (within 270 days to link board declaration date, effective distribution date,
            # and subsequent footnote references in same fiscal cycle)
            cl_ends = [_parse_iso_date(item.get("end")) for item in cl]
            cl_ends = [dt for dt in cl_ends if dt is not None]
            if any(abs((f_end_dt - ce).days) <= 270 for ce in cl_ends):
                cl.append(f)
                assigned = True
                break
        if not assigned:
            clusters.append([f])

    canonical_events: List[Dict[str, Any]] = []
    for cl in clusters:
        split_ratio = float(cl[0]["val"])

        instant_ends = []
        all_ends = []
        filed_dates = []

        for f in cl:
            end_str = str(f.get("end") or "")[:10]
            start_str = str(f.get("start") or "")[:10]
            filed_str = str(f.get("filed") or "")[:10]

            if end_str:
                all_ends.append(end_str)
                if not start_str or start_str == end_str:
                    instant_ends.append(end_str)
            if filed_str:
                filed_dates.append(filed_str)

        if instant_ends:
            effective_date = max(instant_ends)
        elif all_ends:
            effective_date = max(all_ends)
        else:
            continue

        first_filed_date = min(filed_dates) if filed_dates else effective_date
        post_split_filings = [fd for fd in filed_dates if fd >= effective_date]
        first_post_split_filing_date = min(post_split_filings) if post_split_filings else first_filed_date

        source_provenance = [
            {
                "source_tag": f.get("source_tag"),
                "end": f.get("end"),
                "start": f.get("start"),
                "filed": f.get("filed"),
                "form": f.get("form"),
                "accession_number": f.get("accession_number") or f.get("accn"),
                "val": float(f["val"]),
            }
            for f in cl
        ]

        # Comparative verification using share_facts if available
        comparative_verified = False
        if share_facts:
            by_period: Dict[Tuple[Optional[str], str], List[dict]] = {}
            for sf in share_facts:
                s_end = str(sf.get("end") or "")[:10]
                s_start = str(sf.get("start") or "")[:10] if sf.get("start") else None
                if s_end <= effective_date:
                    pkey = (s_start, s_end)
                    by_period.setdefault(pkey, []).append(sf)

            for pkey, obs_list in by_period.items():
                if len(obs_list) >= 2:
                    obs_list.sort(key=lambda x: str(x.get("filed") or "")[:10])
                    for i in range(len(obs_list) - 1):
                        v_earlier = float(obs_list[i].get("val") or 0.0)
                        v_later = float(obs_list[-1].get("val") or 0.0)
                        if v_earlier > 0 and v_later > 0:
                            ratio_obs = v_later / v_earlier
                            if abs((ratio_obs / split_ratio) - 1.0) <= 0.05:
                                comparative_verified = True
                                break
                if comparative_verified:
                    break

        event_dict = {
            "split_ratio": split_ratio,
            "effective_date": effective_date,
            "first_filed_date": first_filed_date,
            "first_post_split_filing_date": first_post_split_filing_date,
            "comparative_verified": comparative_verified,
            "source_facts": source_provenance,
        }
        canonical_events.append(event_dict)

    # Splits without the ratio tag (common before ~2020): inferred from the comparative restatements, one event
    # per change of basis, and added to the tagged ones unless one of them already explains it.
    if share_facts:
        tagged = list(canonical_events)
        for ev in _inferred_events(share_facts, norm_cutoff):
            near = [c for c in tagged if abs((_parse_iso_date(c["effective_date"]) - _parse_iso_date(ev["effective_date"])).days) <= 400]
            if not near:
                canonical_events.append(ev)
            # The tag often carries the announcement date; the reports show when the basis really changed.
            for c in near:
                lag = (_parse_iso_date(ev["effective_date"]) - _parse_iso_date(c["effective_date"])).days
                if abs(float(c["split_ratio"]) / ev["split_ratio"] - 1.0) < 1e-3 and 0 < lag <= 120:
                    c["effective_date"] = ev["effective_date"]
                    c["first_filed_date"] = max(str(c.get("first_filed_date") or ""), ev["first_filed_date"])
                    c["first_post_split_filing_date"] = ev["first_post_split_filing_date"]

    canonical_events.sort(key=lambda x: x["effective_date"])
    return _without_repeated_disclosures(canonical_events, share_facts or [], norm_cutoff)


SPLIT_RATIOS = (2.0, 3.0, 4.0, 5.0, 10.0, 1.5, 0.5, 0.2, 0.1)


def _inferred_events(share_facts: List[dict], cutoff: str, min_jumps: int = 2,
                     window_days: int = 200) -> List[Dict[str, Any]]:
    """Splits that only show in the restatements: a period reported again, in a later filing, with its share count
    multiplied by a round split ratio. Each change of basis is one event: the restating filings of the same ratio
    within `window_days` of each other. Its effective date is the day after the last filing that still used the
    old basis: the earlier of the last pair of consecutive filings (up to the first restating one) whose latest
    periods jump by the ratio, else the filing right before the first restating one (a period ending by then and
    reported before the change is pre-split). The event needs `min_jumps` restated periods, or one when such a
    jump between consecutive filings confirms it."""
    by_period: Dict[Tuple[Optional[str], str], List[dict]] = {}
    filed_all: List[str] = []
    for sf in share_facts:
        end, filed = str(sf.get("end") or "")[:10], str(sf.get("filed") or "")[:10]
        if not end or not filed or (cutoff and filed > cutoff) or not sf.get("val"):
            continue
        filed_all.append(filed)
        by_period.setdefault((str(sf.get("start") or "")[:10] or None, end), []).append(sf)
    jumps: List[Tuple[float, str, str]] = []          # (ratio, period end, filing that restated it)
    for (_, end), obs in by_period.items():
        obs.sort(key=lambda x: str(x.get("filed") or "")[:10])
        for a, b in zip(obs, obs[1:]):
            fa, fb = str(a["filed"])[:10], str(b["filed"])[:10]
            va, vb = float(a.get("shares_raw", a["val"])), float(b.get("shares_raw", b["val"]))
            if fb <= fa or va <= 0 or vb <= 0:
                continue
            r = next((t for t in SPLIT_RATIOS if abs(vb / va / t - 1.0) <= 0.03), None)
            if r is not None:
                jumps.append((r, end, fb))
    clusters: List[List[Tuple[float, str, str]]] = []
    for j in sorted(jumps, key=lambda x: x[2]):
        for cl in clusters:
            if cl[0][0] == j[0] and (_parse_iso_date(j[2]) - _parse_iso_date(cl[0][2])).days <= window_days:
                cl.append(j)
                break
        else:
            clusters.append([j])
    # The latest period each filing reports: a basis change also shows as a jump between consecutive filings.
    latest_of: Dict[str, Tuple[str, float]] = {}
    for (start, end), obs in by_period.items():
        for o in obs:
            fd = str(o["filed"])[:10]
            if start and fd not in latest_of or (start and end > latest_of[fd][0]):
                latest_of[fd] = (end, float(o.get("shares_raw", o["val"])))
    filings = sorted(latest_of)
    events = []
    for cl in clusters:
        ratio, first_new = cl[0][0], min(j[2] for j in cl)
        before = [f for f in filings if f < first_new]
        # The change of basis: the last pair of consecutive filings up to the first restating one whose latest
        # periods jump by the ratio (else the filing right before the first restating one).
        pairs = [(a, b) for a, b in zip(filings, filings[1:]) if b <= first_new and latest_of[a][1] > 0
                 and abs(latest_of[b][1] / latest_of[a][1] / ratio - 1.0) <= 0.05]
        last_old = pairs[-1][0] if pairs else (before[-1] if before else first_new)
        if len(cl) < min_jumps and not pairs:
            continue
        eff = (_parse_iso_date(last_old) + timedelta(days=1)).strftime("%Y-%m-%d")
        events.append({
            "split_ratio": cl[0][0], "effective_date": eff, "first_filed_date": first_new,
            "first_post_split_filing_date": first_new, "comparative_verified": True,
            "source_facts": [{"inferred_from_comparative_share_restatement": True, "restated_periods": sorted({j[1] for j in cl})}],
        })
    return events


def _restated_across(ev: Dict[str, Any], share_facts: List[dict], cutoff: str, since: str) -> bool:
    """A period ending on or before the split, reported after `since` (the earlier split of the same ratio) and
    before the split, and reported again after it with the counts multiplied by the ratio: the share counts really
    changed basis at that date."""
    eff, ratio = ev["effective_date"], float(ev["split_ratio"])
    by_period: Dict[Tuple[Optional[str], str], List[dict]] = {}
    for sf in share_facts:
        end, filed = str(sf.get("end") or "")[:10], str(sf.get("filed") or "")[:10]
        if end and end <= eff and filed and not (cutoff and filed > cutoff):
            by_period.setdefault((str(sf.get("start") or "")[:10] or None, end), []).append(sf)
    for obs in by_period.values():
        before = [float(o.get("shares_raw", o["val"])) for o in obs if str(o["filed"])[:10] < eff and str(o["filed"])[:10] >= since and o.get("val")]
        after = [float(o.get("shares_raw", o["val"])) for o in obs if str(o["filed"])[:10] >= eff and o.get("val")]
        if any(b > 0 and abs(a / b / ratio - 1.0) <= 0.05 for b in before for a in after):
            return True
    return False


def _without_repeated_disclosures(events: List[Dict[str, Any]], share_facts: List[dict], cutoff: str) -> List[Dict[str, Any]]:
    """Later reports repeat the ratio of a past split (e.g. Mueller's 10-K of 2024 tags the 2-for-1 of 2023 at the
    year end): an event with the ratio of an earlier one whose share counts did not change basis at its date is that
    repetition, not a new split, and is left out."""
    kept: List[Dict[str, Any]] = []
    for ev in events:
        same = [k["effective_date"] for k in kept if abs(float(k["split_ratio"]) - float(ev["split_ratio"])) < 1e-4]
        if same and share_facts and not _restated_across(ev, share_facts, cutoff, max(same)):
            continue
        kept.append(ev)
    return kept


def normalize_share_facts(
    share_facts: List[dict],
    split_events: List[Dict[str, Any]],
    share_basis: str = "DILUTED_WEIGHTED_AVG",
    data_cutoff: str = "",
) -> List[dict]:
    """
    Normalizes a list of share facts to a consistent post-split basis at data_cutoff.
    Exposes 7 mandatory audit contract fields on every fact:
    - shares_raw
    - shares_adjusted
    - share_basis
    - split_adjustment_factor
    - split_events_applied
    - adjustment_status
    - source_facts
    
    Guarantees strict idempotency and double-adjustment prevention.
    """
    if not share_facts:
        return []

    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else ""

    # Filter by data_cutoff if provided
    filtered_facts: List[dict] = []
    for f in share_facts:
        f_filed = str(f.get("filed") or "")[:10]
        if norm_cutoff and f_filed and f_filed > norm_cutoff:
            continue
        if f.get("val") is not None and f.get("end"):
            filtered_facts.append(f)

    if not split_events:
        for f in filtered_facts:
            raw_v = float(f.get("shares_raw", f["val"]))
            f["shares_raw"] = raw_v
            f["shares_adjusted"] = raw_v
            f["share_basis"] = share_basis
            f["split_adjustment_factor"] = 1.0
            f["split_events_applied"] = []
            f_form = str(f.get("form") or "").upper()
            f["adjustment_status"] = "AMENDED_RESTATED_IN_FILING" if "/A" in f_form else "UNADJUSTED_NO_SPLIT"
            f["source_facts"] = [
                {
                    "source_tag": f.get("source_tag"),
                    "concept": f.get("concept"),
                    "end": f.get("end"),
                    "start": f.get("start"),
                    "filed": f.get("filed"),
                    "form": f.get("form"),
                    "accession_number": f.get("accession_number") or f.get("accn"),
                    "val": raw_v,
                }
            ]
            f["val"] = raw_v
        return filtered_facts

    # Group by exact period key to understand full filing evolution
    by_period: Dict[Tuple[Optional[str], str], List[dict]] = {}
    for f in filtered_facts:
        start_str = str(f.get("start") or "")[:10] if f.get("start") else None
        end_str = str(f.get("end") or "")[:10]
        pkey = (start_str, end_str) if start_str and start_str != end_str else (None, end_str)
        by_period.setdefault(pkey, []).append(f)

    # Sort each period's history chronologically
    for pkey, hist in by_period.items():
        hist.sort(key=lambda x: (
            str(x.get("filed") or "")[:10],
            1 if "/A" in str(x.get("form") or "").upper() else 0,
            str(x.get("accession_number") or x.get("accn") or ""),
        ))

    # Evaluate each fact
    for f in filtered_facts:
        raw_v = float(f.get("shares_raw", f["val"]))
        f_end = str(f.get("end") or "")[:10]
        f_filed = str(f.get("filed") or "")[:10]
        f_form = str(f.get("form") or "").upper()
        start_str = str(f.get("start") or "")[:10] if f.get("start") else None
        pkey = (start_str, f_end) if start_str and start_str != f_end else (None, f_end)
        history = by_period.get(pkey, [f])

        # Find earliest reported value for this period
        earliest_obs = history[0]
        earliest_raw = float(earliest_obs.get("shares_raw", earliest_obs["val"]))
        earliest_filed = str(earliest_obs.get("filed") or "")[:10]

        if f.get("earliest_val") is not None:
            try:
                earliest_raw = float(f["earliest_val"])
            except (ValueError, TypeError):
                pass
        if f.get("earliest_filed"):
            earliest_filed = str(f["earliest_filed"])[:10]

        factor = 1.0
        events_applied: List[Dict[str, Any]] = []
        is_already_restated = False

        for ev in split_events:
            ev_eff = str(ev.get("effective_date") or "")[:10]
            ev_first_filed = str(ev.get("first_filed_date") or ev_eff)[:10]
            ev_post_filed = str(ev.get("first_post_split_filing_date") or ev_first_filed)[:10]
            ev_ratio = float(ev["split_ratio"])

            # Condition 1: Does fact period end on or before split effective date?
            if f_end > ev_eff:
                # Naturally post-split period
                continue

            # Condition 2: Is fact already restated for this split event?
            restated_for_this_event = False

            # If filing date is known and predates the split effective date and reporting date:
            if f_filed and f_filed < ev_eff and f_filed < ev_first_filed:
                # Guaranteed pre-split filing
                restated_for_this_event = False
            else:
                # Filed on or after split effective date or first reported date
                if earliest_raw > 0 and earliest_filed and earliest_filed < ev_eff:
                    jump = raw_v / earliest_raw
                    # Did this filing restate the earlier value by at least ~split ratio?
                    if jump >= 1.05:
                        restated_for_this_event = True
                    else:
                        # Value was NOT restated in this filing (e.g. pre-split 10-K before post-split 10-Q)
                        restated_for_this_event = False
                else:
                    # No earlier filing predating the split exists in history:
                    # The period was first reported on or after split effective date.
                    # Verify no subsequent filing in history restated it further by ev_ratio
                    has_later_jump = False
                    for later_f in history:
                        lf_filed = str(later_f.get("filed") or "")[:10]
                        if lf_filed > f_filed:
                            lf_val = float(later_f.get("shares_raw", later_f["val"]))
                            if raw_v > 0 and abs(((lf_val / raw_v) / ev_ratio) - 1.0) <= 0.05:
                                has_later_jump = True
                                break
                    if not has_later_jump:
                        restated_for_this_event = True

            if restated_for_this_event:
                is_already_restated = True
            else:
                # Pre-split fact: must multiply by split factor!
                factor *= ev_ratio
                events_applied.append(ev)

        # Status determination
        if events_applied:
            status = "ADJUSTED_BY_SPLIT_FACTOR"
        elif is_already_restated:
            status = "ALREADY_RESTATED_IN_FILING"
        elif "/A" in f_form:
            status = "AMENDED_RESTATED_IN_FILING"
        else:
            status = "UNADJUSTED_NO_SPLIT"

        f["shares_raw"] = raw_v
        f["shares_adjusted"] = round(raw_v * factor, 4)
        f["share_basis"] = share_basis
        f["split_adjustment_factor"] = round(factor, 6)
        f["split_events_applied"] = events_applied
        f["adjustment_status"] = status
        f["source_facts"] = [
            {
                "source_tag": f.get("source_tag"),
                "concept": f.get("concept"),
                "end": f.get("end"),
                "start": f.get("start"),
                "filed": f.get("filed"),
                "form": f.get("form"),
                "accession_number": f.get("accession_number") or f.get("accn"),
                "val": raw_v,
            }
        ] + [sf for ev_app in events_applied for sf in ev_app.get("source_facts", [])]
        f["val"] = f["shares_adjusted"]

    return filtered_facts


def get_split_audit_metadata(fact: dict, share_basis: str = "DILUTED_WEIGHTED_AVG") -> Dict[str, Any]:
    """
    Extracts the 7 required split audit contract fields from a normalized share fact.
    """
    raw_v = float(fact.get("shares_raw", fact.get("val", 0.0)))
    adj_v = float(fact.get("shares_adjusted", raw_v))
    factor = float(fact.get("split_adjustment_factor", 1.0))
    status = fact.get("adjustment_status", "UNADJUSTED_NO_SPLIT")
    events = fact.get("split_events_applied", [])
    src = fact.get("source_facts", [])
    basis = fact.get("share_basis", share_basis)

    return {
        "shares_raw": raw_v,
        "shares_adjusted": adj_v,
        "share_basis": basis,
        "split_adjustment_factor": factor,
        "split_events_applied": events,
        "adjustment_status": status,
        "source_facts": src,
    }

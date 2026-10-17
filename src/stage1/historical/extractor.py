import logging
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime

from src.stage1.historical.models import (
    HistoricalObservation, DiscardedObservation, HistoricalSeriesAudit,
    PeriodQuality, ObservationConfidence, DiscardReason, TagClassification,
    MetricAvailabilityState
)
from src.stage1.historical.concept_catalog import CATALOG, ConceptDefinition, TagDefinition
from src.stage1.historical.period_analyzer import compute_period_length_days, classify_period_quality

logger = logging.getLogger(__name__)

class HistoricalSeriesExtractor:
    VERSION = "1.0.0"

    def __init__(self, data_cutoff: str = ""):
        self.data_cutoff = data_cutoff or datetime.today().strftime("%Y-%m-%d")

    def extract(
        self,
        ticker: str,
        cik: str,
        raw_facts_data: Dict[str, Any]
    ) -> Tuple[Dict[int, Dict[str, HistoricalObservation]], HistoricalSeriesAudit, Dict[int, Tuple[PeriodQuality, bool, Optional[str], str, int]]]:
        """
        Extracts multi-year historical observations from SEC facts JSON.
        Applies strict data_cutoff, unit validation, period length checks,
        metric-by-metric 10-K vs 10-K/A resolution, explicit composition rules,
        and full audit tracking.
        
        Returns:
            (selected_by_year_and_metric, audit_log, year_metadata)
        """
        audit = HistoricalSeriesAudit(
            ticker=ticker,
            cik=cik,
            data_cutoff=self.data_cutoff
        )

        facts_root = raw_facts_data.get("facts", {})
        
        # Step 1: Gather raw candidates across all taxonomies
        raw_candidates: List[Tuple[ConceptDefinition, TagDefinition, Dict[str, Any], str]] = []
        custom_or_ambiguous: List[Dict[str, Any]] = []

        for taxonomy, tax_dict in facts_root.items():
            if not isinstance(tax_dict, dict):
                continue
            for tag_name, tag_node in tax_dict.items():
                if not isinstance(tag_node, dict) or "units" not in tag_node:
                    continue
                
                # Check if this tag is in our catalog
                matched_concepts: List[Tuple[ConceptDefinition, TagDefinition]] = []
                for concept in CATALOG.values():
                    tdef = concept.get_tag_by_name(tag_name)
                    if tdef:
                        matched_concepts.append((concept, tdef))

                if not matched_concepts:
                    if taxonomy not in ("us-gaap", "dei", "srt"):
                        custom_or_ambiguous.append({
                            "taxonomy": taxonomy,
                            "tag": tag_name,
                            "classification": TagClassification.UNSUPPORTED_CUSTOM.value
                        })
                    continue

                for concept, tdef in matched_concepts:
                    if tdef.classification == TagClassification.AMBIGUOUS:
                        custom_or_ambiguous.append({
                            "taxonomy": taxonomy,
                            "tag": tag_name,
                            "metric_id": concept.metric_id,
                            "classification": TagClassification.AMBIGUOUS.value,
                            "note": tdef.comparability_notes
                        })

                    for unit_name, unit_items in tag_node.get("units", {}).items():
                        for item in unit_items:
                            raw_candidates.append((concept, tdef, item, unit_name))

        audit.custom_or_ambiguous_tags_seen = custom_or_ambiguous

        # Step 2: Validate and filter candidates into structured observations
        valid_candidates: List[HistoricalObservation] = []

        for concept, tdef, item, unit_name in raw_candidates:
            form = item.get("form", "")
            fp = item.get("fp", "")
            fy_raw = item.get("fy")
            end_date = item.get("end", "")
            start_date = item.get("start")
            val = item.get("val")
            filed_date = item.get("filed", "")
            accn = item.get("accn", "")
            frame = item.get("frame")

            # Determine fiscal year
            if fy_raw:
                try:
                    fy = int(fy_raw)
                except Exception:
                    fy = int(end_date[:4]) if end_date else 0
            elif end_date:
                fy = int(end_date[:4])
            else:
                continue

            days = compute_period_length_days(start_date, end_date)

            debt_scope = tdef.extra_attributes.get("debt_scope")
            cash_scope = tdef.extra_attributes.get("cash_scope")
            flags: List[str] = []
            if debt_scope:
                flags.append(f"DEBT_SCOPE:{debt_scope}")
            if cash_scope:
                flags.append(f"CASH_SCOPE:{cash_scope}")

            obs = HistoricalObservation(
                metric_id=concept.metric_id,
                value=float(val) if val is not None else None,
                unit=unit_name,
                scale=item.get("scale"),
                taxonomy=tdef.taxonomy,
                source_tag=tdef.tag,
                source_concept=tdef.tag,
                fiscal_year=fy,
                fiscal_period=fp or "FY",
                period_start=start_date,
                period_start_date=start_date,
                period_end=end_date,
                period_end_date=end_date,
                period_length_days=days,
                filed_date=filed_date,
                form=form,
                accession_number=accn,
                frame=frame,
                confidence=ObservationConfidence.HIGH.value,
                quality_flags=flags,
                debt_scope=debt_scope,
                cash_scope=cash_scope
            )

            # Check Form: must be 10-K, 10-K/A, 10-KT, 20-F, 20-F/A, 40-F, 40-F/A or annual fp == 'FY'
            is_annual_form = any(f in form.upper() for f in ["10-K", "10-KT", "10-K/T", "20-F", "40-F"]) or fp == "FY"
            if not is_annual_form:
                audit.discarded_observations.append({
                    "observation": obs.to_dict(),
                    "reason": DiscardReason.NOT_ANNUAL_REPORT.value,
                    "explanation": f"Form '{form}' with fp '{fp}' is not an annual report filing."
                })
                continue

            # Cutoff policy: strictly filed_date <= data_cutoff
            if filed_date and filed_date > self.data_cutoff:
                audit.discarded_observations.append({
                    "observation": obs.to_dict(),
                    "reason": DiscardReason.POST_CUTOFF.value,
                    "explanation": f"Filing date {filed_date} is after data_cutoff {self.data_cutoff}."
                })
                continue

            # Unit validation: allow USD and foreign reporting currencies (EUR, CAD, GBP, CHF, JPY, CNY, etc.)
            VALID_MONETARY_UNITS = ["USD", "EUR", "CAD", "GBP", "CHF", "JPY", "CNY", "SEK", "AUD"]
            if concept.expected_unit == "USD" and unit_name not in VALID_MONETARY_UNITS:
                audit.discarded_observations.append({
                    "observation": obs.to_dict(),
                    "reason": DiscardReason.WRONG_UNIT.value,
                    "explanation": f"Expected monetary unit (USD/EUR/...) but got {unit_name}."
                })
                continue
            if concept.expected_unit == "shares" and unit_name != "shares":
                audit.discarded_observations.append({
                    "observation": obs.to_dict(),
                    "reason": DiscardReason.WRONG_UNIT.value,
                    "explanation": f"Expected unit shares but got {unit_name}."
                })
                continue

            # Period duration validation for flows (DURATION)
            if concept.period_type.value == "DURATION":
                if days is not None and days <= 120:
                    audit.discarded_observations.append({
                        "observation": obs.to_dict(),
                        "reason": DiscardReason.INVALID_PERIOD_LENGTH.value,
                        "explanation": f"Duration {days} days is quarterly summary inside 10-K, not annual."
                    })
                    continue

            valid_candidates.append(obs)

        # Step 3: Group by (fiscal_year, metric_id) and resolve prevalence
        grouped: Dict[Tuple[int, str], List[HistoricalObservation]] = {}
        for obs in valid_candidates:
            grouped.setdefault((obs.fiscal_year, obs.metric_id), []).append(obs)

        selected_by_year_and_metric: Dict[int, Dict[str, HistoricalObservation]] = {}

        for (fy, metric_id), candidates in grouped.items():
            concept = CATALOG[metric_id]

            def _rank(o: HistoricalObservation):
                is_amendment = 1 if any(a in o.form.upper() for a in ["10-K/A", "20-F/A", "40-F/A"]) else 0
                tdef = concept.get_tag_by_name(o.source_tag or o.source_concept)
                priority = tdef.priority if tdef else 99
                filed = o.filed_date or ""
                days_diff = abs((o.period_length_days or 365) - 365) if o.period_length_days else 0
                return (is_amendment, -priority, filed, -days_diff)

            candidates_sorted = sorted(candidates, key=_rank, reverse=True)
            chosen = candidates_sorted[0]

            # Assign explicit selection reason
            if any(a in chosen.form.upper() for a in ["10-K/A", "20-F/A", "40-F/A"]):
                form_clean = chosen.form.replace("-", "").replace("/", "_")
                chosen.selection_reason = f"AMENDED_BY_{form_clean}"
            else:
                tdef = concept.get_tag_by_name(chosen.source_tag or chosen.source_concept)
                if tdef and tdef.priority == 1:
                    chosen.selection_reason = "PRIMARY_STANDARD_FILING"
                else:
                    chosen.selection_reason = "CATALOG_PRIORITY_ALIAS"

            selected_by_year_and_metric.setdefault(fy, {})[metric_id] = chosen

            # Track discarded alternatives in audit
            for alt in candidates_sorted[1:]:
                chosen_is_amend = any(a in chosen.form.upper() for a in ["10-K/A", "20-F/A", "40-F/A"])
                alt_is_amend = any(a in alt.form.upper() for a in ["10-K/A", "20-F/A", "40-F/A"])
                if chosen_is_amend and not alt_is_amend:
                    reason = DiscardReason.SUPERSEDED_BY_RESTATEMENT.value
                    expl = f"Superseded by amendment {chosen.form} filed on {chosen.filed_date}."
                    audit.restatements_detected.append({
                        "metric_id": metric_id,
                        "fiscal_year": fy,
                        "original_value": alt.value,
                        "original_filed": alt.filed_date,
                        "amended_value": chosen.value,
                        "amended_filed": chosen.filed_date
                    })
                elif (chosen.source_tag or chosen.source_concept) != (alt.source_tag or alt.source_concept):
                    reason = DiscardReason.DUPLICATE_LOWER_PRIORITY.value
                    expl = f"Catalog priority tag '{chosen.source_tag}' preferred over '{alt.source_tag}'."
                else:
                    reason = DiscardReason.DUPLICATE_LOWER_PRIORITY.value
                    expl = f"Newer filing {chosen.filed_date} preferred over {alt.filed_date}."

                audit.discarded_observations.append({
                    "observation": alt.to_dict(),
                    "reason": reason,
                    "explanation": expl
                })

        # Step 4: Apply Explicit Composition Rules Per Year
        for fy, m_dict in selected_by_year_and_metric.items():
            # Rule 1: D&A Composition
            # If combined depreciation_amortization is available, keep it and do NOT add separate components!
            if "depreciation_amortization" in m_dict:
                m_dict["depreciation_amortization"].selection_reason = "COMBINED_CONCEPT_REPORTED"
            else:
                # Combined not available; compose from depreciation + amortization_of_intangibles
                dep_obs = m_dict.get("depreciation")
                amort_obs = m_dict.get("amortization_of_intangibles")
                if (dep_obs and dep_obs.value is not None) or (amort_obs and amort_obs.value is not None):
                    d_val = dep_obs.value if dep_obs and dep_obs.value is not None else 0.0
                    a_val = amort_obs.value if amort_obs and amort_obs.value is not None else 0.0
                    tot_da = d_val + a_val
                    anchor = dep_obs or amort_obs
                    comp_ids = [o.observation_id for o in [dep_obs, amort_obs] if o]
                    
                    composed_da = HistoricalObservation(
                        metric_id="depreciation_amortization",
                        value=tot_da,
                        unit="USD",
                        scale=anchor.scale,
                        taxonomy="composite",
                        source_tag="Composite: Depreciation + AmortizationOfIntangibles",
                        source_concept="Composite: Depreciation + AmortizationOfIntangibles",
                        fiscal_year=fy,
                        fiscal_period=anchor.fiscal_period,
                        period_start=anchor.period_start,
                        period_end=anchor.period_end,
                        period_length_days=anchor.period_length_days,
                        filed_date=anchor.filed_date,
                        form=anchor.form,
                        accession_number=anchor.accession_number,
                        frame=anchor.frame,
                        selection_reason="COMPOSED_FROM_COMPONENTS",
                        confidence=ObservationConfidence.HIGH.value,
                        quality_flags=["COMPOSED_FROM_PARTS"],
                        component_observation_ids=comp_ids
                    )
                    m_dict["depreciation_amortization"] = composed_da

            # Rule 2: Operating Lease Composition (Total vs Current/Noncurrent)
            if "operating_lease_liability_total" in m_dict:
                m_dict["operating_lease_liability_total"].selection_reason = "TOTAL_LEASE_CONCEPT_REPORTED"
                op_tot = m_dict["operating_lease_liability_total"]
            else:
                op_curr = m_dict.get("operating_lease_liability_current")
                op_noncurr = m_dict.get("operating_lease_liability_noncurrent")
                if (op_curr and op_curr.value is not None) or (op_noncurr and op_noncurr.value is not None):
                    c_val = op_curr.value if op_curr and op_curr.value is not None else 0.0
                    nc_val = op_noncurr.value if op_noncurr and op_noncurr.value is not None else 0.0
                    anchor = op_noncurr or op_curr
                    comp_ids = [o.observation_id for o in [op_curr, op_noncurr] if o]
                    op_tot = HistoricalObservation(
                        metric_id="operating_lease_liability_total",
                        value=c_val + nc_val,
                        unit="USD",
                        scale=anchor.scale,
                        taxonomy="composite",
                        source_tag="Composite: OperatingLeaseCurrent + OperatingLeaseNoncurrent",
                        source_concept="Composite: OperatingLeaseCurrent + OperatingLeaseNoncurrent",
                        fiscal_year=fy,
                        fiscal_period=anchor.fiscal_period,
                        period_start=anchor.period_start,
                        period_end=anchor.period_end,
                        period_length_days=anchor.period_length_days,
                        filed_date=anchor.filed_date,
                        form=anchor.form,
                        accession_number=anchor.accession_number,
                        frame=anchor.frame,
                        selection_reason="COMPOSED_FROM_COMPONENTS",
                        confidence=ObservationConfidence.HIGH.value,
                        quality_flags=["COMPOSED_LEASE_TOTAL"],
                        component_observation_ids=comp_ids
                    )
                    m_dict["operating_lease_liability_total"] = op_tot
                else:
                    op_tot = None
            
            # Map canonical alias operating_lease_liabilities
            if op_tot and "operating_lease_liabilities" not in m_dict:
                m_dict["operating_lease_liabilities"] = op_tot

            # Rule 3: Finance Lease Composition (Total vs Current/Noncurrent)
            if "finance_lease_liability_total" in m_dict:
                m_dict["finance_lease_liability_total"].selection_reason = "TOTAL_LEASE_CONCEPT_REPORTED"
                fin_tot = m_dict["finance_lease_liability_total"]
            else:
                fin_curr = m_dict.get("finance_lease_liability_current")
                fin_noncurr = m_dict.get("finance_lease_liability_noncurrent")
                if (fin_curr and fin_curr.value is not None) or (fin_noncurr and fin_noncurr.value is not None):
                    c_val = fin_curr.value if fin_curr and fin_curr.value is not None else 0.0
                    nc_val = fin_noncurr.value if fin_noncurr and fin_noncurr.value is not None else 0.0
                    anchor = fin_noncurr or fin_curr
                    comp_ids = [o.observation_id for o in [fin_curr, fin_noncurr] if o]
                    fin_tot = HistoricalObservation(
                        metric_id="finance_lease_liability_total",
                        value=c_val + nc_val,
                        unit="USD",
                        scale=anchor.scale,
                        taxonomy="composite",
                        source_tag="Composite: FinanceLeaseCurrent + FinanceLeaseNoncurrent",
                        source_concept="Composite: FinanceLeaseCurrent + FinanceLeaseNoncurrent",
                        fiscal_year=fy,
                        fiscal_period=anchor.fiscal_period,
                        period_start=anchor.period_start,
                        period_end=anchor.period_end,
                        period_length_days=anchor.period_length_days,
                        filed_date=anchor.filed_date,
                        form=anchor.form,
                        accession_number=anchor.accession_number,
                        frame=anchor.frame,
                        selection_reason="COMPOSED_FROM_COMPONENTS",
                        confidence=ObservationConfidence.HIGH.value,
                        quality_flags=["COMPOSED_LEASE_TOTAL"],
                        component_observation_ids=comp_ids
                    )
                    m_dict["finance_lease_liability_total"] = fin_tot
                else:
                    fin_tot = None

            # Map canonical alias finance_lease_liabilities
            if fin_tot and "finance_lease_liabilities" not in m_dict:
                m_dict["finance_lease_liabilities"] = fin_tot

        # Step 5: Classify Year Period Quality and Metadata
        year_metadata: Dict[int, Tuple[PeriodQuality, bool, Optional[str], str, int]] = {}
        for fy, m_dict in selected_by_year_and_metric.items():
            anchor_obs = m_dict.get("revenue") or m_dict.get("operating_cash_flow") or m_dict.get("net_income")
            if not anchor_obs:
                for o in m_dict.values():
                    if o.period_length_days:
                        anchor_obs = o
                        break

            if anchor_obs:
                days = anchor_obs.period_length_days or 365
                form = anchor_obs.form
                fp = anchor_obs.fiscal_period
                start = anchor_obs.period_start
                end = anchor_obs.period_end
            else:
                any_obs = next(iter(m_dict.values()))
                days = 365
                form = any_obs.form
                fp = any_obs.fiscal_period
                start = None
                end = any_obs.period_end

            p_quality, is_comp = classify_period_quality(days, form, fp)
            year_metadata[fy] = (p_quality, is_comp, start, end, days)

            if not is_comp:
                audit.period_anomalies.append({
                    "fiscal_year": fy,
                    "period_quality": p_quality.value,
                    "days": days,
                    "form": form,
                    "reason": "Non-standard period duration or transition filing."
                })

        return selected_by_year_and_metric, audit, year_metadata

"""Deterministic SYNTHETIC examples (fictional issuers, reserved CIK range 99999xxxxx).

Nothing here describes a real company, filing or price. The same builders are used by
the tests, and `write_examples` regenerates the committed JSON under config/deep/examples/.
"""

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

from src.deep.cutoffs import Cutoffs
from src.deep.evidence import (
    Calculation,
    EpistemicType,
    EvidenceClaim,
    EvidenceLedger,
    Materiality,
    SearchFor,
    SearchLogEntry,
    SearchOutcome,
    Stance,
    Topic,
    Uncertainty,
)
from src.deep.hashing import sha256_bytes
from src.deep.identity import EntityIdentity, Security
from src.deep.intake import (
    AuthorizationRef,
    CoverageEntry,
    DistressCoverage,
    DistressRef,
    FastComponentRef,
    FastLayer,
    FlowStatus,
    IntakeOrigin,
    MarketRef,
    MetricBasis,
    MetricValue,
    QuantRef,
    build_intake,
)
from src.deep.registry import IntakeRegistry
from src.deep.sources import (
    AuthoredBy,
    LicenseClass,
    PitProof,
    SourceDocument,
    SourceKind,
    SourceLevel,
    SourcePack,
)

SUBJECT_CIK = "9999990001"
PEER_CIK = "9999990002"
GENERATED_AT = datetime(2026, 9, 1, 12, 0, 0, tzinfo=timezone.utc)
CUTOFFS = Cutoffs(
    financial_cutoff=date(2026, 6, 30),
    filings_cutoff=date(2026, 8, 14),
    market_cutoff=date(2026, 8, 14),
    price_date=date(2026, 8, 14),
)


def _h(label: str) -> str:
    return sha256_bytes(f"synthetic::{label}".encode("ascii"))


def synthetic_file_bytes(source_id: str) -> bytes:
    """The bytes a synthetic source 'contains' (used to exercise file verification)."""
    return f"SYNTHETIC DOCUMENT {source_id} - fictional content, not a real filing.\n".encode("ascii")


def _source(
    source_id: str,
    kind: SourceKind,
    level: SourceLevel,
    authored_by: AuthoredBy,
    title: str,
    *,
    author_cik: Optional[str] = None,
    accession: Optional[str] = None,
    form: Optional[str] = None,
    published_on: Optional[date] = None,
    acceptance: Optional[datetime] = None,
    proof: PitProof = PitProof.NONE,
    archive_ref: Optional[str] = None,
    license: LicenseClass = LicenseClass.UNKNOWN,
) -> SourceDocument:
    body = synthetic_file_bytes(source_id)
    return SourceDocument(
        source_id=source_id,
        kind=kind,
        level=level,
        authored_by=authored_by,
        author_cik=author_cik,
        title=title,
        accession=accession,
        form=form,
        published_on=published_on,
        acceptance_datetime=acceptance,
        retrieved_at=datetime(2026, 8, 20, 9, 0, 0, tzinfo=timezone.utc),
        sha256=sha256_bytes(body),
        size_bytes=len(body),
        license=license,
        pit_proof=proof,
        archive_ref=archive_ref,
        storage_ref=f"synthetic/{source_id.lower()}.txt",
    )


def build_source_pack() -> SourcePack:
    sources = (
        _source("SRC-SYN-10K", SourceKind.SEC_FILING, SourceLevel.SEC_STATUTORY_FILING, AuthoredBy.ISSUER,
                "Synthetic Widgets Corp annual report (fictional)", author_cik=SUBJECT_CIK,
                accession="9999990001-26-000001", form="10-K", published_on=date(2026, 2, 27),
                acceptance=datetime(2026, 2, 27, 21, 30, tzinfo=timezone.utc), proof=PitProof.SEC_ACCEPTANCE_TS,
                license=LicenseClass.PUBLIC_GOVERNMENT),
        _source("SRC-SYN-10Q", SourceKind.SEC_FILING, SourceLevel.SEC_STATUTORY_FILING, AuthoredBy.ISSUER,
                "Synthetic Widgets Corp quarterly report (fictional)", author_cik=SUBJECT_CIK,
                accession="9999990001-26-000002", form="10-Q", published_on=date(2026, 8, 6),
                acceptance=datetime(2026, 8, 6, 20, 15, tzinfo=timezone.utc), proof=PitProof.SEC_ACCEPTANCE_TS,
                license=LicenseClass.PUBLIC_GOVERNMENT),
        _source("SRC-SYN-PR", SourceKind.SEC_EXHIBIT, SourceLevel.OFFICIAL_COMPANY_DISCLOSURE, AuthoredBy.ISSUER,
                "Synthetic Widgets Corp earnings release exhibit (fictional)", author_cik=SUBJECT_CIK,
                accession="9999990001-26-000003", form="8-K", published_on=date(2026, 8, 6),
                acceptance=datetime(2026, 8, 6, 20, 5, tzinfo=timezone.utc), proof=PitProof.SEC_ACCEPTANCE_TS,
                license=LicenseClass.PUBLIC_GOVERNMENT),
        _source("SRC-SYN-PEER10K", SourceKind.SEC_FILING, SourceLevel.SEC_STATUTORY_FILING, AuthoredBy.ISSUER,
                "Synthetic Gadgets Inc annual report (fictional peer)", author_cik=PEER_CIK,
                accession="9999990002-26-000001", form="10-K", published_on=date(2026, 3, 2),
                acceptance=datetime(2026, 3, 2, 22, 0, tzinfo=timezone.utc), proof=PitProof.SEC_ACCEPTANCE_TS,
                license=LicenseClass.PUBLIC_GOVERNMENT),
        _source("SRC-SYN-INDUSTRY", SourceKind.INDUSTRY, SourceLevel.SELL_SIDE_AND_THIRD_PARTY,
                AuthoredBy.INDEPENDENT_THIRD_PARTY, "Synthetic industry association report (fictional)",
                published_on=date(2026, 4, 15), proof=PitProof.ARCHIVE_SNAPSHOT,
                archive_ref="synthetic-archive/industry-2026-04-15", license=LicenseClass.COPYRIGHTED_EXCERPT_ONLY),
        _source("SRC-SYN-SELLSIDE", SourceKind.MARKET_OPINION, SourceLevel.SELL_SIDE_AND_THIRD_PARTY,
                AuthoredBy.MARKET_PARTICIPANT, "Synthetic broker note (fictional)",
                published_on=date(2026, 8, 10), proof=PitProof.PUBLISHER_DATE_ONLY, license=LicenseClass.LICENSED),
    )
    return SourcePack(
        artifact_id="synthetic-source-pack-0001",
        synthetic=True,
        generated_at=GENERATED_AT,
        cutoffs=CUTOFFS,
        subject_cik=SUBJECT_CIK,
        sources=sources,
    ).sealed()


def build_ledger(pack: SourcePack) -> EvidenceLedger:
    claims = (
        EvidenceClaim(claim_id="CLM-REV-CUR", statement="Revenue for the period was 1,200 (synthetic units).",
                      epistemic_type=EpistemicType.FACT, topic=Topic.FINANCIAL_RESULT, materiality=Materiality.CORE,
                      stance=Stance.SUPPORTS, element_id="EL-GROWTH", source_id="SRC-SYN-10Q",
                      locator="Item 1, Statement of Operations", as_of=date(2026, 6, 30), value=1200.0, unit="USD_M",
                      uncertainty=Uncertainty.LOW),
        EvidenceClaim(claim_id="CLM-REV-PRIOR", statement="Revenue for the prior-year period was 1,000 (synthetic units).",
                      epistemic_type=EpistemicType.FACT, topic=Topic.FINANCIAL_RESULT, materiality=Materiality.SUPPORTING,
                      stance=Stance.SUPPORTS, element_id="EL-GROWTH", source_id="SRC-SYN-10Q",
                      locator="Item 1, Statement of Operations (comparative)", as_of=date(2025, 6, 30), value=1000.0,
                      unit="USD_M", uncertainty=Uncertainty.LOW),
        EvidenceClaim(claim_id="CLM-REV-GROWTH", statement="Year-over-year revenue growth computed from the two facts.",
                      epistemic_type=EpistemicType.CALCULATION, topic=Topic.FINANCIAL_RESULT, materiality=Materiality.SUPPORTING,
                      stance=Stance.SUPPORTS, element_id="EL-GROWTH", as_of=date(2026, 6, 30), value=0.2, unit="ratio",
                      calculation=Calculation(formula_id="growth", input_claim_ids=("CLM-REV-PRIOR", "CLM-REV-CUR")),
                      uncertainty=Uncertainty.LOW),
        EvidenceClaim(claim_id="CLM-MGMT-DEMAND", statement="Management says demand was driven by new-customer adds.",
                      epistemic_type=EpistemicType.MANAGEMENT_STATEMENT, topic=Topic.BUSINESS_MODEL,
                      materiality=Materiality.SUPPORTING, stance=Stance.SUPPORTS, element_id="EL-DEMAND",
                      source_id="SRC-SYN-PR", locator="Exhibit 99.1, paragraph 3", uncertainty=Uncertainty.MEDIUM,
                      uncertainty_note="Company narrative; no independent confirmation yet."),
        EvidenceClaim(claim_id="CLM-PEER-SHARE", statement="A peer's filing reports losing share in the same segment.",
                      epistemic_type=EpistemicType.FACT, topic=Topic.COMPETITION, materiality=Materiality.SUPPORTING,
                      stance=Stance.SUPPORTS, element_id="EL-MOAT", source_id="SRC-SYN-PEER10K",
                      locator="Item 1A, competition", as_of=date(2025, 12, 31), uncertainty=Uncertainty.MEDIUM),
        EvidenceClaim(claim_id="CLM-INF-MOAT", statement="Inference: the subject holds a share-gain advantage in the segment.",
                      epistemic_type=EpistemicType.INFERENCE, topic=Topic.MOAT, materiality=Materiality.CORE,
                      stance=Stance.SUPPORTS, element_id="EL-MOAT", basis_claim_ids=("CLM-MGMT-DEMAND", "CLM-PEER-SHARE"),
                      rationale="Management narrative plus an independent peer disclosure.", uncertainty=Uncertainty.MEDIUM),
        EvidenceClaim(claim_id="CLM-TAM", statement="The company says its addressable market is very large (synthetic).",
                      epistemic_type=EpistemicType.MANAGEMENT_STATEMENT, topic=Topic.MARKET_SIZE,
                      materiality=Materiality.CONTEXT, source_id="SRC-SYN-10K", locator="Item 1, Market Opportunity",
                      uncertainty=Uncertainty.HIGH, uncertainty_note="Theoretical TAM, not an attainable market."),
        EvidenceClaim(claim_id="CLM-IND-SHARE", statement="An industry report says segment growth is slowing.",
                      epistemic_type=EpistemicType.MARKET_OPINION, topic=Topic.COMPETITION, materiality=Materiality.SUPPORTING,
                      stance=Stance.CONTRADICTS, element_id="EL-GROWTH", source_id="SRC-SYN-INDUSTRY",
                      locator="Section 2, Table 4", uncertainty=Uncertainty.MEDIUM),
        EvidenceClaim(claim_id="CLM-ASSUME-MARGIN", statement="Assumption: operating margin stays flat.",
                      epistemic_type=EpistemicType.ASSUMPTION, topic=Topic.VALUATION, materiality=Materiality.CONTEXT,
                      rationale="Placeholder assumption used only to exercise the contract.", uncertainty=Uncertainty.HIGH),
        EvidenceClaim(claim_id="CLM-BROKER", statement="A broker note expects continued growth.",
                      epistemic_type=EpistemicType.MARKET_OPINION, topic=Topic.VALUATION, materiality=Materiality.CONTEXT,
                      source_id="SRC-SYN-SELLSIDE", locator="Page 1, summary", uncertainty=Uncertainty.HIGH),
    )
    log_time = datetime(2026, 8, 25, 10, 0, tzinfo=timezone.utc)
    search_log = (
        SearchLogEntry(entry_id="SRCH-GROWTH-CONTRA", element_id="EL-GROWTH", search_for=SearchFor.CONTRADICTION,
                       query="segment growth slowing industry data", scope="industry reports", executed_at=log_time,
                       outcome=SearchOutcome.FOUND, result_claim_ids=("CLM-IND-SHARE",)),
        SearchLogEntry(entry_id="SRCH-MOAT-CONTRA", element_id="EL-MOAT", search_for=SearchFor.CONTRADICTION,
                       query="share loss to competitors subject segment", scope="peer filings and industry reports",
                       searched_source_ids=("SRC-SYN-PEER10K", "SRC-SYN-INDUSTRY"), executed_at=log_time,
                       outcome=SearchOutcome.NOT_FOUND),
        SearchLogEntry(entry_id="SRCH-DEMAND-CONTRA", element_id="EL-DEMAND", search_for=SearchFor.CONTRADICTION,
                       query="customer churn disclosure", scope="issuer filings", executed_at=log_time,
                       outcome=SearchOutcome.NOT_FOUND),
        SearchLogEntry(entry_id="SRCH-MOAT-SUPPORT", element_id="EL-MOAT", search_for=SearchFor.SUPPORT,
                       query="peer disclosures on share gains in the segment", scope="peer filings", executed_at=log_time,
                       outcome=SearchOutcome.FOUND, result_claim_ids=("CLM-PEER-SHARE",)),
    )
    assert pack.content_hash is not None
    return EvidenceLedger(
        artifact_id="synthetic-evidence-ledger-0001",
        synthetic=True,
        generated_at=GENERATED_AT,
        cutoffs=CUTOFFS,
        parent_hashes=(pack.content_hash,),
        subject_cik=SUBJECT_CIK,
        source_pack_hash=pack.content_hash,
        claims=claims,
        search_log=search_log,
    ).sealed()


def build_identity() -> EntityIdentity:
    return EntityIdentity(
        cik=SUBJECT_CIK,
        legal_name="SYNTHETIC WIDGETS CORP",
        securities=(Security(ticker="SYNW", exchange="SYNTH"),),
        reference_ticker="SYNW",
        sic="3577",
        fiscal_year_end="12-31",
    )


def build_fast_layer() -> FastLayer:
    comps = (
        FastComponentRef(component_id="operating_roic_curve_c", status="IMPLEMENTED_PROVISIONAL", component_score=80.0, overall_weight=0.075),
        FastComponentRef(component_id="revenue_cagr", status="IMPLEMENTED_VALID", component_score=70.0, overall_weight=0.08),
        FastComponentRef(component_id="accounting_and_disclosure_integrity", status="IMPLEMENTED_VALID", component_score=90.0,
                         overall_weight=0.07, input_provenance="DIRECTLY_REPORTED", confidence="HIGH"),
        FastComponentRef(component_id="operating_loss_frequency", status="DIAGNOSTIC_ONLY", component_score=100.0, overall_weight=0.0),
        FastComponentRef(component_id="customer_or_channel_concentration", status="NOT_IMPLEMENTED_OUT_OF_SCOPE_FOR_FAST_PRIMARY",
                         component_score=None, overall_weight=0.0),
    )
    return FastLayer(
        run_id="SYNTHETIC_RUN_0001",
        execution_type="SYNTHETIC_FIXTURE",
        cik=SUBJECT_CIK,
        ticker="SYNW",
        policy_version="0.0.0-synthetic",
        policy_hash=_h("policy"),
        runtime_bundle_hash=_h("runtime"),
        input_bundle_hash=_h("input"),
        output_payload_hash=_h("output"),
        company_scores_sha256=_h("company_scores"),
        reported_data_cutoff=date(2026, 6, 30),
        profile_applicability_status="ELIGIBLE_FAST_STANDARD",
        final_gate_status="ELIGIBLE_FAST_STANDARD",
        result_status="SCORED",
        score_primary=70.0,
        score_sensitivity=70.0,
        coverages=(CoverageEntry(name="validated_coverage", value=0.8), CoverageEntry(name="activation_eligible_coverage", value=0.85)),
        coverage_tier="HIGH",
        informational_route="RUN_DEEP",
        components=comps,
    )


def build_synthetic_intake(registry: IntakeRegistry, pack: Optional[SourcePack] = None, *, seal: bool = True):
    from src.deep.intake import seal_intake

    pack = pack or build_source_pack()
    quant = QuantRef(
        series_artifact_sha256=_h("series"),
        exporter_version="synthetic-0",
        series_continuity_status="CONTINUOUS",
        key_metrics=(
            MetricValue(metric_id="revenue_ttm", value=4800.0, unit="USD_M", status=FlowStatus.VALID_DERIVED, basis=MetricBasis.TTM, as_of=date(2026, 6, 30)),
            MetricValue(metric_id="revenue_latest_annual", value=4500.0, unit="USD_M", status=FlowStatus.VALID_REPORTED, basis=MetricBasis.ANNUAL, as_of=date(2025, 12, 31)),
            MetricValue(metric_id="sbc_ttm", value=None, unit="USD_M", status=FlowStatus.INSUFFICIENT_DATA, basis=MetricBasis.TTM, as_of=date(2026, 6, 30)),
            MetricValue(metric_id="dividends_paid_ttm", value=0.0, unit="USD_M", status=FlowStatus.REPORTED_ZERO, basis=MetricBasis.TTM, as_of=date(2026, 6, 30)),
        ),
    )
    distress = DistressRef(
        fast_coverage_reported=DistressCoverage.COMPLETE,
        fast_gate_result="NO_BLOCKING_EVIDENCE_FOUND",
        snapshot_sha256=_h("distress"),
        snapshot_cutoff=date(2026, 6, 30),
        inspected_sources=("SECURITY_MASTER", "SEC_ENTITY_NAME", "XBRL_COMPANYFACTS"),
        deep_coverage_assessed=DistressCoverage.PARTIAL,
    )
    market = MarketRef(snapshot_sha256=_h("market"), provider="SYNTHETIC", price=100.0, price_date=CUTOFFS.price_date)
    pkg = build_intake(
        artifact_id="synthetic-deep0-intake-0001",
        generated_at=GENERATED_AT,
        cutoffs=CUTOFFS,
        identity=build_identity(),
        origin=IntakeOrigin.DIAGNOSTIC,
        registry=registry,
        synthetic=True,
        fast_layer=build_fast_layer(),
        quant=quant,
        distress=distress,
        market=market,
        authorization=AuthorizationRef(
            decision_id="DEC-99999999-001", authorized_by="SYNTHETIC-DIRECTOR", authorized_at=datetime(2026, 9, 1, 11, 0, tzinfo=timezone.utc)
        ),
        source_pack_hash=pack.content_hash,
    )
    return seal_intake(pkg, registry) if seal else pkg


def build_all(registry: IntakeRegistry) -> Dict[str, object]:
    pack = build_source_pack()
    return {
        "synthetic_source_pack": pack,
        "synthetic_evidence_ledger": build_ledger(pack),
        "synthetic_intake_package": build_synthetic_intake(registry, pack),
    }


def artifact_json(artifact) -> str:
    return json.dumps(artifact.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def write_examples(out_dir: Path, registry: IntakeRegistry) -> Tuple[Path, ...]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, artifact in build_all(registry).items():
        p = out_dir / f"{name}.json"
        p.write_text(artifact_json(artifact), encoding="ascii", newline="\n")
        paths.append(p)
    return tuple(paths)

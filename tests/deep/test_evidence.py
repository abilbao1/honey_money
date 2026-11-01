# -*- coding: utf-8 -*-
"""DEEP evidence ledger: claim contract, mechanical validators, search-log coverage (synthetic data only)."""

import pytest
from pydantic import ValidationError

from src.deep import examples as ex
from src.deep.evidence import (
    Corroboration,
    EvidenceClaim,
    check_element_coverage,
    compute_formula,
    corroboration_status,
    validate_ledger,
)
from tests.deep.helpers import base_claim, claim_dict, redraft, with_claims


@pytest.fixture(scope="module")
def pack():
    return ex.build_source_pack()


@pytest.fixture(scope="module")
def ledger(pack):
    return ex.build_ledger(pack)


def codes(ledger, pack):
    return validate_ledger(ledger, pack).codes()


# --- baseline ----------------------------------------------------------------

def test_synthetic_ledger_has_no_blocking_issues(ledger, pack):
    rep = validate_ledger(ledger, pack)
    assert rep.ok
    assert check_element_coverage(ledger, ["EL-GROWTH", "EL-MOAT", "EL-DEMAND"], pack).ok


# --- claim contract (construction fails closed) --------------------------------

def test_claim_structure_rules():
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(source_id=None))  # FACT needs a source
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(locator=None))
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(value=1.0))  # value without unit
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(value=float("inf"), unit="x"))
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(epistemic_type="CALCULATION", source_id=None, locator=None))
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(epistemic_type="INFERENCE", source_id=None, locator=None))
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(epistemic_type="ASSUMPTION", source_id=None, locator=None))
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(epistemic_type="HUMAN_DECISION", source_id=None, locator=None))
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(epistemic_type="HUMAN_DECISION", decided_by="x", decided_at="2026-09-01T00:00:00Z"))  # cites a source
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(decided_by="x"))  # decision fields on a FACT
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(basis_claim_ids=["CLM-TEST"]))  # self reference
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(claim_id="bad id"))
    with pytest.raises(ValidationError):
        EvidenceClaim.model_validate(base_claim(excerpt="x" * 241))
    ok = EvidenceClaim.model_validate(base_claim(epistemic_type="HUMAN_DECISION", source_id=None, locator=None, decided_by="synthetic reviewer", decided_at="2026-09-01T00:00:00Z"))
    assert ok.epistemic_type.value == "HUMAN_DECISION"


# --- source / point in time ---------------------------------------------------

def test_missing_source_is_blocking(ledger, pack):
    led = with_claims(ledger, [base_claim(source_id="SRC-NOPE")])
    assert "C-SOURCE-MISSING" in codes(led, pack)


def test_claim_on_post_cutoff_source_is_blocking(ledger, pack):
    def late(d):
        s = d["sources"][0]
        s.update(acceptance_datetime="2026-08-15T10:00:00Z", published_on="2026-08-15")

    late_pack = redraft(pack, late)
    led = redraft(ledger, lambda d: d.update(parent_hashes=[late_pack.content_hash], source_pack_hash=late_pack.content_hash))
    out = codes(led, late_pack)
    assert "C-PIT-AFTER-CUTOFF" in out


def test_unproven_source_blocks_material_claims_but_only_warns_for_context(ledger, pack):
    material = base_claim(claim_id="CLM-OP-MAT", epistemic_type="MARKET_OPINION", source_id="SRC-SYN-SELLSIDE", locator="p1", materiality="SUPPORTING", as_of=None)
    context = base_claim(claim_id="CLM-OP-CTX", epistemic_type="MARKET_OPINION", source_id="SRC-SYN-SELLSIDE", locator="p1", materiality="CONTEXT", as_of=None)
    assert "C-PIT-UNPROVEN" in codes(with_claims(ledger, [material]), pack)
    rep = validate_ledger(with_claims(ledger, [context]), pack)
    assert rep.ok and "C-PIT-UNPROVEN" in rep.codes(rep.warnings[0].severity)


def test_unknown_pit_blocks_material_claims(ledger, pack):
    def strip_proof(d):
        s = d["sources"][4]  # industry source
        s["pit_proof"] = "NONE"
        s["archive_ref"] = None

    p2 = redraft(pack, strip_proof)
    led = redraft(ledger, lambda d: d.update(parent_hashes=[p2.content_hash], source_pack_hash=p2.content_hash))
    assert "C-PIT-UNKNOWN" in codes(led, p2)


# --- epistemic type vs source ---------------------------------------------------

def test_fact_cannot_rest_on_narrative_or_opinion_sources(ledger, pack):
    for sid in ("SRC-SYN-PR", "SRC-SYN-INDUSTRY", "SRC-SYN-SELLSIDE"):
        led = with_claims(ledger, [base_claim(source_id=sid)])
        assert "C-FACT-FROM-NARRATIVE" in codes(led, pack), sid


def test_management_statement_must_be_issuer_authored(ledger, pack):
    led = with_claims(ledger, [base_claim(epistemic_type="MANAGEMENT_STATEMENT", source_id="SRC-SYN-INDUSTRY", as_of=None)])
    out = codes(led, pack)
    assert "C-MGMT-SOURCE-KIND" in out and "C-MGMT-NOT-ISSUER" in out


def test_market_opinion_cannot_rest_on_sec_filing(ledger, pack):
    led = with_claims(ledger, [base_claim(epistemic_type="MARKET_OPINION", source_id="SRC-SYN-10K", as_of=None)])
    assert "C-OPINION-SOURCE-KIND" in codes(led, pack)


def test_market_size_cannot_be_a_fact(ledger, pack):
    led = with_claims(ledger, [base_claim(topic="MARKET_SIZE", source_id="SRC-SYN-10K")])
    assert "C-MARKET-SIZE-AS-FACT" in codes(led, pack)
    ok = with_claims(ledger, [base_claim(topic="MARKET_SIZE", epistemic_type="MANAGEMENT_STATEMENT", source_id="SRC-SYN-10K", as_of=None)])
    assert "C-MARKET-SIZE-AS-FACT" not in codes(ok, pack)


def test_fact_dated_after_cutoff_is_blocking_but_forecasts_are_not(ledger, pack):
    late = with_claims(ledger, [base_claim(as_of="2026-07-31")])  # financial cutoff is 2026-06-30
    assert "C-ASOF-AFTER-CUTOFF" in codes(late, pack)
    forecast = base_claim(claim_id="CLM-FC", epistemic_type="FORECAST", source_id=None, locator=None, as_of="2027-12-31", basis_claim_ids=["CLM-REV-CUR"])
    assert "C-ASOF-AFTER-CUTOFF" not in codes(with_claims(ledger, [forecast]), pack)


# --- calculations -----------------------------------------------------------------

def test_formulas_are_deterministic():
    assert compute_formula("difference", [5.0, 3.0]) == 2.0
    assert compute_formula("ratio", [6.0, 3.0]) == 2.0
    assert compute_formula("growth", [100.0, 120.0]) == pytest.approx(0.2)
    assert compute_formula("cagr", [100.0, 121.0], periods=2) == pytest.approx(0.1)
    assert compute_formula("sum", [1.0, 2.0, 3.0]) == 6.0
    with pytest.raises(ZeroDivisionError):
        compute_formula("ratio", [1.0, 0.0])
    with pytest.raises(ValueError):
        compute_formula("sqrt", [4.0])
    with pytest.raises(ValueError):
        compute_formula("cagr", [100.0, -5.0], periods=2)


def _calc_claim(value, inputs=("CLM-REV-PRIOR", "CLM-REV-CUR"), formula="growth"):
    return base_claim(
        claim_id="CLM-CALC", epistemic_type="CALCULATION", source_id=None, locator=None, as_of="2026-06-30", value=value, unit="ratio",
        calculation={"formula_id": formula, "input_claim_ids": list(inputs), "periods": None, "relative_tolerance": 1e-9},
    )


def test_calculation_must_match_recomputation(ledger, pack):
    assert validate_ledger(with_claims(ledger, [_calc_claim(0.2)]), pack).ok
    assert "C-CALC-MISMATCH" in codes(with_claims(ledger, [_calc_claim(0.25)]), pack)


def test_calculation_inputs_must_exist_and_be_numeric(ledger, pack):
    assert "C-REFERENCE-MISSING" in codes(with_claims(ledger, [_calc_claim(0.2, inputs=("CLM-REV-PRIOR", "CLM-GHOST"))]), pack)
    non_numeric = _calc_claim(0.2, inputs=("CLM-REV-PRIOR", "CLM-MGMT-DEMAND"))
    assert "C-CALC-INPUT-NOT-NUMERIC" in codes(with_claims(ledger, [non_numeric]), pack)


def test_calculation_with_zero_denominator_is_undefined(ledger, pack):
    zero = base_claim(claim_id="CLM-ZERO", value=0.0, unit="USD_M", source_id="SRC-SYN-10Q", locator="x", as_of="2026-06-30")
    calc = _calc_claim(1.0, inputs=("CLM-REV-CUR", "CLM-ZERO"), formula="ratio")
    assert "C-CALC-UNDEFINED" in codes(with_claims(ledger, [zero, calc]), pack)


def test_circular_dependencies_are_blocking(ledger, pack):
    a = base_claim(claim_id="CLM-CYC-A", epistemic_type="INFERENCE", source_id=None, locator=None, as_of=None, basis_claim_ids=["CLM-CYC-B"], rationale="r")
    b = base_claim(claim_id="CLM-CYC-B", epistemic_type="INFERENCE", source_id=None, locator=None, as_of=None, basis_claim_ids=["CLM-CYC-A"], rationale="r")
    assert "C-BASIS-CYCLE" in codes(with_claims(ledger, [a, b]), pack)


def test_missing_basis_reference_is_blocking(ledger, pack):
    inf = base_claim(claim_id="CLM-INF-X", epistemic_type="INFERENCE", source_id=None, locator=None, as_of=None, basis_claim_ids=["CLM-GHOST"], rationale="r")
    assert "C-REFERENCE-MISSING" in codes(with_claims(ledger, [inf]), pack)


# --- competitive claims: attributed evidence allowed, independence reported ------------------

def _moat(**kw):
    return base_claim(claim_id="CLM-MOAT-X", epistemic_type="MANAGEMENT_STATEMENT", topic="MOAT", materiality="CORE", source_id="SRC-SYN-10K",
                      locator="Item 1", as_of=None, **kw)


def warning_codes(ledger, pack):
    return {i.code for i in validate_ledger(ledger, pack).warnings}


def test_company_only_competitive_claim_is_attributed_evidence_not_a_block(ledger, pack):
    led = with_claims(ledger, [_moat()])
    rep = validate_ledger(led, pack)
    assert rep.ok
    assert "C-COMPETITIVE-ISSUER-ONLY" in {i.code for i in rep.warnings}
    assert corroboration_status(led, pack)["CLM-MOAT-X"] is Corroboration.ATTRIBUTED_ONLY


def test_independent_corroboration_is_reported_as_independent(ledger, pack):
    led = with_claims(ledger, [_moat(corroborated_by=["CLM-PEER-SHARE"])])
    assert validate_ledger(led, pack).ok
    assert "C-COMPETITIVE-ISSUER-ONLY" not in warning_codes(led, pack)
    assert corroboration_status(led, pack)["CLM-MOAT-X"] is Corroboration.INDEPENDENT


def test_sell_side_or_own_claim_cannot_be_listed_as_corroboration(ledger, pack):
    opinion = base_claim(claim_id="CLM-SS", epistemic_type="MARKET_OPINION", source_id="SRC-SYN-SELLSIDE", locator="p1", materiality="CONTEXT", as_of=None)
    assert "C-CORROBORATION-NOT-INDEPENDENT" in codes(with_claims(ledger, [opinion, _moat(corroborated_by=["CLM-SS"])]), pack)
    own = base_claim(claim_id="CLM-OWN", epistemic_type="MANAGEMENT_STATEMENT", source_id="SRC-SYN-10K", locator="Item 7", materiality="CONTEXT", as_of=None)
    assert "C-CORROBORATION-NOT-INDEPENDENT" in codes(with_claims(ledger, [own, _moat(corroborated_by=["CLM-OWN"])]), pack)


def test_sell_side_corroboration_leaves_the_claim_attributed_only(ledger, pack):
    opinion = base_claim(claim_id="CLM-SS", epistemic_type="MARKET_OPINION", source_id="SRC-SYN-SELLSIDE", locator="p1", materiality="CONTEXT", as_of=None)
    led = with_claims(ledger, [opinion, _moat(corroborated_by=["CLM-SS"])])
    assert corroboration_status(led, pack)["CLM-MOAT-X"] is Corroboration.ATTRIBUTED_ONLY


def test_another_issuers_filing_counts_as_independent_of_the_subject(ledger, pack):
    peer = _moat()
    peer["source_id"] = "SRC-SYN-PEER10K"
    peer["epistemic_type"] = "FACT"
    peer["as_of"] = "2025-12-31"
    led = with_claims(ledger, [peer])
    assert "C-COMPETITIVE-ISSUER-ONLY" not in warning_codes(led, pack)
    assert corroboration_status(led, pack)["CLM-MOAT-X"] is Corroboration.INDEPENDENT


def test_competitive_inference_without_any_sourced_link_is_blocking(ledger, pack):
    assume = base_claim(claim_id="CLM-ASM", epistemic_type="ASSUMPTION", source_id=None, locator=None, as_of=None, rationale="r")
    inf = base_claim(claim_id="CLM-MOAT-INF", epistemic_type="INFERENCE", topic="MOAT", materiality="CORE", source_id=None, locator=None,
                     as_of=None, basis_claim_ids=["CLM-ASM"], rationale="r")
    assert "C-COMPETITIVE-NO-SOURCE" in codes(with_claims(ledger, [assume, inf]), pack)


# --- ledger vs pack ----------------------------------------------------------------------

def test_ledger_must_reference_the_sealed_pack(ledger, pack):
    other = redraft(pack, lambda d: d["sources"][0].update(title="changed"))
    assert "L-PACK-HASH" in codes(ledger, other)
    draft = redraft(pack, seal=False)
    assert "L-PACK-UNSEALED" in codes(ledger, draft)


def test_subject_and_synthetic_mismatch_are_blocking(ledger, pack):
    other_subject = redraft(pack, lambda d: d.update(subject_cik="9999990007"))
    out = codes(redraft(ledger, lambda d: d.update(parent_hashes=[other_subject.content_hash], source_pack_hash=other_subject.content_hash)), other_subject)
    assert "L-SUBJECT-MISMATCH" in out


def test_ledger_cannot_widen_cutoffs_beyond_its_pack(ledger, pack):
    def widen(d):
        d["cutoffs"]["financial_cutoff"] = "2026-07-15"

    assert "L-CUTOFF-WIDENED" in codes(redraft(ledger, widen), pack)


# --- search log and coverage ----------------------------------------------------------------

def test_search_log_results_must_exist_match_element_and_stance(ledger, pack):
    log = ledger.model_dump(mode="json")["search_log"]

    def with_log(entry):
        return redraft(ledger, lambda d: d.update(search_log=[e for e in log if e["entry_id"] != entry["entry_id"]] + [entry]))

    ghost = dict(log[0], result_claim_ids=["CLM-GHOST"])
    wrong_element = dict(log[0], element_id="EL-MOAT")
    wrong_stance = dict(log[0], result_claim_ids=["CLM-REV-CUR"])
    assert "E-LOG-CLAIM-MISSING" in codes(with_log(ghost), pack)
    assert "E-LOG-ELEMENT-MISMATCH" in codes(with_log(wrong_element), pack)
    assert "E-LOG-STANCE-MISMATCH" in codes(with_log(wrong_stance), pack)
    with pytest.raises(ValidationError):
        with_log(dict(log[0], outcome="FOUND", result_claim_ids=[]))


def test_coverage_requires_support_and_a_logged_contradiction_search(ledger):
    assert check_element_coverage(ledger, ["EL-MOAT"]).ok
    no_search = redraft(ledger, lambda d: d.update(search_log=[e for e in d["search_log"] if e["element_id"] != "EL-MOAT"]))
    assert check_element_coverage(no_search, ["EL-MOAT"]).codes() == ["E-NO-CONTRA-SEARCH"]
    only_support_search = redraft(ledger, lambda d: d["search_log"][1].update(search_for="SUPPORT"))
    assert "E-NO-CONTRA-SEARCH" in check_element_coverage(only_support_search, ["EL-MOAT"]).codes()
    assert check_element_coverage(ledger, ["EL-UNKNOWN"]).codes() == ["E-NO-SUPPORT", "E-NO-CONTRA-SEARCH"]
    unsearchable = redraft(ledger, lambda d: d["search_log"][1].update(outcome="NOT_SEARCHABLE"))
    assert "E-NO-CONTRA-SEARCH" in check_element_coverage(unsearchable, ["EL-MOAT"]).codes()


def _log(ledger):
    return ledger.model_dump(mode="json")["search_log"]


def test_a_documented_search_with_nothing_found_satisfies_the_antithesis(ledger, pack):
    """No minimum number of contradicting claims: NOT_FOUND from an independent search is a valid result."""
    entries = [e for e in _log(ledger) if e["element_id"] == "EL-MOAT" and e["search_for"] == "CONTRADICTION"]
    assert entries and all(e["outcome"] == "NOT_FOUND" and not e["result_claim_ids"] for e in entries)
    assert not [c for c in ledger.claims if c.element_id == "EL-MOAT" and c.stance.value == "CONTRADICTS"]
    assert check_element_coverage(ledger, ["EL-MOAT"], pack).ok


def test_a_mirror_of_the_support_query_is_not_an_independent_search(ledger, pack):
    def mirror(d):
        support = next(e for e in d["search_log"] if e["element_id"] == "EL-MOAT" and e["search_for"] == "SUPPORT")
        for e in d["search_log"]:
            if e["element_id"] == "EL-MOAT" and e["search_for"] == "CONTRADICTION":
                e["query"] = "  " + support["query"].upper() + " "

    mirrored = redraft(ledger, mirror)
    assert check_element_coverage(mirrored, ["EL-MOAT"], pack).codes() == ["E-CONTRA-SEARCH-NOT-INDEPENDENT"]


def test_searching_only_the_companys_own_documents_is_flagged_not_blocked(ledger, pack):
    def own_only(d):
        for e in d["search_log"]:
            if e["element_id"] == "EL-MOAT" and e["search_for"] == "CONTRADICTION":
                e["searched_source_ids"] = ["SRC-SYN-10K"]

    rep = check_element_coverage(redraft(ledger, own_only), ["EL-MOAT"], pack)
    assert rep.ok and "E-CONTRA-SEARCH-ISSUER-ONLY" in {i.code for i in rep.warnings}

    def third_party(d):
        for e in d["search_log"]:
            if e["element_id"] == "EL-MOAT" and e["search_for"] == "CONTRADICTION":
                e["searched_source_ids"] = ["SRC-SYN-10K", "SRC-SYN-PEER10K"]

    assert not check_element_coverage(redraft(ledger, third_party), ["EL-MOAT"], pack).warnings


def test_searched_sources_must_exist_and_be_available_at_the_cutoff(ledger, pack):
    def ghost(d):
        d["search_log"][0]["searched_source_ids"] = ["SRC-GHOST"]

    assert "E-LOG-SOURCE-MISSING" in codes(redraft(ledger, ghost), pack)


def test_duplicate_claim_ids_rejected_at_construction(ledger):
    with pytest.raises(ValidationError):
        redraft(ledger, lambda d: d["claims"].append(dict(d["claims"][0])))
    assert claim_dict(ledger, "CLM-REV-CUR")["value"] == 1200.0

"""Distress (D5) on real SEC documentary evidence.

The fixture holds the real entries of the documentary snapshots (8-K items and the analysed annual
reports): Cumulus Media (8-K Item 1.03 in March 2026 and an auditor going-concern doubt), AgEagle
Aerial (going concern in its 10-K of March 2026), Arena Group (going concern), Bed Bath & Beyond
(Item 1.03 in 2023) and Motors Liquidation Company (in liquidation); and the eight companies the old
gate flagged by mistake in the 0.7 diagnosis (AMD, FSS, LRCX, ADSK, HQY, TDG, FICO, TENB).
"""
import json
from pathlib import Path

import pytest

from src.screening.distress import BLOCKED, CLEAR, NO_EVIDENCE, evaluate

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "distress" / "real_documentary_entities.json"


@pytest.fixture(scope="module")
def entities():
    return json.loads(FIXTURE.read_text())


@pytest.mark.parametrize("cik, reason", [
    ("0001058623", "BANKRUPTCY"),     # Cumulus Media: 8-K Item 1.03 filed 2026-03-05
    ("0000008504", "GOING_CONCERN"),  # AgEagle Aerial Systems: auditor doubt, 10-K filed 2026-03-31
    ("0000894871", "GOING_CONCERN"),  # The Arena Group: auditor doubt, 10-K filed 2026-03-16
])
def test_recent_bankruptcy_or_going_concern_blocks(entities, cik, reason):
    d = evaluate(entities["positives_2026-10-08"][cik], "2026-10-08")
    assert d.status == BLOCKED and d.reason == reason
    assert d.evidence


def test_only_the_last_18_months_count(entities):
    bbby = entities["positives_2026-10-08"]["0000886158"]          # Item 1.03 filed in 2023
    assert evaluate(bbby, "2026-10-08").status == CLEAR
    assert evaluate(bbby, "2024-01-15").reason == "BANKRUPTCY"
    cumulus = entities["positives_2026-10-08"]["0001058623"]       # Item 1.03 filed 2026-03-05
    assert evaluate(cumulus, "2026-02-01").reason != "BANKRUPTCY"   # not filed yet at that cutoff


def test_liquidation_of_a_real_liquidating_company(entities):
    # Motors Liquidation Company: its Item 1.03 (2009-2011) is too old, its name is a liquidation
    d = evaluate(entities["positives_2026-10-08"]["0000040730"], "2026-10-08")
    assert d.status == BLOCKED and d.reason == "LIQUIDATION"


@pytest.mark.parametrize("cik", ["0000002488", "0000277509", "0000707549", "0000769397",
                                 "0001428336", "0001260221", "0000814547", "0001660280"])
def test_no_false_positives_of_the_old_gate(entities, cik):
    # negative equity (TDG, FICO, TENB), 8-K Item 2.04 (LRCX, ADSK, HQY) and old XBRL compromise
    # tags (AMD, FSS) are not distress
    assert evaluate(entities["controls_2026-11-21"][cik], "2026-11-21").status == CLEAR


def test_liquidating_entity_name_and_no_evidence():
    assert evaluate(None, "2026-11-21", "XYZ LIQUIDATING TRUST").reason == "LIQUIDATION"
    assert evaluate(None, "2026-11-21", "Normal Corp").status == NO_EVIDENCE

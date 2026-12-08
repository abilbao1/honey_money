"""Unit tests for the 3-way blind growth triangulation engine (src/deep/growth.py)."""
import pytest

from src.deep import growth as G
from src.deep.signals import Signal
from src.deep.validate import Pack


def test_segment_sum_of_parts_enforces_85pct_coverage_and_detects_distinct_phases():
    # Coverage < 85% (like ANF gift cards + royalties) must be rejected -> None
    low_cov = [
        Signal("segment:ProductOrService:Gift Card", -0.05, "2026-09-30", "ingresos de 3 meses 27 M$ (61% del total del eje)"),
        Signal("segment:ProductOrService:Royalty", 0.03, "2026-09-30", "ingresos de 3 meses 17 M$ (39% del total del eje)"),
    ]
    assert G.segment_sum_of_parts(low_cov, rev_ttm=5_000e6) is None
    assert G.segment_sum_of_parts(low_cov) is None

    # Coverage >= 85% with two segments in distinct phases (Data Center +60%, Gaming +5%) -> positive mix shift
    high_cov = [
        Signal("segment:StatementBusinessSegments:Data Center", 0.60, "2026-09-30", "ingresos de 3 meses 600 M$ (60% de los ingresos totales)"),
        Signal("segment:StatementBusinessSegments:Gaming", 0.05, "2026-09-30", "ingresos de 3 meses 400 M$ (40% de los ingresos totales)"),
        # Child member ("parte de Data Center") must be excluded from sum
        Signal("segment:StatementBusinessSegments:Hyperscale", 0.70, "2026-09-30", "ingresos de 3 meses 300 M$ (30% de los ingresos totales, parte de Data Center)"),
    ]
    sop = G.segment_sum_of_parts(high_cov)
    assert sop is not None
    assert sop["coverage"] == pytest.approx(1.0)
    assert sop["distinct_phases"] is True
    assert sop["y1_growth"] == pytest.approx(0.38, abs=1e-3)
    assert sop["y2_growth"] > sop["y1_growth"]   # faster segment gains weight in Year 2


def test_s_curve_from_share_target_and_sector_top_down():
    # Holding share (5% -> 5%) in a 4% growing sector gives 4% CAGR
    hold = G.s_curve_from_share_target(rev0=500.0, sector_rev0=10_000.0, sector_g=0.04, target_share_5y=0.05)
    assert hold["cagr_5y"] == pytest.approx(0.04, abs=1e-3)
    # Gaining share (5% -> 8%) grows faster than sector, tapering from Year 1 to Year 5
    gain = G.s_curve_from_share_target(rev0=500.0, sector_rev0=10_000.0, sector_g=0.04, target_share_5y=0.08)
    assert gain["cagr_5y"] > 0.10
    assert gain["path"][0]["growth"] > gain["path"][-1]["growth"]
    # Losing share (5% -> 3%) grows slower than sector (negative)
    lose = G.s_curve_from_share_target(rev0=500.0, sector_rev0=10_000.0, sector_g=0.04, target_share_5y=0.03)
    assert lose["cagr_5y"] < 0.0

    # Synthetic SEC panel with 10 peers in SIC 3674
    panel = {}
    for i in range(10):
        base_r = 1e9 * (i + 1)
        panel[f"00000000{i:02d}"] = {
            "sic4": "3674", "ff48": "Chips",
            "ser": {str(y): [base_r * (1.06 ** (y - 2015)), 0.18, f"{y + 1}-02-15"] for y in range(2015, 2026)},
        }
    td = G.sector_top_down("0000000000", 1e9 * (1.06 ** 10), 0.10, "3674", "Chips", panel, "2026-06-30")
    assert td is not None
    assert "SIC 3674" in td["sector_label"]
    assert td["sector_peers"] == 10
    assert td["sector_cagr_5y"] == pytest.approx(0.06, abs=1e-3)


def test_historical_analogs_point_in_time_and_triangulation_discrepancy():
    panel = {}
    for i in range(35):
        g = 0.04 + (i % 5) * 0.02
        panel[f"00000010{i:02d}"] = {
            "sic4": "3021", "ff48": "Clths",
            "ser": {str(y): [1e9 * ((1 + g) ** (y - 2012)), 0.15, f"{y + 1}-03-01"] for y in range(2012, 2025)},
        }
    h = G.historical_analogs("0000999999", 1.5e9, 0.06, 0.06, 0.15, "Clths", panel, "2025-06-30", k=30)
    assert h is not None
    assert "Clths" in h["mode"]
    assert h["cagr_5y_p25"] <= h["cagr_5y_p50"] <= h["cagr_5y_p75"]
    assert len(h["curve5"]) == 5

    # Blind validators
    pack_bu = Pack({"F1": ("Guía sube 5%.", "Guidance up 5%.")}, {"S:revenue_run_rate": 1000e6})
    bu_ans = {"year1_growth": 0.15, "year2_growth": 0.15, "range_y1_y2": {"low": 0.10, "high": 0.20},
              "segments_in_different_phases": False, "confidence": "alta", "rationale": "Fuerte demanda.", "evidence": ["F1"]}
    assert G.check_bottom_up(bu_ans, pack_bu) == []

    pack_td = Pack({"F1": ("Gana cuota.", "Gaining share.")}, {})
    td_ans = {"share_direction": "mantiene", "target_share_5y": {"bear": 0.03, "base": 0.05, "bull": 0.07},
              "rationale": "Estable.", "evidence": ["F1"]}
    assert G.check_top_down(td_ans, pack_td) == []

    # High discrepancy (>= 8 pts) when BU says +15% and historical says ~+6%
    td_py = G.sector_top_down("0000999999", 1.5e9, 0.06, "3021", "Clths", panel, "2025-06-30")
    tri = G.assemble({"revenue_ttm_usd": 1.5e9}, bu_ans, td_py, td_ans, h, [], 1.5e9)
    assert tri["discrepancy_pts"] >= 0.08
    assert tri["high_discrepancy"] is True
    assert tri["terminal_anchors"]["bear"] <= tri["terminal_anchors"]["base"] <= tri["terminal_anchors"]["bull"]
    txt = G.prompt_text(tri)
    assert "DISCREPANCIA ALTA" in txt
    assert "Vía 1" in txt and "Vía 2" in txt and "Vía 3" in txt


def test_check_top_down_and_bottom_up_allow_empty_evidence_when_pack_is_empty():
    from src.deep.validate import Pack

    td_ans = {
        "share_direction": "mantiene",
        "target_share_5y": {"bear": 0.0014, "base": 0.0016, "bull": 0.0022},
        "rationale": "Supuesto neutral ante la ausencia de hechos cualitativos en el paquete.",
        "evidence": [],
    }
    assert G.check_top_down(td_ans, Pack({}, {})) == []
    # Still rejects fabricated citations even when pack is empty
    assert G.check_top_down({**td_ans, "evidence": ["F999"]}, Pack({}, {}))
    # Still requires citations when facts exist
    assert G.check_top_down(td_ans, Pack({"F1": ("hecho", "cita")}, {}))

    bu_ans = {
        "year1_growth": 0.08,
        "year2_growth": 0.06,
        "range_y1_y2": {"low": 0.04, "high": 0.10},
        "confidence": "baja",
        "rationale": "Sin hechos disponibles en el paquete.",
        "evidence": [],
    }
    assert G.check_bottom_up(bu_ans, Pack({}, {})) == []
    assert G.check_bottom_up(bu_ans, Pack({}, {"S:revenue_ttm": 100.0}))

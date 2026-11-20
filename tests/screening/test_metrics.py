import pytest
from src.screening.metrics import build_discrete_quarters, calculate_strict_ttm, get_latest_balance_sheet_val

def test_get_latest_balance_sheet_val():
    facts = [
        {'end': '2023-12-31', 'val': 100, 'source_tag': 'TagA'},
        {'end': '2024-12-31', 'val': 200, 'source_tag': 'TagA'}
    ]
    assert get_latest_balance_sheet_val(facts) == 200

    facts = [
        {'end': '2024-12-31', 'val': 200, 'source_tag': 'TagA'},
        {'end': '2024-12-31', 'val': 200, 'source_tag': 'TagA'}
    ]
    assert get_latest_balance_sheet_val(facts) == 200
    
    facts = [
        {'end': '2024-12-31', 'val': 50, 'source_tag': 'LeaseCurrent'},
        {'end': '2024-12-31', 'val': 400, 'source_tag': 'LeaseNoncurrent'}
    ]
    assert get_latest_balance_sheet_val(facts) == 450
    
def test_build_discrete_quarters():
    facts = [
        {'start': '2024-01-01', 'end': '2024-03-31', 'val': 10}, # Q1 (90 days)
        {'start': '2024-01-01', 'end': '2024-06-30', 'val': 25}, # H1 (181 days) -> infers Q2 = 15
        {'start': '2024-01-01', 'end': '2024-09-30', 'val': 45}, # YTD Q3 (273 days) -> infers Q3 = 20
        {'start': '2024-01-01', 'end': '2024-12-31', 'val': 60}  # FY (365 days) -> infers Q4 = 15
    ]
    
    q_facts = build_discrete_quarters(facts)
    q_vals = sorted([q['val'] for q in q_facts])
    assert q_vals == [10, 15, 15, 20]

def test_calculate_strict_ttm():
    facts = [
        {'start': '2023-01-01', 'end': '2023-03-31', 'val': 10},
        {'start': '2023-04-01', 'end': '2023-06-30', 'val': 10},
        {'start': '2023-07-01', 'end': '2023-09-30', 'val': 10},
        {'start': '2023-10-01', 'end': '2023-12-31', 'val': 10},
        
        {'start': '2024-01-01', 'end': '2024-03-31', 'val': 20},
        {'start': '2024-04-01', 'end': '2024-06-30', 'val': 20},
        {'start': '2024-07-01', 'end': '2024-09-30', 'val': 20},
        {'start': '2024-10-01', 'end': '2024-12-31', 'val': 20},
    ]
    
    ttm, q_count, confident = calculate_strict_ttm(facts)
    assert ttm == 80
    assert q_count == 4
    from src.screening.models import GateStatus
    assert confident == GateStatus.PASS
    
    facts_missing = facts[:-1]
    ttm, q_count, confident = calculate_strict_ttm(facts_missing)
    assert ttm == 70

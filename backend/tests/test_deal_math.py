"""Deal math from the brief, checked against a hand-worked example."""

import pytest

from app.engine import finance

DEAL = {
    "id": "D-TEST", "purchase_price": 469000, "interest_rate": 0.07, "closing_cost_pct": 0.03,
    "setup_items": [{"item": "Hot tub", "cost": 16250}, {"item": "Game room", "cost": 25000},
                    {"item": "Furniture and decor", "cost": 55000}],
    "annual_opex": 38500, "revenue": {"low": 115000, "mid": 125000, "high": 135000},
}
CLIENT = {"down_payment_pct": 0.20, "cohost_fee_pct": 0.12}


def test_debt_service_matches_standard_mortgage_factor():
    # A 30-year loan at 7% costs $6.6530 a month per $1,000 borrowed.
    loan = 469000 * 0.8
    expected = loan / 1000 * 6.653025 * 12
    assert finance.annual_debt_service(469000, 0.20, 0.07) == pytest.approx(expected, rel=1e-5)


def test_zero_interest_and_full_cash_edge_cases():
    assert finance.annual_debt_service(360000, 0.0, 0.0) == pytest.approx(12000)
    assert finance.annual_debt_service(500000, 1.0, 0.07) == 0


def test_cash_needed_adds_10_percent_buffer_on_setup_only():
    # 20% down + 3% closing + setup * 1.10
    expected = 469000 * 0.20 + 469000 * 0.03 + 96250 * 1.10
    assert finance.cash_needed(DEAL, 0.20) == pytest.approx(expected)
    assert expected == pytest.approx(213745)


def test_cash_flow_and_coc_for_each_revenue_case():
    n = finance.deal_numbers(DEAL, CLIENT)
    debt = finance.annual_debt_service(469000, 0.20, 0.07)
    for case, revenue in DEAL["revenue"].items():
        expected_cf = revenue - 38500 - revenue * 0.12 - debt
        assert n.cash_flow[case] == pytest.approx(expected_cf)
        assert n.coc[case] == pytest.approx(expected_cf / 213745)
    assert n.coc["low"] == pytest.approx(0.1532, abs=1e-4)


def test_same_deal_looks_different_to_different_clients():
    self_managed_big_down = finance.deal_numbers(DEAL, {"down_payment_pct": 0.25, "cohost_fee_pct": 0.0})
    cohosted_small_down = finance.deal_numbers(DEAL, {"down_payment_pct": 0.10, "cohost_fee_pct": 0.12})
    assert self_managed_big_down.cash_needed > cohosted_small_down.cash_needed
    assert self_managed_big_down.debt_service < cohosted_small_down.debt_service
    assert self_managed_big_down.cash_flow["mid"] > cohosted_small_down.cash_flow["mid"]


def test_missing_bedrooms_use_projected_count_from_highlights():
    deal = {"bedrooms": None, "highlights": ["Bed / Bath (projected): 5 / 3, office converts to 5th bedroom"]}
    beds, note = finance.effective_bedrooms(deal)
    assert beds == 5 and "projected" in note
    assert finance.effective_bedrooms({"bedrooms": None, "highlights": []})[0] is None

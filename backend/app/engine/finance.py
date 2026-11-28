"""Deal math from the brief, Part A.

Every number here depends on the client's financing (down payment and
co-hosting fee), so the same deal gives different results for different
clients. All functions are pure so they are easy to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SETUP_BUFFER = 1.10  # 10% buffer on setup items for cost overruns
LOAN_YEARS = 30
CASES = ("low", "mid", "high")


def annual_debt_service(price: float, down_pct: float, rate: float, years: int = LOAN_YEARS) -> float:
    """Yearly payment on a fixed-rate loan of price * (1 - down_pct).

    Standard monthly amortization, multiplied by 12.
    """
    principal = price * (1 - down_pct)
    if principal <= 0:
        return 0.0
    monthly_rate = rate / 12
    n = years * 12
    if monthly_rate == 0:
        return principal / years
    growth = (1 + monthly_rate) ** n
    monthly_payment = principal * monthly_rate * growth / (growth - 1)
    return monthly_payment * 12


def setup_total(deal: dict) -> float:
    return float(sum((item.get("cost") or 0) for item in (deal.get("setup_items") or [])))


def cash_needed(deal: dict, down_pct: float) -> float:
    price = float(deal["purchase_price"])
    closing_pct = float(deal.get("closing_cost_pct") or 0)
    return price * down_pct + price * closing_pct + setup_total(deal) * SETUP_BUFFER


@dataclass
class DealNumbers:
    cash_needed: float
    setup_cost: float
    debt_service: float
    cash_flow: dict  # low / mid / high
    coc: dict  # low / mid / high, as decimals (0.05 = 5%)

    def as_dict(self) -> dict:
        return {
            "cash_needed": round(self.cash_needed),
            "setup_cost": round(self.setup_cost),
            "debt_service": round(self.debt_service),
            "cash_flow": {k: round(v) for k, v in self.cash_flow.items()},
            "coc": {k: round(v, 4) for k, v in self.coc.items()},
        }


def deal_numbers(deal: dict, client: dict) -> DealNumbers:
    down_pct = float(client["down_payment_pct"])
    cohost_pct = float(client.get("cohost_fee_pct") or 0)
    needed = cash_needed(deal, down_pct)
    debt = annual_debt_service(float(deal["purchase_price"]), down_pct, float(deal["interest_rate"]))
    opex = float(deal.get("annual_opex") or 0)
    revenue = deal.get("revenue") or {}
    cash_flow = {}
    coc = {}
    for case in CASES:
        rev = float(revenue.get(case) or 0)
        cf = rev - opex - rev * cohost_pct - debt
        cash_flow[case] = cf
        coc[case] = cf / needed if needed else 0.0
    return DealNumbers(needed, setup_total(deal), debt, cash_flow, coc)


_PROJECTED_BEDS = re.compile(r"bed\s*/\s*bath\s*\(projected\)\s*:\s*(\d+)", re.I)
_CONVERTS_TO = re.compile(r"converts to (\d+)(?:st|nd|rd|th) bedroom", re.I)


def effective_bedrooms(deal: dict) -> tuple[int | None, str | None]:
    """Bedroom count, falling back to a projected count in the highlights.

    Returns (bedrooms, note). D-135 has no bedroom count but its highlights
    say "Bed / Bath (projected): 5 / 3", so we use 5 and tell the rep.
    """
    if deal.get("bedrooms") is not None:
        return int(deal["bedrooms"]), None
    for text in deal.get("highlights") or []:
        for pattern in (_PROJECTED_BEDS, _CONVERTS_TO):
            m = pattern.search(text)
            if m:
                return int(m.group(1)), f"Bedroom count missing; using {m.group(1)} projected from the highlights"
    return None, "Bedroom count missing in the data"

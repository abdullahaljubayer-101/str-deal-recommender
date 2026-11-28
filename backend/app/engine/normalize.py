"""Cleaning up messy place names.

- Deal towns are matched to markets.json even when spelled differently
  ("St. Augustine", "Mc Gaheysville") or missing from the list ("Lake Harmony").
- Client market preferences are free text in the client's own words
  ("Florida", "Upstate NY", "Smokies", "All"). We expand them to market ids
  and keep anything we cannot match ("Charlotte", "Texas Hill Country") so the
  rep can see it.
"""

from __future__ import annotations

import re

# Spelling variants seen in deals.json
TOWN_ALIASES = {
    "st augustine": "saint augustine",
    "st. augustine": "saint augustine",
    "mc gaheysville": "mcgaheysville",
}

# Towns that are in a market but missing from markets.json.
# Lake Harmony, PA is a Poconos lake town (Carbon County).
EXTRA_TOWNS = {("lake harmony", "PA"): "M-01"}

STATE_NAMES = {
    "florida": "FL", "pennsylvania": "PA", "tennessee": "TN", "georgia": "GA",
    "virginia": "VA", "new york": "NY", "oklahoma": "OK", "arizona": "AZ",
    "texas": "TX", "ohio": "OH",
}

# Region words clients use, mapped to market ids
REGION_ALIASES = {
    "upstate ny": ["M-05", "M-06"],
    "upstate new york": ["M-05", "M-06"],
    "smokies": ["M-02"],
    "smoky mountains": ["M-02"],
    "shenandoah": ["M-04"],
    "north georgia": ["M-03"],
    "panhandle": ["M-10"],
    "florida panhandle": ["M-10"],
    "gulf coast": ["M-08", "M-09", "M-10"],
    "clearwater": ["M-08"],
}


def norm(text: str | None) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"\s+", " ", text)
    return TOWN_ALIASES.get(text, text)


def build_town_index(markets: list[dict]) -> dict[tuple[str, str], str]:
    index = {}
    for m in markets:
        for town in m.get("towns") or []:
            index[(norm(town), m["state"])] = m["id"]
    index.update(EXTRA_TOWNS)
    return index


def market_for_deal(deal: dict, town_index: dict) -> str | None:
    return town_index.get((norm(deal.get("city")), deal.get("state")))


def resolve_market_phrases(phrases: list[str], markets: list[dict]) -> tuple[list[str], list[str]]:
    """Turn the client's own words into market ids.

    Returns (market_ids, unmatched_phrases). "All" expands to every market.
    """
    ids: list[str] = []
    unmatched: list[str] = []
    by_name = {norm(m["name"]): m["id"] for m in markets}
    town_index = build_town_index(markets)
    towns = {t: mid for (t, _state), mid in town_index.items()}
    for phrase in phrases or []:
        key = norm(phrase)
        found: list[str] = []
        if key in ("all", "any", "anywhere"):
            found = [m["id"] for m in markets]
        elif key in REGION_ALIASES:
            found = REGION_ALIASES[key]
        elif key in by_name:
            found = [by_name[key]]
        elif key in STATE_NAMES or key.upper() in STATE_NAMES.values():
            state = STATE_NAMES.get(key, key.upper())
            found = [m["id"] for m in markets if m["state"] == state]
        elif key in towns:
            found = [towns[key]]
        else:
            # partial match on market name, e.g. "Shenandoah" -> "Shenandoah Valley"
            found = [mid for name, mid in by_name.items() if key and (key in name or name in key)]
        if found:
            for mid in found:
                if mid not in ids:
                    ids.append(mid)
        else:
            unmatched.append(phrase)
    return ids, unmatched


def property_key(deal: dict) -> str:
    """Same street address + town = same house (D-116 and D-126 are one house, two plans)."""
    return f"{norm(deal.get('address'))}|{norm(deal.get('city'))}|{deal.get('state')}"

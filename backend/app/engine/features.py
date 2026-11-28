"""Plain facts about a deal that the ranking can match against client signals."""

from __future__ import annotations

HEAVY_ITEMS = {"inground pool", "movie theater", "pickleball court"}
NEAR_ACTIVITY_PHRASES = ("walkable", "close to downtown", "ski lifts", "minutes to the beach", "walk to lake")


def deal_features(deal: dict, market: dict | None, setup_cost: float) -> dict:
    highlights = " | ".join(deal.get("highlights") or []).lower()
    notes = (deal.get("analyst_notes") or "").lower()
    items = {(i.get("item") or "").lower() for i in deal.get("setup_items") or []}
    traveler = (market or {}).get("typical_traveler", "").lower()
    lot = deal.get("lot_acres")
    return {
        "waterfront": "lakefront" in highlights or "private dock" in highlights,
        "lake_access": "lake access" in highlights,
        "views": "views" in highlights,
        "privacy": "privacy" in highlights or (lot is not None and lot >= 1.5),
        "small_lot": lot is not None and lot < 0.6,
        "big_lot": lot is not None and lot >= 1.0,
        "near_activities": any(p in highlights for p in NEAR_ACTIVITY_PHRASES),
        "cabin_feel": "log-cabin" in highlights,
        "not_true_cabin": "isn't a true log cabin" in notes and (market or {}).get("setting") == "lake_mountain",
        "ski": "ski lifts" in highlights,
        "newer": "newer build" in highlights,
        "heavy_renovation": setup_cost >= 130_000 or bool(items & HEAVY_ITEMS),
        "light_setup": setup_cost <= 100_000 and not (items & HEAVY_ITEMS),
        "turnkey": bool(deal.get("turnkey")),
        "party_market": any(w in traveler for w in ("bachelor", "party", "spring-break")),
        "family_market": "famil" in traveler,
        "setting": (market or {}).get("setting"),
    }


def data_checks(deal: dict, market: dict | None, setup_cost: float) -> list[str]:
    """Things in the deal record that don't add up. Shown to the rep; they don't change the ranking."""
    flags = []
    notes = (deal.get("analyst_notes") or "").lower()
    items = " | ".join((i.get("item") or "").lower() for i in deal.get("setup_items") or [])
    comps = sorted(c["revenue"] for c in deal.get("comps") or [] if c.get("revenue"))
    mid = (deal.get("revenue") or {}).get("mid")
    if comps and mid:
        median = comps[len(comps) // 2] if len(comps) % 2 else (comps[len(comps) // 2 - 1] + comps[len(comps) // 2]) / 2
        if mid > median * 1.2:
            flags.append(f"Mid revenue ${mid / 1000:,.0f}K is {mid / median - 1:.0%} above the comps' median (${median / 1000:,.0f}K); check the estimate")
    if deal.get("turnkey") and setup_cost >= 60_000:
        flags.append(f"Marked turnkey but the setup plan costs ${setup_cost / 1000:,.0f}K")
    if "pool" in items and "septic" in notes and "pool" in notes:
        flags.append("Setup plan includes a pool, but the analyst says the septic location limits pool placement")
    if "pool" in items and "sloped" in notes:
        flags.append("Setup plan includes a pool on a backyard the analyst calls sloped; confirm it's buildable")
    if "log cabin" in notes and (market or {}).get("setting") != "lake_mountain":
        flags.append("Analyst note talks about a log cabin, which doesn't fit this market; the revenue hedge may be a copy-paste error")
    if deal.get("lot_acres") is None:
        flags.append("Lot size is missing")
    return flags

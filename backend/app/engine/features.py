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
        "not_true_cabin": "isn't a true log cabin" in notes,
        "ski": "ski lifts" in highlights,
        "newer": "newer build" in highlights,
        "heavy_renovation": setup_cost >= 130_000 or bool(items & HEAVY_ITEMS),
        "light_setup": setup_cost <= 100_000 and not (items & HEAVY_ITEMS),
        "turnkey": bool(deal.get("turnkey")),
        "party_market": any(w in traveler for w in ("bachelor", "party", "spring-break")),
        "family_market": "famil" in traveler,
        "setting": (market or {}).get("setting"),
    }

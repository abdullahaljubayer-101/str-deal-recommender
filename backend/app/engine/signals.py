"""Part B: reading what clients say, not only what the form says.

Comments and call summaries are turned into a small, fixed set of signals
(for example "prefer_waterfront" or "avoid_party_markets"). The ranking only
understands this fixed vocabulary, so every boost or penalty can be traced
back to a quote the rep can see.

The default reader is rule-based (keyword patterns), which is free, fast and
deterministic. An LLM reader can produce the same signal schema (see
app/engine/llm.py); the ranking does not care which reader made a signal.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

# kind -> human label shown to the rep
SIGNAL_LABELS = {
    "cash_cap": "Total cash cap",
    "prefer_market": "Interested in market",
    "avoid_market": "Avoid market",
    "drive_markets": "Wants a drive-to market",
    "prefer_setting": "Interested in setting",
    "avoid_setting": "Not interested in setting",
    "prefer_waterfront": "Wants to be on the water",
    "prefer_views": "Wants views",
    "prefer_privacy": "Wants privacy / space from neighbors",
    "prefer_near_activities": "Wants things to do nearby",
    "prefer_cabin_feel": "Wants a real cabin feel",
    "avoid_generic_cabin": "Tired of look-alike cabins",
    "prefer_ski": "Wants ski access",
    "prefer_newer": "Prefers newer builds",
    "avoid_heavy_renovation": "Wants little or no renovation",
    "ok_heavy_renovation": "Fine with a big renovation",
    "prefer_value": "Price-per-size sensitive",
    "prefer_downside": "Cares about the low-revenue case",
    "prefer_big_lot": "Wants a bigger yard",
    "prefer_lower_cash": "Wants to put in less cash",
    "avoid_party_markets": "Avoid party / group-trip markets",
    "prefer_family_markets": "Wants family-travel markets",
    "deadline": "Hard deadline",
    "timing_pass": "Passed only because of timing",
    "unsure": "Unsure about a deal",
    "question": "Open question from client",
}

# Which signals are deal-specific (they describe one deal, not the client)
DEAL_SPECIFIC = {"timing_pass", "unsure", "question"}

MARKET_WORDS = {
    "poconos": "M-01", "east stroudsburg": "M-01",
    "smokies": "M-02", "smoky mountains": "M-02", "gatlinburg": "M-02", "pigeon forge": "M-02",
    "blue ridge": "M-03", "north georgia": "M-03",
    "shenandoah": "M-04",
    "catskills": "M-05", "hunter": "M-05", "windham": "M-05",
    "finger lakes": "M-06",
    "broken bow": "M-07",
    "clearwater": "M-08",
    "bradenton": "M-09",
    "panama city": "M-10", "panhandle": "M-10",
    "saint augustine": "M-11", "st. augustine": "M-11",
    "scottsdale": "M-12",
    "san antonio": "M-13",
    "columbus": "M-14",
    "gulf coast": ["M-08", "M-09"],
}

DRIVE_ORIGINS = {
    # origin words -> markets within an easy drive (from markets.json traveler notes and geography)
    "nj": ["M-01", "M-05"], "new jersey": ["M-01", "M-05"],
    "brooklyn": ["M-01", "M-05"], "nyc": ["M-01", "M-05"], "new york city": ["M-01", "M-05"],
    "houston": ["M-13"], "texas": ["M-13"],
}

MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"


@dataclass
class Signal:
    kind: str
    source: str  # e.g. "call 2026-10-15" or "comment on D-133"
    quote: str
    value: object = None  # market ids, an amount, a date, a deal id...
    strength: float = 1.0  # 1 = normal, 2 = "must"
    deal_id: str | None = None
    extractor: str = "rules"

    @property
    def label(self) -> str:
        return SIGNAL_LABELS.get(self.kind, self.kind)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["label"] = self.label
        return d


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _markets_in(text: str) -> list[str]:
    t = text.lower()
    found = []
    for word, mids in MARKET_WORDS.items():
        if re.search(r"\b" + re.escape(word) + r"\b", t):
            for mid in (mids if isinstance(mids, list) else [mids]):
                if mid not in found:
                    found.append(mid)
    return found


def read_client_text(text: str, source: str) -> list[Signal]:
    """Rules for onboarding notes and call summaries."""
    out: list[Signal] = []

    def add(kind, quote, value=None, strength=1.0):
        out.append(Signal(kind, source, quote, value, strength))

    for s in _sentences(text):
        t = s.lower()
        m = re.search(r"(?:keep|under|below|no more than|max(?:imum)?)[^.$]{0,40}\$\s?(\d{2,4})\s?k", t)
        if m and "cash" in t:
            add("cash_cap", s, int(m.group(1)) * 1000, 2.0)
        mk = _markets_in(s)
        if mk and re.search(r"\bowns?\b|already (?:owns?|has)", t):
            pass  # "Owns one STR in Bradenton" is a property they have, not a market they want
        elif mk:
            if "not interested" in t:
                add("avoid_market", s, mk)
            elif "only if" in t:
                add("prefer_market", s, mk, 0.5)  # conditional interest
            elif "backup" in t:
                add("prefer_market", s, mk, 0.5)
            else:
                add("prefer_market", s, mk)
        if "not interested in mountain" in t:
            add("avoid_setting", s, "lake_mountain", 2.0)
        if "beach" in t and "not interested" not in t:
            add("prefer_setting", s, "beach_coastal")
        if re.search(r"\blake", t):
            add("prefer_setting", s, "lake_mountain")
            add("prefer_waterfront", s, None, 0.5)
        if "on the water" in t or "waterfront" in t:
            add("prefer_waterfront", s)
        if "mountains" in t and "not interested" not in t:
            add("prefer_setting", s, "lake_mountain", 0.5)
        if re.search(r"\bski", t):
            strength = 2.0 if "above all" in t or "really wants" in t else 1.0
            add("prefer_ski", s, None, strength)
        if re.search(r"newer (cabin|build|construction|home)", t):
            add("prefer_newer", s)
        if "view" in t:
            add("prefer_views", s)
        if "secluded" in t or "seclusion" in t:
            add("prefer_privacy", s)
        if "drive" in t or "within three hours" in t or "lives in" in t or "based in" in t:
            markets = []
            for word, mids in DRIVE_ORIGINS.items():
                if re.search(r"\b" + re.escape(word) + r"\b", t):
                    markets += [x for x in mids if x not in markets]
            if markets:
                add("drive_markets", s, markets)
        if any(p in t for p in ("light work only", "not want to manage renovation", "turnkey", "minimal amenities")):
            add("avoid_heavy_renovation", s)
        if any(p in t for p in ("heavier renovation", "big renovation", "transform", "forced appreciation")):
            add("ok_heavy_renovation", s)
        if "parties" in t or "party" in t:
            add("avoid_party_markets", s, None, 2.0)
        if "families" in t or "family trips" in t or "family-oriented" in t:
            add("prefer_family_markets", s)
        if "1031" in t or "must identify" in t:
            dm = re.search(r"(?:by|closes)\s+((?:" + MONTHS + r")\s+\d{1,2})", t)
            if dm:
                add("deadline", s, dm.group(1).title(), 2.0)
        if "this tax year" in t or "this year's taxes" in t:
            # first-year depreciation only counts if the house is bought and placed in service by Dec 31
            add("deadline", s, "December 31", 1.0)
        if re.search(r"looks? the same|every other cabin", t):
            add("avoid_generic_cabin", s)
    return out


def read_comment(comment: str, reaction: str, deal_id: str, source: str) -> list[Signal]:
    """Rules for thumbs up/down comments on a specific deal."""
    out: list[Signal] = []
    if not comment:
        return out
    t = comment.lower()

    def add(kind, value=None, strength=1.0, deal_specific=False):
        out.append(Signal(kind, source, comment, value, strength, deal_id if deal_specific else None))

    if "too close to the neighbor" in t:
        add("prefer_privacy")
    if "price feels high" in t or "high for the size" in t:
        add("prefer_value")
    if "too far from anything" in t:
        add("prefer_near_activities")
    if "cabin feel" in t:
        add("prefer_cabin_feel")
    if "too thin at the low end" in t:
        add("prefer_downside")
    if "too much renovation" in t or re.search(r"\bfix\b|1970s|dated kitchen", t):
        add("avoid_heavy_renovation", None, 1.5)
    if "party town" in t or "party" in t:
        add("avoid_party_markets", None, 2.0)
    if "backyard" in t and "small" in t:
        add("prefer_big_lot")
    if "more cash than" in t:
        add("prefer_lower_cash")
    if "on the water" in t or "lake access" in t or "dock" in t or "waterfront" in t:
        add("prefer_waterfront", None, 2.0 if "must" in t else 1.0)
    if reaction == "up" and "view" in t:
        add("prefer_views")
    if "every other cabin" in t or "looks the same" in t:
        add("avoid_generic_cabin")
    if "timing" in t:
        add("timing_pass", None, 1.0, True)
    unsure = reaction == "down" and re.search(r"\bmaybe\b|not sure", t)
    if unsure:
        add("unsure", None, 1.0, True)
    if not unsure and ("?" in comment or "can we get" in t):
        add("question", None, 1.0, True)
    return out


@dataclass
class ClientSignals:
    items: list[Signal] = field(default_factory=list)

    def of(self, kind: str) -> list[Signal]:
        return [s for s in self.items if s.kind == kind]

    def has(self, kind: str) -> bool:
        return any(s.kind == kind for s in self.items)

    def strength(self, kind: str) -> float:
        return max((s.strength for s in self.of(kind)), default=0.0)

    def markets(self, kind: str) -> dict[str, float]:
        out: dict[str, float] = {}
        for s in self.of(kind):
            for mid in s.value or []:
                out[mid] = max(out.get(mid, 0.0), s.strength)
        return out

    def latest_value(self, kind: str):
        found = self.of(kind)
        return found[-1].value if found else None

    def for_deal(self, kind: str, deal_id: str) -> list[Signal]:
        return [s for s in self.items if s.kind == kind and s.deal_id == deal_id]


def extract_rules(client: dict, calls: list[dict], feedback: list[dict]) -> ClientSignals:
    """All rule-based signals for one client, oldest first."""
    items: list[Signal] = []
    if client.get("notes"):
        items += read_client_text(client["notes"], "onboarding notes")
    for c in sorted(calls, key=lambda c: c["call_date"]):
        items += read_client_text(c["summary"], f"call {c['call_date']}")
    for f in feedback:
        items += read_comment(f.get("comment") or "", f["reaction"], f["deal_id"],
                              f"{'thumbs up' if f['reaction'] == 'up' else 'thumbs down'} on {f['deal_id']}")
    return ClientSignals(items)

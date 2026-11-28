"""Recommendations for one client: hard rules, ranking, explanations.

Flow:
1. Work out the client's limits (budget, avoided markets, bedrooms).
2. Compute each deal's numbers for this client's financing.
3. Exclude any deal that breaks a hard rule, and say which rule.
4. Score the rest: a focus score (cash flow, tax, appreciation or lifestyle)
   plus fit points from the profile, signals and feedback.
5. Explain each score in plain English from the biggest reasons.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from . import finance
from .features import data_checks, deal_features
from .markets import suggest_markets
from .normalize import build_town_index, market_for_deal, property_key, resolve_market_phrases
from .signals import ClientSignals, extract_rules

FOCUS_LABEL = {
    "cash_flow": "cash flow",
    "tax_savings": "first-year tax savings",
    "appreciation": "appreciation",
    "lifestyle": "personal use with low hassle",
}
MIN_COC = 0.03


def money(x: float) -> str:
    return f"${x / 1000:,.0f}K"


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def latest_feedback_by_deal(feedback: list[dict]) -> dict[str, dict]:
    """Latest reaction wins. Feedback is ordered oldest first (seed order / id)."""
    ordered = sorted(enumerate(feedback), key=lambda p: (str(p[1].get("created_at")), p[0]))
    latest: dict[str, dict] = {}
    for _, f in ordered:
        latest[f["deal_id"]] = f
    return latest


def _comfort_upper(budget_range: str | None) -> float | None:
    nums = re.findall(r"\$?(\d+)K", budget_range or "")
    if "-" in (budget_range or "") and len(nums) == 2:
        return int(nums[1]) * 1000
    return None


def budget_limits(client: dict, signals: ClientSignals) -> dict:
    budget = float(client["budget"])
    flexible = client.get("budget_flexibility") == "flexible"
    limit = budget * (1.10 if flexible else 1.0)
    notes = []
    cap = signals.latest_value("cash_cap")
    source = None
    if cap and cap < limit:
        source = signals.of("cash_cap")[-1]
        notes.append(f"Client later capped total cash at about {money(cap)} ({source.source}); using that instead of {money(limit)}.")
        limit = float(cap)
    comfort = _comfort_upper(client.get("budget_range"))
    if comfort and comfort >= budget:
        comfort = None
    if comfort:
        notes.append(f"Budget field says {money(budget)} but the stated range tops out at {money(comfort)}; deals above that are shown with a caution.")
    return {"budget": budget, "flexible": flexible, "limit": limit, "comfort": comfort, "notes": notes}


def hard_rule_breaks(client: dict, deal: dict, nums: finance.DealNumbers, market_id: str | None,
                     avoid_ids: list[str], limits: dict, beds: int | None) -> list[dict]:
    breaks = []
    if nums.cash_needed > limits["limit"]:
        allowed = "up to 10% over budget" if limits["flexible"] else "strict budget"
        breaks.append({"rule": "over_budget",
                       "detail": f"Needs {money(nums.cash_needed)} cash; limit is {money(limits['limit'])} ({allowed})."})
    if market_id and market_id in avoid_ids:
        breaks.append({"rule": "avoided_market", "detail": "In a market the client asked to avoid."})
    if beds is None or beds < int(client.get("min_bedrooms") or 0):
        breaks.append({"rule": "too_few_bedrooms",
                       "detail": f"{beds if beds is not None else 'Unknown'} bedrooms; client needs at least {client.get('min_bedrooms')}."})
    if client.get("main_focus") == "lifestyle":
        if nums.cash_flow["low"] < 0:
            breaks.append({"rule": "does_not_pencil",
                           "detail": f"Loses {money(-nums.cash_flow['low'])} a year in the low case (lifestyle clients need break-even or better)."})
    elif nums.coc["low"] < MIN_COC:
        breaks.append({"rule": "does_not_pencil",
                       "detail": f"Low-case cash-on-cash is {pct(nums.coc['low'])}, under the 3% minimum."})
    return breaks


def focus_metric(focus: str, deal: dict, nums: finance.DealNumbers, market: dict | None,
                 feats: dict, signals: ClientSignals) -> float:
    if focus == "tax_savings":
        return float(deal.get("est_year1_tax_savings") or 0) / nums.cash_needed + nums.coc["mid"] * 0.5
    if focus == "appreciation":
        growth = float(deal["purchase_price"]) * float((market or {}).get("annual_appreciation") or 0.04)
        forced = 0.03 if feats["heavy_renovation"] else 0.0  # value-add upgrades the client wants to do
        return growth / nums.cash_needed + forced + nums.coc["mid"] * 0.3
    if focus == "lifestyle":
        hassle = (1.0 if feats["turnkey"] else 0.0) + (0.5 if feats["light_setup"] else 0.0)
        return hassle + nums.coc["low"]
    weight_low = 0.5 if signals.has("prefer_downside") else 0.25
    return nums.coc["mid"] * (1 - weight_low) + nums.coc["low"] * weight_low


def focus_reason(focus: str, deal: dict, nums: finance.DealNumbers, market: dict | None, feats: dict) -> str:
    coc = f"{pct(nums.coc['mid'])} cash-on-cash (mid), {pct(nums.coc['low'])} in the low case"
    if focus == "tax_savings":
        return f"About {money(deal.get('est_year1_tax_savings') or 0)} estimated first-year tax savings on {money(nums.cash_needed)} cash; {coc}"
    if focus == "appreciation":
        rate = (market or {}).get("annual_appreciation")
        extra = "; big value-add plan to force appreciation" if feats["heavy_renovation"] else ""
        return f"{market['name'] if market else 'Market'} expects {pct(rate or 0)} yearly price growth{extra}; {coc}"
    if focus == "lifestyle":
        hassle = "turnkey" if feats["turnkey"] else ("light setup" if feats["light_setup"] else "needs setup work")
        return f"Covers its costs even in the low case ({money(nums.cash_flow['low'])}/yr), {hassle}"
    return f"{coc}, on {money(nums.cash_needed)} cash"


def fit_points(client: dict, deal: dict, nums, market: dict | None, market_id: str | None, feats: dict,
               signals: ClientSignals, pref_ids: list[str], liked: list[dict], disliked: list[dict],
               deal_feats: dict, limits: dict) -> list[tuple[float, str]]:
    """(points, reason) pairs. Positive helps, negative hurts."""
    pts: list[tuple[float, str]] = []
    mname = market["name"] if market else "this market"

    # Stated and spoken market interest
    if market_id in pref_ids:
        pts.append((15, f"In {mname}, a market the client asked for"))
    spoken = signals.markets("prefer_market")
    if market_id in spoken and market_id not in pref_ids:
        pts.append((8 * spoken[market_id], f"Client brought up {mname} on a call"))
    elif market_id in spoken:
        pts.append((3, f"Client also mentioned {mname} on a call"))
    if pref_ids and market_id not in pref_ids and market_id not in spoken:
        pts.append((-6, f"{mname} is outside the markets the client named"))
    drive = signals.markets("drive_markets")
    if market_id in drive:
        pts.append((5, f"{mname} is an easy drive from where the client lives"))
    if market_id in signals.markets("avoid_market"):
        pts.append((-15, f"Client said they are not interested in {mname}"))

    # Setting (lake/mountain, beach, urban)
    rank = (client.get("setting_rank") or {}).get(feats["setting"])
    if rank == 1:
        pts.append((8, "Matches the client's favorite kind of trip"))
    elif rank == 3:
        pts.append((-10, "The client's least favorite kind of trip"))
    for s in signals.of("avoid_setting"):
        if s.value == feats["setting"]:
            pts.append((-15, "Client said they are not interested in this kind of place"))
            break
    if feats["setting"] in {s.value for s in signals.of("prefer_setting")} and rank != 1:
        pts.append((4, "Client recently showed interest in this kind of place"))

    # Wow factors from the profile
    wow = set(client.get("wow_factors") or [])
    if "views" in wow and feats["views"]:
        pts.append((5, "Has the views the client wants"))
    if "waterfront" in wow and feats["waterfront"]:
        pts.append((6, "Waterfront, one of the client's wow factors"))
    if "seclusion" in wow and feats["privacy"]:
        pts.append((4, "Private, secluded lot"))

    # Signals from calls and comments
    w = signals.strength("prefer_waterfront")
    if w:
        if feats["waterfront"]:
            pts.append((8 * w, "On the water, which the client said matters"))
        elif feats["lake_access"]:
            pts.append((2 * w, "Walk to lake access (not waterfront)"))
        elif w >= 2:
            pts.append((-14, "Not on the water, and the client said that is a must"))
    if signals.has("prefer_views") and feats["views"] and "views" not in wow:
        pts.append((4, "Has views, which the client liked before"))
    if signals.has("prefer_privacy"):
        if feats["privacy"]:
            pts.append((4, "Room from the neighbors"))
        elif feats["small_lot"]:
            pts.append((-5, "Small lot; client has complained about close neighbors"))
    if signals.has("prefer_near_activities"):
        if feats["near_activities"]:
            pts.append((4, "Things to do nearby"))
        elif feats["privacy"] and not feats["near_activities"]:
            pts.append((-3, "Remote; client found a past deal too far from things to do"))
    if signals.has("prefer_cabin_feel"):
        if feats["cabin_feel"]:
            pts.append((5, "Real log-cabin interior"))
        if feats["not_true_cabin"]:
            pts.append((-6, "Analyst notes it isn't a true cabin; client wants a cabin feel"))
    if signals.has("avoid_generic_cabin") and feats["cabin_feel"]:
        pts.append((-6, "Classic log cabin; client said these all look the same"))
    ski = signals.strength("prefer_ski")
    if ski:
        if feats["ski"]:
            pts.append((7 * ski, "Ten minutes to ski lifts"))
        else:
            pts.append((-10 * ski, "No ski access; skiing is what the client wants most"))
    if signals.has("prefer_newer") and feats["newer"]:
        pts.append((4, "Newer build"))
    reno_no = signals.strength("avoid_heavy_renovation") or (1.0 if client.get("renovation_appetite") == "light" else 0.0)
    if reno_no and feats["heavy_renovation"]:
        pts.append((-9 * reno_no, f"Big setup plan ({money(nums.setup_cost)}); client wants little renovation"))
    if (signals.has("ok_heavy_renovation") or client.get("renovation_appetite") == "heavy") and feats["heavy_renovation"]:
        pts.append((3, "Value-add renovation the client is happy to take on"))
    if client.get("wants_turnkey"):
        if feats["turnkey"]:
            pts.append((5, "Turnkey"))
        elif not feats["light_setup"]:
            pts.append((-6, "Not turnkey"))
    if signals.has("prefer_value"):
        per_bed = float(deal["purchase_price"]) / max(deal_feats["beds"] or 1, 1)
        median = deal_feats["median_price_per_bed"]
        if per_bed < median * 0.9:
            pts.append((4, f"Good price for the size ({money(per_bed)} per bedroom)"))
        elif per_bed > median * 1.15:
            pts.append((-4, f"Pricey for the size ({money(per_bed)} per bedroom); client flagged this before"))
    if signals.has("prefer_big_lot"):
        if feats["big_lot"]:
            pts.append((3, "Bigger lot with room to add amenities"))
        elif feats["small_lot"]:
            pts.append((-3, "Small yard; client wants room to add things"))
    if signals.has("prefer_lower_cash") and nums.cash_needed < limits["limit"] * 0.85:
        pts.append((3, "Leaves cash to spare"))
    if signals.has("avoid_party_markets") and feats["party_market"]:
        pts.append((-20, f"{mname} draws party and group trips; client wants to avoid that"))
    if signals.has("prefer_family_markets") and feats["family_market"]:
        pts.append((4, "Families are the typical guests here"))
    if limits["comfort"] and nums.cash_needed > limits["comfort"]:
        pts.append((-5, f"Above the client's stated range (up to {money(limits['comfort'])})"))

    # Learn from feedback on other deals
    if liked:
        same_market = [f for f in liked if f["_market_id"] == market_id and f["deal_id"] != deal["id"]]
        if same_market:
            pts.append((5, f"Client liked {', '.join(f['deal_id'] for f in same_market[:2])} in {mname}"))
        shared = {k for f in liked if f["deal_id"] != deal["id"] for k in ("waterfront", "views", "ski", "cabin_feel", "newer") if f["_feats"].get(k) and feats.get(k)}
        if shared:
            pts.append((min(2 * len(shared), 5), "Shares features with deals the client liked: " + ", ".join(sorted(shared)).replace("_", " ")))
    location_misses = [f for f in disliked if f["_market_id"] == market_id and f["deal_id"] != deal["id"] and "location" in (f.get("comment") or "").lower()]
    if location_misses:
        pts.append((-4, f"Client called the location weak on {location_misses[0]['deal_id']} in {mname}"))
    return [p for p in pts if p[1]]


def _percentiles(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    ordered = sorted(values.values())
    n = len(ordered)
    return {k: (sum(1 for x in ordered if x < v) + 0.5 * (ordered.count(v) - 1)) / max(n - 1, 1)
            for k, v in values.items()}


def _days_until(text: str, today: date) -> int | None:
    try:
        d = datetime.strptime(f"{text} {today.year}", "%B %d %Y").date()
    except ValueError:
        return None
    return (d - today).days


def recommend(client_id: str, snap: dict, signals: ClientSignals | None = None, today: date | None = None) -> dict:
    today = today or date.today()
    client = next(c for c in snap["clients"] if c["id"] == client_id)
    markets = {m["id"]: m for m in snap["markets"]}
    town_index = build_town_index(snap["markets"])
    feedback = [f for f in snap["feedback"] if f["client_id"] == client_id]
    calls = [c for c in snap["call_summaries"] if c["client_id"] == client_id]
    if signals is None:
        signals = extract_rules(client, calls, feedback)

    pref_ids, pref_unmatched = resolve_market_phrases(client.get("market_preferences") or [], snap["markets"])
    if any((p or "").lower() == "all" for p in client.get("market_preferences") or []):
        pref_ids = []  # "All" means open to anywhere, not a preference
    avoid_ids, avoid_unmatched = resolve_market_phrases(client.get("avoid_markets") or [], snap["markets"])
    limits = budget_limits(client, signals)
    latest = latest_feedback_by_deal(feedback)

    deal_info = {}
    beds_all = []
    for d in snap["deals"]:
        nums = finance.deal_numbers(d, client)
        mid = market_for_deal(d, town_index)
        beds, bed_note = finance.effective_bedrooms(d)
        feats = deal_features(d, markets.get(mid), nums.setup_cost)
        deal_info[d["id"]] = {"deal": d, "nums": nums, "market_id": mid, "beds": beds, "bed_note": bed_note, "feats": feats}
        if beds:
            beds_all.append(float(d["purchase_price"]) / beds)
    beds_all.sort()
    median_ppb = beds_all[len(beds_all) // 2] if beds_all else 1.0

    def fb_view(f):
        info = deal_info.get(f["deal_id"], {})
        return {**f, "_market_id": info.get("market_id"), "_feats": info.get("feats", {})}

    liked = [fb_view(f) for f in latest.values() if f["reaction"] == "up"]
    disliked = [fb_view(f) for f in latest.values() if f["reaction"] == "down"
                and not signals.for_deal("timing_pass", f["deal_id"])]

    excluded, eligible = [], []
    for did, info in deal_info.items():
        d, nums = info["deal"], info["nums"]
        breaks = hard_rule_breaks(client, d, nums, info["market_id"], avoid_ids, limits, info["beds"])
        f = latest.get(did)
        if f and f["reaction"] == "down" and not signals.for_deal("unsure", did):
            if signals.for_deal("timing_pass", did):
                breaks.append({"rule": "client_passed", "detail": f"Passed only because of timing ({f['created_at']}); worth re-sending later."})
            else:
                said = f": \"{f['comment']}\"" if f.get("comment") else ""
                breaks.append({"rule": "client_passed", "detail": f"Client gave a thumbs down on {f['created_at']}{said}"})
        if breaks:
            excluded.append({"deal_id": did, "market": markets.get(info["market_id"], {}).get("name"),
                             "city": d["city"], "state": d["state"], "numbers": nums.as_dict(), "rules": breaks})
        else:
            eligible.append(did)

    focus = client.get("main_focus") or "cash_flow"
    metric = {did: focus_metric(focus, deal_info[did]["deal"], deal_info[did]["nums"],
                                markets.get(deal_info[did]["market_id"]), deal_info[did]["feats"], signals)
              for did in eligible}
    pctl = _percentiles(metric)

    ranked = []
    for did in eligible:
        info = deal_info[did]
        d, nums, feats = info["deal"], info["nums"], info["feats"]
        market = markets.get(info["market_id"])
        fits = fit_points(client, d, nums, market, info["market_id"], feats, signals, pref_ids, liked, disliked,
                          {"beds": info["beds"], "median_price_per_bed": median_ppb}, limits)
        f = latest.get(did)
        if f and f["reaction"] == "down":  # unsure thumbs down: keep, but lower and flag
            fits.append((-8, "Client was unsure about this one; follow up before re-sending"))
        focus_pts = 35 * pctl.get(did, 0.5)
        fit_total = sum(p for p, _ in fits)
        raw = 28 + focus_pts + fit_total
        score = max(0, min(100, round(raw)))
        pros = sorted([x for x in fits if x[0] > 0], key=lambda x: -x[0])
        cons = sorted([x for x in fits if x[0] < 0], key=lambda x: x[0])
        lead = focus_reason(focus, d, nums, market, feats)
        explanation = lead + "."
        if pros:
            explanation += " " + "; ".join(r for _, r in pros[:2]) + "."
        if cons:
            explanation += " Watch out: " + cons[0][1][0].lower() + cons[0][1][1:] + "."
        ranked.append({
            "deal_id": did,
            "score": score,
            "address": d.get("address"), "city": d["city"], "state": d["state"],
            "market": market["name"] if market else None,
            "setting": feats["setting"],
            "price": d["purchase_price"],
            "bedrooms": info["beds"], "baths": d.get("baths"),
            "bedrooms_note": info["bed_note"],
            "data_flags": data_checks(d, market, nums.setup_cost),
            "numbers": nums.as_dict(),
            "est_year1_tax_savings": d.get("est_year1_tax_savings"),
            "highlights": d.get("highlights") or [],
            "analyst_notes": d.get("analyst_notes"),
            "explanation": explanation,
            "reasons": [{"points": round(p, 1), "text": r} for p, r in sorted(fits, key=lambda x: -abs(x[0]))],
            "focus_percentile": round(pctl.get(did, 0.5), 2),
            "client_reaction": f["reaction"] if f else None,
            "property_key": property_key(d),
            "_raw": raw,
        })
    ranked.sort(key=lambda r: (-r["_raw"], -r["numbers"]["coc"]["mid"]))  # raw score breaks ties at 100
    for r in ranked:
        r.pop("_raw")

    # Same house, different plans: show the best plan, attach the others
    seen: dict[str, dict] = {}
    grouped = []
    all_by_key: dict[str, list[str]] = {}
    for did, info in deal_info.items():
        all_by_key.setdefault(property_key(info["deal"]), []).append(did)
    for r in ranked:
        key = r.pop("property_key")
        r["other_plans"] = [x for x in all_by_key[key] if x != r["deal_id"]]
        if key in seen:
            seen[key].setdefault("alternatives", []).append({"deal_id": r["deal_id"], "score": r["score"],
                                                           "cash_needed": r["numbers"]["cash_needed"],
                                                           "coc": r["numbers"]["coc"]})
            continue
        seen[key] = r
        grouped.append(r)
    for i, r in enumerate(grouped, 1):
        r["rank"] = i

    # Notes for the rep
    notes = list(limits["notes"])
    for phrase in pref_unmatched:
        notes.append(f"Preference \"{phrase}\" is not a market we have deals in; treated as a soft preference.")
    for phrase in avoid_unmatched:
        notes.append(f"Avoid list mentions \"{phrase}\", which is not one of our markets, so it removes nothing.")
    cohost_text = " ".join([client.get("notes") or ""] + [c["summary"] for c in snap["call_summaries"] if c["client_id"] == client_id]).lower()
    if not client.get("cohost_fee_pct") and re.search(r"co-?host|property manager", cohost_text):
        notes.append("Profile has a 0% co-host fee, but the client's notes or calls mention using a co-host or manager; "
                      "cash flow and CoC may be too high. Confirm the fee.")
    for s in signals.of("deadline"):
        days = _days_until(str(s.value), today)
        when = f" ({days} days left)" if days is not None else ""
        notes.append(f"Deadline: {s.value}{when}. From {s.source}: \"{s.quote}\"")
    if pref_ids and not any(deal_info[d]["market_id"] in pref_ids for d in eligible):
        names = ", ".join(markets[m]["name"] for m in pref_ids)
        notes.append(f"No deal in the client's preferred markets ({names}) passes their hard rules right now, "
                     "so the list falls back to the best fits elsewhere. See the market suggestions.")
    # Deals the client liked that no longer pass a hard rule at their financing
    for f in liked:
        ex = next((e for e in excluded if e["deal_id"] == f["deal_id"]), None)
        if ex:
            why = "; ".join(b["detail"].rstrip(".") for b in ex["rules"]) + "."
            notes.append(f"Client liked {f['deal_id']}, but it fails a hard rule for them: {why}")
    if signals.strength("prefer_waterfront") >= 2 and not any(deal_info[d]["feats"]["waterfront"] for d in eligible):
        notes.append("Client says being on the water is a must, but no waterfront deal passes their hard rules right now; "
                     "source more waterfront deals or discuss budget and returns with them.")
    action_items = []
    for s in signals.items:
        if s.kind == "question":
            action_items.append(f"Answer the client's question on {s.deal_id}: \"{s.quote}\"")
        elif s.kind == "unsure":
            action_items.append(f"Client was unsure about {s.deal_id} (\"{s.quote}\"); a quick call could settle it.")
        elif s.kind == "timing_pass":
            action_items.append(f"{s.deal_id} was passed on only for timing; re-send when the client is ready.")

    return {
        "client_id": client_id,
        "focus": focus,
        "focus_label": FOCUS_LABEL.get(focus, focus),
        "limits": {"cash_limit": round(limits["limit"]), "comfort_max": limits["comfort"],
                   "min_bedrooms": client.get("min_bedrooms")},
        "preferred_markets": [markets[m]["name"] for m in pref_ids],
        "recommendations": grouped,
        "excluded": sorted(excluded, key=lambda e: e["deal_id"]),
        "signals": [s.as_dict() for s in signals.items],
        "market_suggestions": suggest_markets(client, snap["markets"], signals, deal_info, eligible, pref_ids, avoid_ids),
        "notes": notes,
        "action_items": action_items,
        "counts": {"recommended": len(grouped), "excluded": len(excluded), "total_deals": len(deal_info)},
    }

"""Part B: "where should I buy?" for clients who know the feel they want
(beach, mountains, a lake) more than a city.

Each market gets a fit score from the client's setting ranking, what they
said on calls, who usually visits that market, and whether we actually have
deals there that pass the client's hard rules.
"""

from __future__ import annotations


def suggest_markets(client: dict, markets: list[dict], signals, deal_info: dict, eligible: list[str],
                    pref_ids: list[str], avoid_ids: list[str], top: int = 3) -> list[dict]:
    rank = client.get("setting_rank") or {}
    spoken = signals.markets("prefer_market")
    drive = signals.markets("drive_markets")
    not_interested = signals.markets("avoid_market")
    avoid_settings = {s.value for s in signals.of("avoid_setting")}
    recent_settings = {s.value for s in signals.of("prefer_setting")}
    focus = client.get("main_focus")
    out = []
    for m in markets:
        if m["id"] in avoid_ids:
            continue
        reasons, score = [], 0.0
        r = rank.get(m["setting"])
        if r == 1:
            score += 3
            reasons.append("matches their favorite kind of trip")
        elif r == 3:
            score -= 3
        if m["setting"] in avoid_settings:
            score -= 6
        if m["setting"] in recent_settings and r != 1:
            score += 2
            reasons.append("fits the kind of place they mentioned lately")
        if m["id"] in pref_ids:
            score += 3
            reasons.append("on their stated list")
        if m["id"] in spoken:
            score += 2 * spoken[m["id"]]
            reasons.append("they brought it up on a call")
        if m["id"] in not_interested:
            score -= 5
        if m["id"] in drive:
            score += 2
            reasons.append("an easy drive from home")
        traveler = (m.get("typical_traveler") or "").lower()
        if signals.has("avoid_party_markets") and any(w in traveler for w in ("bachelor", "party", "spring-break")):
            score -= 8
        if signals.has("prefer_family_markets") and "famil" in traveler:
            score += 2
            reasons.append("guests are mostly families")
        if signals.has("prefer_ski") and "ski" in traveler:
            score += 3
            reasons.append("a ski destination")
        if focus == "appreciation" and (m.get("annual_appreciation") or 0) >= 0.05:
            score += 2
            reasons.append(f"{m['annual_appreciation'] * 100:.1f}% expected yearly price growth")
        here = [d for d in eligible if deal_info[d]["market_id"] == m["id"]]
        waterfront_here = [d for d in here if deal_info[d]["feats"]["waterfront"]]
        if signals.strength("prefer_waterfront") and waterfront_here:
            score += 2
            reasons.append("has waterfront deals that fit")
        if here:
            best = max(here, key=lambda d: deal_info[d]["nums"].coc["mid"])
            best_coc = deal_info[best]["nums"].coc["mid"]
            score += 1 + min(len(here), 4) * 0.5
            reasons.append(f"{len(here)} deal{'s' if len(here) != 1 else ''} that fit today (best {best_coc * 100:.1f}% CoC, {best})")
        else:
            score -= 2
            reasons.append("no deals that fit right now")
        out.append({"market_id": m["id"], "market": m["name"], "state": m["state"], "setting": m["setting"],
                    "typical_traveler": m.get("typical_traveler"), "score": round(score, 1),
                    "fitting_deals": here, "reasons": reasons})
    out.sort(key=lambda x: -x["score"])
    return out[:top]

"""Hard rules, messy-data handling, signals and feedback, on the real seed data."""

from app.engine import finance
from app.engine.normalize import build_town_index, market_for_deal, resolve_market_phrases
from app.engine.recommend import recommend
from conftest import TODAY


def rec(snap, cid):
    return recommend(cid, snap, today=TODAY)


def excluded_rules(result, deal_id):
    e = next((e for e in result["excluded"] if e["deal_id"] == deal_id), None)
    return {b["rule"] for b in e["rules"]} if e else set()


def ranked_ids(result):
    ids = []
    for r in result["recommendations"]:
        ids.append(r["deal_id"])
        ids += [a["deal_id"] for a in r.get("alternatives", [])]
    return ids


def test_no_recommended_deal_breaks_a_hard_rule(snap):
    deals = {d["id"]: d for d in snap["deals"]}
    town_index = build_town_index(snap["markets"])
    for client in snap["clients"]:
        result = rec(snap, client["id"])
        avoid, _ = resolve_market_phrases(client["avoid_markets"], snap["markets"])
        limit = result["limits"]["cash_limit"]
        for did in ranked_ids(result):
            d = deals[did]
            n = finance.deal_numbers(d, client)
            assert n.cash_needed <= limit + 1, (client["id"], did)
            assert market_for_deal(d, town_index) not in avoid
            assert finance.effective_bedrooms(d)[0] >= client["min_bedrooms"]
            if client["main_focus"] == "lifestyle":
                assert n.cash_flow["low"] >= 0
            else:
                assert n.coc["low"] >= 0.03
        # every deal is either recommended or excluded with a reason
        assert len(ranked_ids(result)) + len(result["excluded"]) == len(snap["deals"])
        assert all(e["rules"] for e in result["excluded"])


def test_flexible_budget_allows_10_percent_over_but_strict_does_not(snap):
    flexible = next(c for c in snap["clients"] if c["id"] == "C-05")  # $275K flexible
    strict = next(c for c in snap["clients"] if c["id"] == "C-07")  # $250K strict
    assert rec(snap, "C-05")["limits"]["cash_limit"] == round(275000 * 1.10)
    assert rec(snap, "C-07")["limits"]["cash_limit"] == 250000
    assert flexible and strict


def test_cash_cap_from_a_call_overrides_the_profile_budget(snap):
    # C-01: $300K flexible (=$330K) but on the 2026-10-15 call she capped cash at about $320K
    result = rec(snap, "C-01")
    assert result["limits"]["cash_limit"] == 320000
    assert any("320K" in n for n in result["notes"])


def test_avoided_market_and_bedroom_rules(snap):
    c03 = rec(snap, "C-03")  # avoids Blue Ridge and Shenandoah
    assert "avoided_market" in excluded_rules(c03, "D-117")  # Blue Ridge, GA
    assert "avoided_market" in excluded_rules(c03, "D-123")  # Front Royal, Shenandoah
    c06 = rec(snap, "C-06")  # needs 5+ bedrooms
    assert "too_few_bedrooms" in excluded_rules(c06, "D-101")  # 4 bedrooms


def test_lifestyle_client_only_needs_break_even(snap):
    result = rec(snap, "C-07")
    for e in result["excluded"]:
        for b in e["rules"]:
            if b["rule"] == "does_not_pencil":
                assert "break-even" in b["detail"]


def test_messy_town_names_map_to_markets(snap):
    idx = build_town_index(snap["markets"])
    assert market_for_deal({"city": "St. Augustine", "state": "FL"}, idx) == "M-11"
    assert market_for_deal({"city": "Mc Gaheysville", "state": "VA"}, idx) == "M-04"
    assert market_for_deal({"city": "Lake Harmony", "state": "PA"}, idx) == "M-01"


def test_free_text_market_preferences(snap):
    ids, unmatched = resolve_market_phrases(["Upstate NY", "Florida", "Charlotte"], snap["markets"])
    assert {"M-05", "M-06", "M-08", "M-09", "M-10", "M-11"} <= set(ids)
    assert unmatched == ["Charlotte"]
    all_ids, _ = resolve_market_phrases(["All"], snap["markets"])
    assert len(all_ids) == len(snap["markets"])


def test_same_house_two_plans_is_one_card(snap):
    # D-116 (full plan) and D-126 (light plan) are the same house. C-05 passes on neither.
    result = rec(snap, "C-05")
    cards = [r for r in result["recommendations"] if r["deal_id"] in ("D-116", "D-126")]
    assert len(cards) == 1
    assert cards[0]["other_plans"]


def test_thumbs_down_removes_deal_but_latest_reaction_wins(snap):
    c01 = rec(snap, "C-01")
    assert "client_passed" in excluded_rules(c01, "D-116")
    # C-15: thumbs down on D-101, then a thumbs up after a second look
    c15 = rec(snap, "C-15")
    assert "client_passed" not in excluded_rules(c15, "D-101")


def test_timing_pass_and_unsure_comments_are_handled_differently(snap):
    c02 = rec(snap, "C-02")  # "Great house... just bad timing"
    detail = next(e for e in c02["excluded"] if e["deal_id"] == "D-145")["rules"]
    assert any("timing" in b["detail"] for b in detail)
    c11 = rec(snap, "C-11")  # "Hmm. Maybe? Not sure." on D-112 is kept, flagged for follow-up
    assert "client_passed" not in excluded_rules(c11, "D-112")
    assert any("D-112" in a for a in c11["action_items"])


def test_party_averse_family_client_gets_no_party_markets_on_top(snap):
    result = rec(snap, "C-09")
    top5 = [r["market"] for r in result["recommendations"][:5]]
    assert "Scottsdale" not in top5 and "Panama City Beach" not in top5


def test_ski_first_client_sees_ski_access_first(snap):
    result = rec(snap, "C-08")
    assert any("ski" in h.lower() for h in result["recommendations"][0]["highlights"])


def test_1031_deadline_is_flagged(snap):
    notes = rec(snap, "C-13")["notes"]
    assert any("December 20" in n and "22 days" in n for n in notes)


def test_every_recommendation_has_an_explanation(snap):
    for c in snap["clients"]:
        for r in rec(snap, c["id"])["recommendations"]:
            assert r["explanation"] and ("%" in r["explanation"] or "$" in r["explanation"])


def test_unsure_client_gets_market_suggestions(snap):
    result = rec(snap, "C-12")  # undecided: "mountains or a lake"
    sugg = result["market_suggestions"]
    assert len(sugg) == 3
    assert all(s["setting"] == "lake_mountain" for s in sugg)


def test_owning_a_house_somewhere_is_not_wanting_another_there(snap):
    calls = [x for x in snap["call_summaries"] if x["client_id"] == "C-15"]
    c = next(c for c in snap["clients"] if c["id"] == "C-15")
    from app.engine.signals import extract_rules
    sig = extract_rules(c, calls, [])
    assert not any("Owns one STR" in s.quote for s in sig.of("prefer_market"))


def test_rep_sees_data_problems_on_the_deal(snap):
    res = rec(snap, "C-11")
    d117 = next(r for r in res["recommendations"] if r["deal_id"] == "D-117")
    assert any("above the comps" in f for f in d117["data_flags"])


def test_zero_cohost_fee_with_a_cohost_in_the_notes_is_flagged(snap):
    assert any("0% co-host" in n for n in rec(snap, "C-07")["notes"])
    assert not any("0% co-host" in n for n in rec(snap, "C-01")["notes"])


def test_beach_house_is_not_penalized_for_not_being_a_log_cabin(snap):
    d130 = next(r for r in rec(snap, "C-06")["recommendations"] if r["deal_id"] == "D-130")
    assert not any("cabin" in x["text"] for x in d130["reasons"])


def test_this_tax_year_becomes_a_year_end_deadline(snap):
    assert any("December 31" in n for n in rec(snap, "C-02")["notes"])

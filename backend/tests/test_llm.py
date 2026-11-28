"""LLM reader: output is validated, saved, and the app falls back to rules on any error."""

import json

import pytest

from app import insights
from app.engine import llm
from app.engine.signals import extract_rules


@pytest.fixture
def client05(snap):
    c = next(c for c in snap["clients"] if c["id"] == "C-05")
    calls = [x for x in snap["call_summaries"] if x["client_id"] == "C-05"]
    fb = [x for x in snap["feedback"] if x["client_id"] == "C-05"]
    return c, calls, fb


def test_only_real_quotes_known_kinds_and_markets_survive(snap, client05):
    c, calls, fb = client05
    sources = llm.client_sources(c, calls, fb)
    call = next(s for s in sources if "lake houses" in s["text"])
    text = json.dumps({"signals": [
        {"kind": "prefer_setting", "source_id": call["id"], "quote": "drawn to lake houses", "value": "lake_mountain", "strength": 1},
        {"kind": "prefer_market", "source_id": call["id"], "quote": "the Smokies still feels like home", "value": ["M-02", "M-99"]},
        {"kind": "prefer_views", "source_id": call["id"], "quote": "loves sunsets over the ocean"},  # invented quote
        {"kind": "make_coffee", "source_id": call["id"], "quote": "drawn to lake houses"},  # unknown kind
        {"kind": "cash_cap", "source_id": call["id"], "quote": "drawn to lake houses", "value": "lots"},  # bad value
    ]})
    out = llm.parse_and_validate(text, sources, snap["markets"], "test")
    assert [(s.kind, s.value) for s in out] == [("prefer_setting", "lake_mountain"), ("prefer_market", ["M-02"])]


def test_garbage_output_gives_no_signals(snap, client05):
    c, calls, fb = client05
    assert llm.parse_and_validate("sorry, I can't", llm.client_sources(c, calls, fb), snap["markets"], "t") == []


def test_merge_keeps_rules_and_adds_only_new_findings(snap, client05):
    c, calls, fb = client05
    rules = extract_rules(c, calls, fb)
    dup = rules.items[0]
    new = llm.Signal("prefer_views", "call 2026-08-21", "x", None, 1.0, None, "llm")
    merged = llm.merge(rules, [dup, new])
    assert len(merged.items) == len(rules.items) + 1


def test_provider_is_picked_from_env(monkeypatch):
    for k in ("LLM_PROVIDER", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    assert llm.config_from_env() is None
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    assert llm.config_from_env().provider == "gemini"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    assert llm.config_from_env().provider == "anthropic"  # paid key preferred when both are set
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    assert llm.config_from_env().provider == "gemini"
    monkeypatch.setenv("LLM_PROVIDER", "off")
    assert llm.config_from_env() is None


def test_llm_runs_once_then_uses_saved_result_and_survives_errors(monkeypatch, repo, snap):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    calls = {"n": 0}

    def fake_call(cfg, system, user):
        calls["n"] += 1
        return '{"signals": [{"kind": "prefer_views", "source_id": "C1", "quote": "Wants the Smokies", "strength": 1}]}', 900, 120

    monkeypatch.setattr(llm, "call_llm", fake_call)
    client = next(c for c in snap["clients"] if c["id"] == "C-05")
    s1, st1 = insights.signals_for(client, snap, repo, live=True)
    s2, st2 = insights.signals_for(client, snap, repo, live=True)
    assert (st1["status"], st2["status"], calls["n"]) == ("live", "cached", 1)
    assert any(s.extractor.startswith("gemini") for s in s2.items)

    def broken(cfg, system, user):
        raise TimeoutError("api down")

    monkeypatch.setattr(llm, "call_llm", broken)
    other = next(c for c in snap["clients"] if c["id"] == "C-08")
    s3, st3 = insights.signals_for(other, snap, repo, live=True)
    assert st3["status"] == "error" and s3.items  # rules still there


def test_list_page_never_calls_the_llm(monkeypatch, repo, snap):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "call_llm", lambda *a: (_ for _ in ()).throw(AssertionError("live call")))
    client = snap["clients"][0]
    _, st = insights.signals_for(client, snap, repo, live=False)
    assert st["status"] == "not_run"


def test_budget_mention_is_not_accepted_as_cash_cap(snap, client05):
    c, calls, fb = client05
    sources = llm.client_sources(c, calls, fb)
    onboarding = next(s for s in sources if "Budget around" in s["text"])
    text = json.dumps({"signals": [{"kind": "cash_cap", "source_id": onboarding["id"],
                                    "quote": "Budget around $275K", "value": 275000}]})
    assert llm.parse_and_validate(text, sources, snap["markets"], "t") == []


def test_llm_cannot_add_markets_the_text_never_names(snap):
    """Real Gemini output: it called Blue Ridge GA and four Florida markets 'a drive from northern NJ'."""
    c = next(c for c in snap["clients"] if c["id"] == "C-01")
    calls = [x for x in snap["call_summaries"] if x["client_id"] == "C-01"]
    sources = llm.client_sources(c, calls, [])
    call = next(s for s in sources if "northern NJ" in s["text"])
    text = json.dumps({"signals": [
        {"kind": "drive_markets", "source_id": call["id"], "quote": "Wants a drive-to place from northern NJ",
         "value": ["M-01", "M-03", "M-08", "M-09", "M-10", "M-11"]},
        {"kind": "prefer_market", "source_id": call["id"], "quote": "ideally the Poconos", "value": ["M-01", "M-02"]},
    ]})
    out = llm.parse_and_validate(text, sources, snap["markets"], "test")
    assert [(s.kind, s.value) for s in out] == [("drive_markets", ["M-01"]), ("prefer_market", ["M-01"])]
    # the same check runs on signals saved before this fix
    assert llm.recheck([s for s in out], snap["markets"])[0].value == ["M-01"]


def test_a_region_is_not_the_whole_state(snap):
    named = llm.markets_named("Wants a second on the water, Florida panhandle or Gulf coast.", snap["markets"])
    assert "M-11" not in named  # Saint Augustine is on the Atlantic side
    assert {"M-08", "M-09", "M-10"} <= named

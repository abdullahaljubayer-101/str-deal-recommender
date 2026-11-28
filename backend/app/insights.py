"""Signals for a client: rules always, plus saved or fresh LLM signals when a key is set."""

from __future__ import annotations

from .engine import llm
from .engine.signals import ClientSignals, Signal, extract_rules


def signals_for(client: dict, snap: dict, repo, live: bool) -> tuple[ClientSignals, dict]:
    calls = [c for c in snap["call_summaries"] if c["client_id"] == client["id"]]
    feedback = [f for f in snap["feedback"] if f["client_id"] == client["id"]]
    rules = extract_rules(client, calls, feedback)
    cfg = llm.config_from_env()
    if cfg is None:
        return rules, {"status": "off", "message": "Rules only (no LLM key set)."}

    sources = llm.client_sources(client, calls, feedback)
    key = llm.input_hash(sources, cfg)
    status = {"provider": cfg.provider, "model": cfg.model}
    saved = repo.get_llm(client["id"], key)
    if saved:
        found = llm.recheck([Signal(**s) for s in saved["payload"]], snap["markets"])
        status.update(status="cached", input_tokens=saved["input_tokens"], output_tokens=saved["output_tokens"],
                      cost_usd=round(llm.cost_usd(cfg, saved["input_tokens"], saved["output_tokens"]), 6))
    elif not live:
        return rules, {**status, "status": "not_run", "message": "LLM not run yet for this client; showing rules only."}
    else:
        try:
            system, user = llm.build_prompt(client, sources, snap["markets"])
            text, t_in, t_out = llm.call_llm(cfg, system, user)
            found = llm.parse_and_validate(text, sources, snap["markets"], f"{cfg.provider}:{cfg.model}")
            repo.put_llm(client["id"], key, cfg.provider, cfg.model,
                         [s.__dict__ for s in found], t_in, t_out)
            status.update(status="live", input_tokens=t_in, output_tokens=t_out,
                          cost_usd=round(llm.cost_usd(cfg, t_in, t_out), 6))
        except Exception as exc:  # any API problem: fall back to rules, never break the page
            return rules, {**status, "status": "error", "message": f"LLM unavailable ({type(exc).__name__}); using rules only."}
    merged = llm.merge(rules, found)
    status["llm_signals"] = len(found)
    status["added_by_llm"] = len(merged.items) - len(rules.items)
    return merged, status

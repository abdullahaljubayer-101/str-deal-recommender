"""Run the LLM reader once for every client and save the results.

    docker compose run --rm api python -m app.llm_warm

Prints what each client cost, so the README can quote a real cost per client.
After this, the app only calls the LLM again when a client's text changes
(for example a new comment), so the demo does not depend on the API.
"""

from __future__ import annotations

import os

from .engine import llm
from .insights import signals_for
from .main import get_repo


def main() -> None:
    cfg = llm.config_from_env()
    if cfg is None:
        print("No LLM key set. Add GEMINI_API_KEY, ANTHROPIC_API_KEY or OPENAI_API_KEY to .env first.")
        return
    repo = get_repo()
    snap = repo.snapshot()
    total_in = total_out = runs = 0
    print(f"Provider: {cfg.provider}  Model: {cfg.model}  (prices per 1M tokens: in ${cfg.price_in}, out ${cfg.price_out})")
    for c in snap["clients"]:
        _, st = signals_for(c, snap, repo, live=True)
        t_in, t_out = st.get("input_tokens", 0), st.get("output_tokens", 0)
        if st.get("status") in ("live", "cached"):
            runs += 1
            total_in += t_in
            total_out += t_out
        print(f"{c['id']:5} {st.get('status'):7} in={t_in:5} out={t_out:5} llm_signals={st.get('llm_signals', 0):2} "
              f"added={st.get('added_by_llm', 0):2} {st.get('message', '')}")
        if cfg.provider == "gemini" and st.get("status") == "live":
            import time
            time.sleep(float(os.getenv("LLM_PAUSE_SECONDS", "4")))  # stay under free-tier per-minute limits
    if runs:
        cost = llm.cost_usd(cfg, total_in, total_out)
        print(f"\nClients: {runs}  tokens in={total_in} out={total_out}  "
              f"avg per client: {total_in // runs} in / {total_out // runs} out  "
              f"cost total ${cost:.4f}, per client ${cost / runs:.5f}")
        for name, (_, model, p_in, p_out) in llm.PROVIDERS.items():
            est = (total_in / 1e6 * p_in + total_out / 1e6 * p_out) / runs
            print(f"  same tokens on {name} ({model}): ~${est:.5f} per client")


if __name__ == "__main__":
    main()

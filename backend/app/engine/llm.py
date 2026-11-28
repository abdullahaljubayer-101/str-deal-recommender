"""Optional LLM reader for Part B.

The LLM reads the same text as the rule-based reader (onboarding notes, call
summaries, deal comments) and returns signals from the SAME fixed vocabulary.
Its output is checked before use:
  - the signal kind must be in the vocabulary,
  - the quote must really appear in the source text (no invented quotes),
  - values are checked (known market ids, sane amounts).
Results are saved per client and only re-run when that client's text changes,
so a demo never depends on a live API call. If the API fails, the rules alone
are used and the page says so.

Providers (plain HTTPS, no SDKs): Gemini (free tier), Claude, OpenAI.
Pick one with LLM_PROVIDER, or it is chosen from whichever key is set.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass

import httpx

from .normalize import REGION_ALIASES, STATE_NAMES
from .signals import DEAL_SPECIFIC, DRIVE_ORIGINS, SIGNAL_LABELS, ClientSignals, Signal, _markets_in

PROVIDERS = {
    # provider: (key env var, default model, USD per 1M input tokens, USD per 1M output tokens)
    "gemini": ("GEMINI_API_KEY", "gemini-3.1-flash-lite", 0.0, 0.0),  # free tier
    "anthropic": ("ANTHROPIC_API_KEY", "claude-haiku-5-5", 0.10, 0.50),
    "openai": ("OPENAI_API_KEY", "gpt-5.4-nano", 0.20, 1.25),
}
PROMPT_VERSION = "v2"
TIMEOUT = 60.0
CAP_WORDS = re.compile(r"\b(under|below|keep|cap|max|maximum|no more than|at most|limit)\b", re.I)

VALUE_HELP = {
    "cash_cap": "integer dollars, e.g. 320000",
    "prefer_market": "list of market ids", "avoid_market": "list of market ids", "drive_markets": "list of market ids",
    "prefer_setting": "one of lake_mountain, beach_coastal, urban_hybrid",
    "avoid_setting": "one of lake_mountain, beach_coastal, urban_hybrid",
    "deadline": "date text like 'December 20'",
}


@dataclass
class LLMConfig:
    provider: str
    model: str
    api_key: str
    price_in: float
    price_out: float


def config_from_env() -> LLMConfig | None:
    wanted = (os.getenv("LLM_PROVIDER") or "").strip().lower()
    order = [wanted] if wanted in PROVIDERS else ["anthropic", "openai", "gemini"]
    if wanted in ("off", "none", "rules"):
        return None
    for name in order:
        key_env, model, p_in, p_out = PROVIDERS[name]
        key = os.getenv(key_env, "").strip()
        if key and not key.lower().startswith("your-"):
            return LLMConfig(name, os.getenv("LLM_MODEL") or model, key,
                             float(os.getenv("LLM_PRICE_IN", p_in)), float(os.getenv("LLM_PRICE_OUT", p_out)))
    return None


def client_sources(client: dict, calls: list[dict], feedback: list[dict]) -> list[dict]:
    """Every piece of client text, with an id the LLM must cite."""
    out = []
    if client.get("notes"):
        out.append({"id": "N1", "source": "onboarding notes", "text": client["notes"], "deal_id": None, "reaction": None})
    for i, c in enumerate(sorted(calls, key=lambda c: c["call_date"]), 1):
        out.append({"id": f"C{i}", "source": f"call {c['call_date']}", "text": c["summary"], "deal_id": None, "reaction": None})
    for i, f in enumerate(feedback, 1):
        if f.get("comment"):
            word = "thumbs up" if f["reaction"] == "up" else "thumbs down"
            out.append({"id": f"F{i}", "source": f"{word} on {f['deal_id']}", "text": f["comment"],
                        "deal_id": f["deal_id"], "reaction": f["reaction"]})
    return out


def input_hash(sources: list[dict], cfg: LLMConfig) -> str:
    raw = json.dumps([PROMPT_VERSION, cfg.provider, cfg.model, [(s["id"], s["text"], s["reaction"]) for s in sources]])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def build_prompt(client: dict, sources: list[dict], markets: list[dict]) -> tuple[str, str]:
    kinds = "\n".join(f"- {k}: {v}" + (f" (value: {VALUE_HELP[k]})" if k in VALUE_HELP else "")
                      for k, v in SIGNAL_LABELS.items())
    mk = "\n".join(f"- {m['id']}: {m['name']}, {m['state']} (towns: {', '.join(m['towns'])})" for m in markets)
    system = (
        "You read notes about a short-term rental investor and extract signals that help rank property deals. "
        "Only use the signal kinds listed. Only report what the text actually says; do not guess. "
        "Each signal must cite one source id and copy a short exact quote from that source. "
        "cash_cap is ONLY for an explicit ceiling on total cash (for example 'keep cash under $320K'); "
        "a plain budget, a range or money available is NOT a cash_cap, because the budget is already known. "
        "Use strength 2 only when the client says something is a must or the most important thing, "
        "0.5 when it is a backup or conditional, otherwise 1. Reply with JSON only."
    )
    lines = "\n".join(f"[{s['id']}] ({s['source']}) {s['text']}" for s in sources)
    user = (
        f"Signal kinds:\n{kinds}\n\nMarkets:\n{mk}\n\n"
        f"Client profile: main focus {client.get('main_focus')}, renovation appetite {client.get('renovation_appetite')}, "
        f"stated markets {client.get('market_preferences')}.\n\nSources:\n{lines}\n\n"
        'Return {"signals": [{"kind": "...", "source_id": "...", "quote": "...", "value": null, "strength": 1}]}'
    )
    return system, user


RETRY_WAITS = (5, 15)  # seconds before the 2nd and 3rd try


def _post(url: str, headers: dict, body: dict) -> dict:
    """POST with retries for rate limits (429), server errors (5xx) and timeouts."""
    for attempt in range(len(RETRY_WAITS) + 1):
        last = attempt == len(RETRY_WAITS)
        try:
            r = httpx.post(url, headers=headers, json=body, timeout=TIMEOUT)
        except (httpx.TimeoutException, httpx.TransportError):
            if last:
                raise
            time.sleep(RETRY_WAITS[attempt])
            continue
        if (r.status_code == 429 or r.status_code >= 500) and not last:
            time.sleep(RETRY_WAITS[attempt])
            continue
        r.raise_for_status()
        return r.json()
    return {}


def call_llm(cfg: LLMConfig, system: str, user: str) -> tuple[str, int, int]:
    """Returns (text, input_tokens, output_tokens)."""
    if cfg.provider == "gemini":
        data = _post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{cfg.model}:generateContent",
            {"x-goog-api-key": cfg.api_key},
            {"systemInstruction": {"parts": [{"text": system}]},
             "contents": [{"role": "user", "parts": [{"text": user}]}],
             "generationConfig": {"responseMimeType": "application/json", "temperature": 0}},
        )
        text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        usage = data.get("usageMetadata", {})
        return text, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0)
    if cfg.provider == "anthropic":
        data = _post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": cfg.api_key, "anthropic-version": "2023-06-01"},
            {"model": cfg.model, "max_tokens": 4000, "system": system,
             "messages": [{"role": "user", "content": user}]},
        )
        text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        usage = data.get("usage", {})
        return text, usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    data = _post(
        "https://api.openai.com/v1/chat/completions",
        {"Authorization": f"Bearer {cfg.api_key}"},
        {"model": cfg.model, "response_format": {"type": "json_object"},
         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
    )
    usage = data.get("usage", {})
    return data["choices"][0]["message"]["content"], usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").lower()).strip(" .\"'")


def _has(word: str, text: str) -> bool:
    return re.search(r"\b" + re.escape(word) + r"\b", text) is not None


def markets_named(text: str, markets: list[dict], drive: bool = False) -> set[str]:
    """Market ids the text actually names (market, town, region or state).

    With drive=True, also the markets within an easy drive of a home area the
    text names ("Lives in NJ" -> Poconos, Catskills). An LLM market signal may
    only use these ids, so it can't add a market the client never mentioned.
    """
    t = (text or "").lower()
    found = set(_markets_in(t))
    for m in markets:
        if _has(m["name"].lower(), t) or any(_has(town.lower(), t) for town in m.get("towns") or []):
            found.add(m["id"])
    for word, ids in sorted(REGION_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if _has(word, t):
            found.update(ids)
            t = re.sub(r"\b" + re.escape(word) + r"\b", " ", t)  # "Florida panhandle" is not all of Florida
    for name, code in STATE_NAMES.items():
        if _has(name, t):
            found.update(m["id"] for m in markets if m["state"] == code)
    if drive:
        for word, ids in DRIVE_ORIGINS.items():
            if _has(word, t):
                found.update(ids)
    return found


def parse_and_validate(text: str, sources: list[dict], markets: list[dict], extractor: str) -> list[Signal]:
    """Keep only signals that use a known kind, cite a real source and quote it exactly."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return []
    try:
        raw = json.loads(m.group(0)).get("signals", [])
    except json.JSONDecodeError:
        return []
    by_id = {s["id"]: s for s in sources}
    market_ids = {mk["id"] for mk in markets}
    out = []
    for item in raw if isinstance(raw, list) else []:
        kind, src = item.get("kind"), by_id.get(item.get("source_id"))
        quote = str(item.get("quote") or "")
        if kind not in SIGNAL_LABELS or not src or not quote or _norm(quote) not in _norm(src["text"]):
            continue
        value = item.get("value")
        if kind in ("prefer_market", "avoid_market", "drive_markets"):
            named = markets_named(src["text"], markets, drive=kind == "drive_markets")
            value = [v for v in (value if isinstance(value, list) else [value]) if v in market_ids and v in named]
            if not value:  # e.g. Gemini called Florida "a drive from NJ"; keep only markets the text supports
                continue
        elif kind == "cash_cap":
            try:
                value = int(float(value))
            except (TypeError, ValueError):
                continue
            if not 50_000 <= value <= 5_000_000 or not CAP_WORDS.search(src["text"]):
                continue  # a budget mention is not a cap; the LLM must quote real cap language
        elif kind in ("prefer_setting", "avoid_setting"):
            if value not in ("lake_mountain", "beach_coastal", "urban_hybrid"):
                continue
        elif kind != "deadline":
            value = None
        try:
            strength = float(item.get("strength", 1))
        except (TypeError, ValueError):
            strength = 1.0
        strength = 2.0 if strength >= 2 else (0.5 if strength <= 0.5 else 1.0)
        deal_id = src["deal_id"] if kind in DEAL_SPECIFIC else None
        if kind in DEAL_SPECIFIC and not deal_id:
            continue
        out.append(Signal(kind, src["source"], src["text"], value, strength, deal_id, extractor))
    return out


def recheck(signals: list[Signal], markets: list[dict]) -> list[Signal]:
    """Apply today's checks to signals saved by an older version, so a fix doesn't need a new LLM call."""
    out = []
    for s in signals:
        if s.kind in ("prefer_market", "avoid_market", "drive_markets"):
            named = markets_named(s.quote, markets, drive=s.kind == "drive_markets")
            value = [v for v in (s.value or []) if v in named]
            if not value:
                continue
            s = Signal(s.kind, s.source, s.quote, value, s.strength, s.deal_id, s.extractor)
        elif s.kind == "cash_cap" and not CAP_WORDS.search(s.quote or ""):
            continue
        out.append(s)
    return out


def merge(rule_signals: ClientSignals, llm_signals: list[Signal]) -> ClientSignals:
    """Rules first, then anything extra the LLM found (same kind + same source = duplicate)."""
    seen = {(s.kind, s.source, s.deal_id) for s in rule_signals.items}
    extra, keys = [], set()
    for s in llm_signals:
        key = (s.kind, s.source, s.deal_id, json.dumps(s.value, sort_keys=True))
        if (s.kind, s.source, s.deal_id) in seen or key in keys:
            continue  # the rules already have it, or the LLM repeated itself
        keys.add(key)
        extra.append(s)
    return ClientSignals(rule_signals.items + extra)


def cost_usd(cfg: LLMConfig, tokens_in: int, tokens_out: int) -> float:
    return tokens_in / 1e6 * cfg.price_in + tokens_out / 1e6 * cfg.price_out

"""FastAPI app for STR Search reps."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .engine.recommend import FOCUS_LABEL, money, recommend
from .engine.normalize import resolve_market_phrases
from .insights import signals_for
from .repository import JsonRepository, PostgresRepository

app = FastAPI(title="STR Deal Recommender", version="1.0.0",
              description="Fewer, better-fit short-term rental deals for each STR Search client.")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
                   allow_methods=["*"], allow_headers=["*"])


@lru_cache
def get_repo():
    url = os.getenv("DATABASE_URL")
    if url:
        return PostgresRepository(url)
    return JsonRepository(os.getenv("DATA_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "data")))


def _client_or_404(snap: dict, client_id: str) -> dict:
    client = next((c for c in snap["clients"] if c["id"] == client_id), None)
    if not client:
        raise HTTPException(404, f"Client {client_id} not found")
    return client


def client_summary(client: dict, snap: dict) -> str:
    prefs = [p for p in client.get("market_preferences") or []]
    where = "open to any market" if not prefs or prefs == ["All"] else "wants " + ", ".join(prefs)
    flex = "flexible" if client.get("budget_flexibility") == "flexible" else "strict"
    cohost = f"{client['cohost_fee_pct'] * 100:.0f}% co-host" if client.get("cohost_fee_pct") else "self-managed"
    return (f"Focus: {FOCUS_LABEL.get(client['main_focus'], client['main_focus'])}. "
            f"{money(client['budget'])} cash ({flex}), {client['down_payment_pct'] * 100:.0f}% down, {cohost}. "
            f"{where[0].upper() + where[1:]}; {client.get('min_bedrooms')}+ bedrooms; {client.get('renovation_appetite')} renovation appetite.")


@app.get("/health")
def health(repo=Depends(get_repo)):
    return {"ok": repo.health()}


@app.get("/clients")
def list_clients(repo=Depends(get_repo)):
    snap = repo.snapshot()
    out = []
    for c in snap["clients"]:
        signals, _ = signals_for(c, snap, repo, live=False)  # saved LLM output only, never a live call here
        rec = recommend(c["id"], snap, signals=signals)
        top = rec["recommendations"][0] if rec["recommendations"] else None
        out.append({
            "id": c["id"], "name": c["name"], "main_focus": c["main_focus"],
            "budget": c["budget"], "budget_flexibility": c["budget_flexibility"],
            "market_preferences": c.get("market_preferences") or [],
            "summary": client_summary(c, snap),
            "recommended_count": rec["counts"]["recommended"],
            "excluded_count": rec["counts"]["excluded"],
            "top_deal": {"deal_id": top["deal_id"], "market": top["market"], "score": top["score"]} if top else None,
            "needs_attention": bool(rec["action_items"]) or any("Deadline" in n for n in rec["notes"]),
        })
    return out


@app.get("/clients/{client_id}")
def get_client(client_id: str, repo=Depends(get_repo)):
    snap = repo.snapshot()
    client = _client_or_404(snap, client_id)
    deals = {d["id"]: d for d in snap["deals"]}
    feedback = [f for f in snap["feedback"] if f["client_id"] == client_id]
    calls = [c for c in snap["call_summaries"] if c["client_id"] == client_id]
    pref_ids, unmatched = resolve_market_phrases(client.get("market_preferences") or [], snap["markets"])
    return {
        "profile": client,
        "summary": client_summary(client, snap),
        "feedback": [{**f, "deal_city": deals.get(f["deal_id"], {}).get("city"),
                      "deal_state": deals.get(f["deal_id"], {}).get("state")} for f in reversed(feedback)],
        "call_summaries": list(reversed(calls)),
        "signals": [s.as_dict() for s in signals_for(client, snap, repo, live=False)[0].items],
        "unmatched_preferences": unmatched,
    }


@app.get("/clients/{client_id}/recommendations")
def get_recommendations(client_id: str, repo=Depends(get_repo)):
    snap = repo.snapshot()
    client = _client_or_404(snap, client_id)
    signals, llm_status = signals_for(client, snap, repo, live=True)
    result = recommend(client_id, snap, signals=signals)
    result["llm"] = llm_status
    return result


class FeedbackIn(BaseModel):
    client_id: str
    deal_id: str
    reaction: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=1000)


@app.post("/feedback", status_code=201)
def post_feedback(body: FeedbackIn, repo=Depends(get_repo)):
    if not repo.exists("clients", body.client_id):
        raise HTTPException(404, f"Client {body.client_id} not found")
    if not repo.exists("deals", body.deal_id):
        raise HTTPException(404, f"Deal {body.deal_id} not found")
    comment = (body.comment or "").strip() or None
    return repo.add_feedback(body.client_id, body.deal_id, body.reaction, comment)


@app.get("/markets")
def list_markets(repo=Depends(get_repo)):
    return repo.snapshot()["markets"]


@app.get("/deals/{deal_id}")
def get_deal(deal_id: str, repo=Depends(get_repo)):
    deal = next((d for d in repo.snapshot()["deals"] if d["id"] == deal_id), None)
    if not deal:
        raise HTTPException(404, f"Deal {deal_id} not found")
    return deal

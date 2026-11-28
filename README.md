# 🏡 STR Deal Recommender

Helps STR Search reps show each client **fewer, better-fit deals**, with the client's own numbers, a plain reason for every pick, what was filtered out and why, and where to buy if they're unsure.

**Stack:** Next.js 15 (TypeScript, shadcn/ui, Tailwind) · FastAPI · Postgres or Supabase · optional LLM (Gemini, Claude or OpenAI)

## ⚡ Quick start

```bash
docker compose up --build              # 🖥️ app: http://localhost:3000   🔌 API + Swagger: http://localhost:8000/docs
docker compose run --rm api pytest     # ✅ 39 tests
```

No setup needed: a local Postgres loads the seed data on first start. **Optional** (in `.env`, see [`.env.example`](.env.example)):
- ☁️ **Supabase:** set `DATABASE_URL`. Tables, seed data and RLS are created automatically on first start.
- 🤖 **LLM:** set `GEMINI_API_KEY` (free), `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. Without a key the app runs on rules only.
- 🔍 **See the local database:** `docker compose --profile tools up`, then open http://localhost:8080 (Adminer; server `db`, user and password `postgres`, database `str`).

## 🗺️ Where to look

| 📄 Doc | What's inside |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagrams, scoring weights, signals, LLM pipeline, database, config |
| [docs/AI_LOG.md](docs/AI_LOG.md) | 10 real AI mistakes and how I caught each one |
| [docs/DATA_NOTES.md](docs/DATA_NOTES.md) | Messy data I found and how the app handles it |
| [backend/README.md](backend/README.md) | API endpoints, tests, code layout |
| [frontend/README.md](frontend/README.md) | The rep screen and how it talks to the API |

## 🧠 How recommendations work

```mermaid
flowchart LR
    A[📦 45 deals] --> B[🧮 Deal math<br/>per client]
    B --> C{🚦 Hard rules}
    C -- breaks one --> X[🚫 Filtered out<br/>+ the rule]
    C -- passes --> D[📊 Score 0-100<br/>focus + fit]
    S[💬 Comments + calls] --> R[🔎 Signals<br/>rules + LLM]
    R --> C
    R --> D
    D --> E[🏆 Top picks<br/>+ reasons]
```

1. **🧮 Deal math**, with the client's down payment and co-host fee: cash needed, 30-year debt service, cash flow and CoC for low, mid and high revenue.
2. **🚦 Hard rules:** over budget (+10% if flexible), avoided market, too few bedrooms, doesn't pencil (CoC low < 3%, or cash flow low < 0 for lifestyle clients). I added one more: deals the client gave a thumbs down.
3. **📊 Score:** up to 35 points for the client's **main focus** (percentile among passing deals), plus **fit points**. Each fit point has a one-line reason, like "+15 a market the client asked for".
4. **💬 Part B, what clients say:** comments and calls become ~25 typed **signals** (cash cap, waterfront, deadline...), each with its quote. Rules always run. The LLM only adds what rules missed, and a validator drops anything without an exact quote or a market the text names.
5. **🧭 The rep also sees:** notes (newer cash cap, deadlines), action items (open questions), **Where to buy** (top 3 markets for unsure clients), and ⚠️ **data checks** on deal cards.
6. **👍👎 Feedback** is saved and the next load re-ranks.

**Why this design:** a rep must defend every pick to a client. Deterministic math and rules are testable and explainable, so every point has a reason. The LLM only reads messy text, and it can never break a hard rule.

## 🤖 Where AI helped

I built this with Claude as a coding assistant and reviewed every change. It sped up scaffolding, the shadcn components, SQL and tests. It also made real mistakes. My favorite: **Gemini said Florida is "a drive from NJ"**. I caught it by reading the saved LLM output in Supabase, and fixed it with a validator. See [AI_LOG](docs/AI_LOG.md).

**💰 LLM cost per client** (one read, ~1,100 tokens in / 350 out, cached until the client's text changes):

| Model | Cost per client |
|---|---|
| Gemini 3.1 Flash-Lite (free tier) | **$0** |
| Claude Haiku 5.5 | ~$0.0003 |
| GPT-5.4 nano | ~$0.0007 |

## 🔍 What I researched

- **STR Search's workflow:** rep, analyst and client portal, so I built the screen for the **rep**.
- **STR investing basics:** CoC, why the low case matters, co-host fees, and first-year tax savings (cost segregation and bonus depreciation). This turned the tax focus into **savings per dollar of cash**.
- **The data itself (biggest impact):** what clients *say* often overrides their profile, like C-01's later $320K cap. That made Part B a core input, not an extra.

## 📌 Assumptions

- Messy towns are normalized ("St. Augustine", "Mc Gaheysville"), and **Lake Harmony belongs to the Poconos**.
- Regions expand to markets (Florida, Upstate NY, Smokies...). Unknown places (Charlotte, Texas Hill Country) become soft notes.
- **A newer cash cap from a call wins** over the budget field (C-01: $320K).
- D-135 has no bedroom count, so I use the **5 projected** in its highlights and flag it.
- **The latest reaction counts** (C-15 changed their mind on D-101).
- Turnkey and renovation appetite are **ranking signals, not hard rules**, because the brief lists four.

## ❓ What I'd ask STR Search before v2

1. Should turnkey-only (C-04) be a hard rule?
2. How should reps act on "unsure" reactions?
3. **Which deals did clients actually buy?** That's the real label to tune the weights against.
4. Can a rep override a hard rule for one client?
5. Is 3% the right minimum CoC for every focus?
6. Is there a preferred LLM provider, or a privacy rule for client notes?

## 🚀 What I'd build next

- Tune the weights on real purchases, and track "deals until purchase" as the main metric.
- Let reps approve or edit LLM signals.
- Send a "why this deal" note to the client portal.
- Add auth and an audit log.
- Read new calls as they arrive (webhook + queue).
- Add "places like the one I liked" search with embeddings.

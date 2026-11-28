# STR Deal Recommender

A tool for STR Search reps. For each client it shows fewer, better-fit deals with the client's own numbers and a plain reason for each. It also shows what was filtered out and why, and suggests where to buy for clients who aren't sure.

Next.js 15 (TypeScript, shadcn/ui, Tailwind) · FastAPI · Postgres (local) or Supabase · optional LLM (Gemini, Claude or OpenAI)

## How to run

```bash
docker compose up --build                  # web: http://localhost:3000   api: http://localhost:8000/docs
docker compose run --rm api pytest         # 38 tests: deal math, hard rules, ranking, API, LLM validation
```

That is all you need. It uses a local Postgres container and loads `data/seed.sql` on first start. There are two optional extras, set in `.env` (see `.env.example`):

- **Supabase:** set `DATABASE_URL` to the Session pooler string. The API loads the seed and turns on RLS (no policies, so the public Data API can't read anything).
- **LLM reader:** set one of `GEMINI_API_KEY`, `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. Then run `docker compose run --rm api python -m app.llm_warm` once to read every client and save the results. With no key, the app runs on rules only.

## How the recommendations work

1. **Deal math** (`backend/app/engine/finance.py`) uses the brief's formulas with the client's down payment and co-hosting fee: cash needed, 30-year amortized debt service, and cash flow and CoC for low, mid and high revenue.
2. **Hard rules** remove a deal and record the rule it broke: over budget (+10% if flexible), avoided market, too few bedrooms, does not pencil (CoC low under 3%, or cash flow low under 0 for lifestyle clients). I added one more: deals the client already gave a thumbs down.
3. **Ranking**, score 0 to 100. Up to 35 points come from the client's main focus, as a percentile among the deals that passed:
   - cash flow: a mix of mid and low CoC
   - tax savings: year-1 tax saving per dollar of cash
   - appreciation: market growth per dollar of cash, plus value-add
   - lifestyle: turnkey and light setup, then low-case CoC

   The rest is **fit points**, each with a one-line reason: preferred market +15, favorite setting +8 and least favorite -10, wow factors, renovation appetite, and lessons from feedback (liked deals in the same market or with shared features, things they complained about).
4. **Part B: what clients say.** Comments and call summaries become a fixed list of about 25 signals, such as `cash_cap`, `prefer_market`, `avoid_setting`, `prefer_waterfront`, `avoid_heavy_renovation`, `deadline` and `question`. Each signal keeps its quote. Rules (regex) always run. The LLM, if set, adds signals but must use the same list, quote the source text exactly and only use markets that text names; anything that fails validation is dropped. The UI then shows:
   - notes for the rep (a newer cash cap, a deadline with days left, a preferred market with no passing deal)
   - action items (open questions, "unsure" reactions)
   - a **Where to buy** tab with the top 3 markets and reasons, for clients who aren't sure
   - **data checks** on each deal card, for things that don't add up (revenue far above comps, "turnkey" with a $102K setup plan, a pool planned where septic or a slope blocks it)
5. **Same house, two plans** (D-116 and D-126) shows as one card with the other plan underneath.
6. **Feedback** is saved to the database and clears the cache, so the next load reflects it. A thumbs down removes the deal and lowers similar ones. A thumbs up boosts similar deals.

**Why this approach:** a rep has to be able to defend every pick to a client. The math and the ranking are deterministic and every point has a reason, so they are easy to test and explain. The LLM only does what rules are bad at, which is reading messy text, and a bad LLM answer can never break a hard rule.

## Where AI helped

I built this with Claude as a coding assistant and reviewed every change. It helped most with scaffolding, the shadcn components, the SQL snapshot query and test cases. [docs/AI_LOG.md](docs/AI_LOG.md) lists 10 real mistakes it made and how I caught each one, plus data problems I found in a full review. One example: Gemini read "budget around $275K, a little flexible" as a hard cash cap. That would have hidden good deals, so I added a prompt rule plus a validator that requires cap words.

**LLM cost per client** (one read of about 1,100 tokens in and 350 out, cached until the client's text changes):
- Gemini 3.1 Flash-Lite, free tier: **$0**
- Claude Haiku 5.5: **about $0.0003**
- GPT-5.4 nano: **about $0.0007**

That is under 1 cent for all 15 clients. It re-runs only when new feedback or a new call summary arrives.

## What I researched

- **STR Search and Altri:** how reps, analysts and the client portal fit together, so the screen is built for the rep, not the client.
- **STR investing basics:** cash-on-cash, why the low revenue case matters, co-hosting fees, and where first-year tax savings come from (cost segregation and bonus depreciation). This changed my tax-savings metric to savings per dollar of cash, not raw dollars.
- **The data itself, most of all.** Reading every comment and call summary showed that what clients say often overrides the profile. C-01's later cash cap and C-15's switch on D-101 are two examples. That moved Part B from "nice to have" to a core input.

## Assumptions

- Town names are normalized ("St. Augustine", "Mc Gaheysville"), and Lake Harmony belongs to the Poconos.
- Regions expand to markets (Florida, Upstate NY, Smokies and others). Unknown places such as Charlotte and Texas Hill Country become soft notes.
- A newer cash cap from a call or comment wins over the budget field (C-01: $320K).
- D-135 has no bedroom count, so I use the 5 projected in its highlights and flag it.
- The latest reaction per client and deal counts.
- Turnkey and renovation appetite are ranking signals, not hard rules, because the brief lists four hard rules.

## What I'd ask STR Search before v2

1. Should turnkey-only (C-04) be a hard rule?
2. How should a rep act on "unsure" reactions?
3. Which deals did clients actually buy? That is the real label to tune the weights against.
4. Should a rep be able to override a hard rule for one client?
5. What is the minimum CoC by focus? Is 3% right for everyone?
6. Is there an LLM provider the team already uses, or a data-privacy rule for client notes?

## What I'd build next

- Tune the weights against real purchases (learn-to-rank), and run a backtest that counts how many deals it takes to reach the bought one.
- Let reps edit or approve the LLM signals.
- Send a "why this deal" note to the client portal.
- Add auth and an audit log of who changed what.
- Read call summaries as they arrive, using a webhook and a queue.
- Add an embedding search for "places like the one I liked".

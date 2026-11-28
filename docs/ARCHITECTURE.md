# 🏗️ Architecture

[⬅️ Back to README](../README.md)

## 🧩 System

```mermaid
flowchart LR
    U[👩‍💼 Rep's browser] --> W[🖥️ Next.js<br/>server components<br/>+ server actions]
    W -- REST --> A[🔌 FastAPI]
    A --> E[⚙️ Engine<br/>math · rules · scoring]
    A --> DB[(🐘 Postgres<br/>local or Supabase)]
    A -. optional .-> L[🤖 LLM<br/>Gemini / Claude / OpenAI]
```

- **The browser never calls the API directly.** Next.js fetches on the server, so there are no CORS issues or API URL in client code.
- **The engine is pure Python** with no database or HTTP code, so tests run against the JSON seed in under a second.
- **The LLM is optional and cached.** With no key, the app runs on rules only.

## 🔁 What happens when a rep opens a client

```mermaid
sequenceDiagram
    participant R as 👩‍💼 Rep
    participant W as 🖥️ Next.js
    participant A as 🔌 FastAPI
    participant D as 🐘 DB
    participant L as 🤖 LLM
    R->>W: open /clients/C-01
    W->>A: GET /clients/C-01/recommendations
    A->>D: one snapshot query (cached 60 s)
    A->>A: rule signals from notes, calls, comments
    alt LLM key set
        A->>D: saved LLM signals for this input?
        opt not saved yet
            A->>L: client text (~1.1K tokens)
            L-->>A: JSON signals
            A->>A: validate, then save
        end
    end
    A->>A: deal math → hard rules → score → group → notes
    A-->>W: ranked + excluded + signals + notes
    W-->>R: page
    R->>W: 👎 + comment
    W->>A: POST /feedback
    A->>D: insert, clear cache
    W-->>R: redirect, banner, re-ranked list
```

## 🧮 Deal math ([`finance.py`](../backend/app/engine/finance.py))

| Number | Formula |
|---|---|
| Cash needed | price × down % + price × closing % + setup × 1.10 |
| Debt service | 12 × monthly payment on price × (1 − down %), 30 years, deal's rate |
| Cash flow (low / mid / high) | revenue − opex − revenue × co-host % − debt service |
| CoC | cash flow ÷ cash needed |

## 🚦 Hard rules ([`recommend.py`](../backend/app/engine/recommend.py) `hard_rule_breaks`)

| Rule | Breaks when |
|---|---|
| `over_budget` | Cash needed > limit. The limit is the budget, +10% if flexible, or a **lower cash cap** the client stated later |
| `avoided_market` | The deal is in a market the client wants to avoid |
| `too_few_bedrooms` | Bedrooms (or projected bedrooms) < the client's minimum |
| `does_not_pencil` | CoC low < 3% (lifestyle clients: cash flow low < $0) |
| `client_passed` | The client's **latest** reaction is a thumbs down (a timing-only pass is marked "re-send later") |

## 📊 Scoring

**Score = 28 + focus (0-35) + fit points**, capped at 0-100. Ties are broken by the uncapped score, then CoC mid.

**Focus**, as a percentile among the deals that pass:

| Main focus | Metric |
|---|---|
| 💵 Cash flow | 75% CoC mid + 25% CoC low (50/50 if the client cares about the downside) |
| 🧾 Tax savings | Year-1 tax savings ÷ cash needed + ½ CoC mid |
| 📈 Appreciation | Market growth × price ÷ cash + 3% for a value-add plan + 0.3 × CoC mid |
| 🏖️ Lifestyle | Turnkey (+1) and light setup (+0.5), then CoC low |

**Main fit points** (each one is shown to the rep as a reason):

| Points | When |
|---|---|
| +15 / −6 | In a market the client named / outside them |
| +8 × strength | A market the client brought up on a call |
| +5 | An easy drive from home |
| +8 / −10 | The client's #1 / #3 setting |
| −15 | A market or setting the client said no to |
| +5 · +6 · +4 | Wow factors: views, waterfront, privacy |
| +8 / −14 | On the water / not on the water when the client says it's a **must** |
| +7 / −10 per strength | Ski access / no ski access for ski-first clients |
| −9 / +3 | A big setup plan for a "little renovation" client / a happy value-add client |
| +5 / −6 | Turnkey / not turnkey (clients who want turnkey) |
| ±4 | Price per bedroom vs the median (value-sensitive clients) |
| −20 / +4 | A party market for a family client / a family market |
| +5 · up to +5 · −4 | Liked a deal in the same market · shares features with liked deals · "weak location" complaint in the market |
| −5 | Above the client's stated comfort range |
| −8 | The client was unsure about this one |

## 💬 Signals ([`signals.py`](../backend/app/engine/signals.py))

What clients say becomes a fixed vocabulary. Each signal keeps its **source** and **quote**, so the rep can see why.

| Group | Signals |
|---|---|
| 💰 Money | `cash_cap` · `prefer_lower_cash` · `prefer_value` · `prefer_downside` |
| 📍 Where | `prefer_market` · `avoid_market` · `drive_markets` · `prefer_setting` · `avoid_setting` · `avoid_party_markets` · `prefer_family_markets` |
| 🏠 The house | `prefer_waterfront` · `prefer_views` · `prefer_privacy` · `prefer_near_activities` · `prefer_cabin_feel` · `avoid_generic_cabin` · `prefer_ski` · `prefer_newer` · `prefer_big_lot` |
| 🔨 Work | `avoid_heavy_renovation` · `ok_heavy_renovation` |
| ⏰ Follow-up | `deadline` · `timing_pass` · `unsure` · `question` |

## 🤖 LLM pipeline ([`llm.py`](../backend/app/engine/llm.py), [`insights.py`](../backend/app/insights.py))

```mermaid
flowchart LR
    T[📝 Notes, calls,<br/>comments with ids] --> H{🔑 Already saved?}
    H -- yes --> C[💾 Saved signals] --> V
    H -- no --> P[🤖 Prompt: fixed vocabulary,<br/>cite source id + exact quote] --> V{✅ Validate}
    V --> M[🔗 Merge with rules<br/>rules win, no duplicates]
    V -- fails --> X[🗑️ Dropped]
```

**Validation** (business logic, never trusted blindly):
- The signal kind is in the vocabulary.
- The source id is real, and the quote appears in that source.
- The values are valid. **Markets must be named in the text** (town, market, region or state, or home area for drive markets). A **cash cap needs cap words** like "under", "keep" or "max".

**Reliability:**
- 60 s timeout, with 2 retries on timeouts, 429 and 5xx errors. On any failure, the app falls back to rules and the page never breaks.
- **Cache key** = prompt version + provider + model + client text. New feedback or a new call means one new read.
- The list page never calls the LLM. Only the client page does, once.

## 🐘 Database ([`repository.py`](../backend/app/repository.py))

| Table | From | Notes |
|---|---|---|
| `markets` `deals` `clients` `call_summaries` | `seed.sql` | Schema unchanged, IDs kept |
| `feedback` | `seed.sql` + the app | The app inserts new reactions |
| `llm_signals` | The app | PK (client, input hash), payload JSONB, token counts |

- **One query** returns all tables as JSON, cached for 60 s and cleared on every write. Supabase page loads went from 2.9 s to ~80 ms.
- **Auto-seed:** if `deals` is missing, the API runs `seed.sql` + `security.sql`. That's how a fresh Supabase project works with no manual steps.
- **Browse the local database:** `docker compose --profile tools up` starts Adminer at http://localhost:8080 (server `db`, user and password `postgres`, database `str`). For Supabase, use its Table Editor.
- **RLS** is on for every table with no policies, so the public Supabase Data API sees nothing. The API connects as the owner.

## ⚙️ Config (`.env`)

| Variable | Default | Effect |
|---|---|---|
| `DATABASE_URL` | local Postgres container | Point it at Supabase (Session pooler) |
| `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | none | Turns on the LLM. If several are set: Anthropic, then OpenAI, then Gemini |
| `LLM_PROVIDER` | auto | Force `gemini`, `anthropic` or `openai`, or `off` |
| `LLM_MODEL` | per provider | Use a different model |

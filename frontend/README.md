# 🖥️ Frontend (Next.js)

[⬅️ Back to README](../README.md) · [🏗️ Architecture](../docs/ARCHITECTURE.md)

The **rep screen**: Next.js 15 App Router, React 19, TypeScript, Tailwind v4 and shadcn/ui.

## ▶️ Run

```bash
docker compose up --build           # from the repo root: http://localhost:3000
```

For local development without Docker (the API must be running on :8000):

```bash
npm install && npm run dev          # API_URL defaults to http://localhost:8000
npm run lint                        # ESLint; `npx tsc --noEmit` for types
```

## 🧭 The screen

`/` opens the first client. Everything is on one page, `/clients/C-01`:

**📋 Sidebar:** all 15 clients with their focus and number of fitting deals, and a 🟠 dot when something needs attention (a deadline or an open question).

**👤 Main panel:**

| Part | Shows |
|---|---|
| Header | Summary, profile badges, and the **cash limit** actually used (it can come from a call) |
| 📝 Notes + ✅ actions | Cash cap changes, deadlines, liked-but-excluded deals, open questions |
| 🏆 **Top picks** | 5 best deals: cash needed, CoC low/mid/high, score, explanation, +/− reasons, ⚠️ data checks, 👍👎 form. More deals behind "Show them" |
| 🚫 **Filtered out** | Every excluded deal and the rule(s) it broke |
| 💬 **What we learned** | Signals from notes, calls and comments, with quotes and source (rules or LLM), plus LLM status and cost |
| 🧭 **Where to buy** | Top 3 market suggestions with reasons |
| 🕘 **History** | Past reactions and call summaries |

## 🔁 Data flow

```mermaid
flowchart LR
    P[📄 page.tsx<br/>server component] -- fetch --> A[🔌 FastAPI]
    F[👍👎 feedback-form.tsx] -- server action --> S[actions.ts]
    S -- POST /feedback --> A
    S -- revalidate + redirect<br/>?saved=D-xxx --> P
```

- **Pages render on the server** (`fetch` with `cache: "no-store"`), so the browser never needs the API URL.
- **Feedback uses a server action.** It posts, refreshes the page data, and redirects with `?saved=`, so a banner says where the deal moved, even if it left Top picks.

## 🗂️ Layout

```
src/
├── app/
│   ├── page.tsx                 ↪️ redirects to the first client
│   ├── clients/[id]/page.tsx    👤 sidebar + client page with tabs
│   └── actions.ts               👍👎 feedback server action
├── components/
│   ├── deal-card.tsx            🏠 one deal: numbers, reasons, data checks
│   ├── feedback-form.tsx        ✍️ thumbs + comment
│   └── ui/                      🧱 shadcn components (button, card, badge, tabs, textarea, separator)
└── lib/
    ├── api.ts                   🔌 typed API client
    └── format.ts                💲 money and % formatting
```

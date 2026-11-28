# 🤖 AI log: where AI helped, and where it got things wrong

[⬅️ Back to README](../README.md)

I built this with Claude as a coding assistant and reviewed every change.

**✅ Where it helped:** project scaffolding, the hand-written shadcn components, the single-query SQL snapshot, test cases, and reading every comment and call for edge cases.

**❌ Where it was wrong:** the table below lists real mistakes and how I caught each one. ⭐ For a quick read, see **#10** (Gemini thinks Florida is a drive from NJ) and **#8** (Gemini reads a budget as a hard cap).

| # | What the AI did wrong | How I caught it | Fix |
|---|---|---|---|
| 1 | First ranking let the focus score (CoC percentile) swamp the client's own preferences. C-15 wants Florida beach waterfront, but a Poconos lake house ranked near the top. | Printed the top 5 deals for all 15 clients and read them against each profile. | Raised the weight of stated markets and setting rank, lowered the focus share. Added a rep note when no preferred market has a passing deal. |
| 2 | "Learn from liked deals" boosted a deal for being similar to itself ("Client liked D-130 in Bradenton" shown on D-130). | Reading the reasons list for C-15. | Exclude the deal itself when comparing with liked and disliked deals. |
| 3 | Used Python's `str.capitalize()` on the client summary, which lowercased market names ("Wants poconos"). | Looked at the raw `/clients` API output. | Uppercase only the first character. |
| 4 | A test was written as `a and b or c`, so it could pass even when the explanation was empty. | Re-read the tests after they all passed on the first run. | Added parentheses. |
| 5 | "Hmm. Maybe? Not sure." was counted twice, as an unsure reaction and as an open question, because of the question mark. | Saw two action items for the same comment (C-11, D-112). | An unsure comment is no longer also treated as a question. |
| 6 | The feedback form showed its "Saved" message inside the deal card. After a thumbs down, the card moves to "Filtered out", so the message vanished and the rep got no confirmation. | Clicked through the flow in a real browser (Playwright) and the confirmation never appeared. | The server action now redirects with `?saved=D-xxx`, and the page shows a banner saying where the deal moved. |
| 7 | The first Postgres repository ran one query per table on every request. Fine locally, but against Supabase (US East, from Dhaka) each page took about 2.9 s. | Timed page loads in the browser after switching to Supabase. | One query returns all five tables as JSON, cached in the API and cleared on every feedback write. Checked that the results match the JSON seed exactly. |
| 8 | The LLM reader (Gemini) reported plain budgets as a "cash cap" (C-05 "Budget around $275K, a little flexible"). That would have shrunk a flexible client's limit from $302K to $275K and hidden good deals. | Read every saved LLM signal in Supabase after the first run and compared it with the rule-based ones. | Prompt now says a budget is not a cap, and the validator rejects a cash cap unless the source text has cap words ("under", "keep", "max"...). Prompt version bumped so all clients were re-read. |
| 9 | 4 of 15 Gemini free-tier calls failed (3 timeouts, 1 HTTP error) on the first run. The app fell back to rules as designed, but those clients had no LLM signals. | Read the warm-up script's output. | 60 s timeout and up to 2 retries with backoff for timeouts, 429 and 5xx. |
| 10 | Gemini said the markets "within a drive of northern NJ" were the Poconos plus Blue Ridge GA and four Florida markets. My validator only checked that the market IDs existed, so Florida deals got +5 "easy drive" points for C-01. It also tagged a call that names no market ("wants a beach place") as two Florida markets, and Columbus OH for "lives in Texas". | Read every saved LLM signal in Supabase next to its source text. | An LLM market signal may only use markets the source text actually names (market, town, region, state, or a home area for drive markets). Old saved rows are rechecked on load, so no new LLM call was needed. Test added. |

🔎 Data problems that weren't AI mistakes are in [DATA_NOTES.md](DATA_NOTES.md).

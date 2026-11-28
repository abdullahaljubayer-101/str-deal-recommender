# Where AI helped, and where it got things wrong

I built this with Claude as a coding assistant and reviewed every change. This log records real moments where the AI output was wrong and how I caught it.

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

## Data problems found in a full review (not AI mistakes, but worth showing)

I went through every deal, client, comment and call summary and compared them with what the app does. All of these are fixed in the code and covered by tests:

- **Data quality flags on deal cards** (shown to the rep, they don't change the ranking): D-117's mid revenue is 27% above its comps' median; D-101 is marked turnkey but has a $102K setup plan; D-141 plans an inground pool where the septic system limits pools; D-139 plans a pool on a sloped backyard; D-111 and D-130 are Florida beach houses whose analyst note says revenue was cut because "it isn't a true log cabin" (likely a copy-paste error); D-109 has no lot size.
- **Beach houses lost points for not being log cabins** for clients who want a cabin feel. That penalty now only applies to lake and mountain deals.
- **"Owns one STR in Bradenton"** was read as wanting Bradenton. Owning a house somewhere is no longer a market preference.
- **C-07 has a 0% co-host fee** but plans to use a co-host, so their cash flow looks too good. The rep now gets a note to confirm the fee.
- **C-02 wants to offset income "this tax year".** First-year depreciation only counts if the house is in service by December 31, so this is now shown as a deadline.
- **C-08 wants skiing "above all"** but Poconos houses with no ski access still ranked near the top. The no-ski penalty is now stronger.
- **Clients who named specific markets** saw deals from other markets ranked almost as high (C-15, Florida only, had a Poconos house at #2). Deals outside the named markets now get a small penalty.
- **Scores tied at 100** (capped) were ordered by chance. The uncapped score now breaks the tie.

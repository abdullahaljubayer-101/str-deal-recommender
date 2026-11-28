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

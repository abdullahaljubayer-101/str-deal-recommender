# 🔎 Data notes

[⬅️ Back to README](../README.md)

The brief says the data is "a little messy on purpose". I read every deal, client, comment and call summary. Here is what I found and what the app does about each one. ✅ means covered by a test.

## 🧹 Messy data, cleaned up automatically

| Problem | Example | What the app does |
|---|---|---|
| Town spelled differently | "St. Augustine", "Mc Gaheysville" | Normalizes to the market's town ✅ |
| Town missing from `markets.json` | Lake Harmony, PA | Maps to the Poconos ✅ |
| Preference is a region, not a market | "Florida", "Upstate NY", "Smokies", "All" | Expands to market IDs ✅ |
| Preference we have no deals in | "Charlotte", "Texas Hill Country" | Soft note for the rep, filters nothing ✅ |
| Bedrooms missing | D-135 (highlights say 5 projected) | Uses 5 and shows a note ✅ |
| Same house listed twice | D-116 and D-126, two upgrade plans | One card, the other plan underneath ✅ |
| Client changed their reaction | C-15 on D-101 (👎, then 👍) | The latest reaction wins ✅ |
| A call contradicts the profile | C-01 profile $300K flexible, later "keep cash under $320K" | The cap becomes the limit, with a note ✅ |
| Budget vs stated range | C-03 budget $500K, range $300K-$400K | Shows above-$400K deals with a caution |

## ⚠️ Deal records that don't add up

Shown to the rep as "Check the data before sending" on the deal card. They don't change the ranking. ✅

| Deal | What's off |
|---|---|
| D-117 | Mid revenue $152K is 27% above its comps' median ($120K) |
| D-101 | Marked turnkey, but the setup plan costs $102K |
| D-141 | Plans an inground pool; the analyst says the septic system limits pool placement |
| D-139 | Plans an inground pool on a backyard the analyst calls sloped |
| D-111, D-130 | Florida beach houses whose note says revenue was cut because "it isn't a true log cabin" (likely copy-paste) |
| D-109 | No lot size |

## 👥 Client records that need a second look

| Client | What's off | What the app does |
|---|---|---|
| C-07 | Co-host fee is 0%, but notes say "break-even with a co-host" | Rep note: cash flow may be too rosy, confirm the fee ✅ |
| C-02 | Wants to offset income "this tax year" | Dec 31 deadline: first-year depreciation needs the house in service by year-end ✅ |
| C-13 | 1031 exchange, must identify a property by Dec 20 | Deadline note with days left ✅ |
| C-15 | "Owns one STR in Bradenton" | Not read as *wanting* Bradenton ✅ |
| C-12 | New client, no market preference | The **Where to buy** tab suggests 3 markets with reasons ✅ |

## 🧠 Ranking fixes from this review

- 🏖️ Beach houses no longer lose points for "not a log cabin". That penalty is now for lake and mountain deals only. ✅
- ⛷️ C-08 wants skiing "above all", so the no-ski penalty is stronger.
- 📍 Deals outside the markets a client named get a small penalty (C-15, Florida only, had a Poconos house at #2).
- 🔢 Scores capped at 100 no longer tie randomly. The uncapped score breaks the tie.

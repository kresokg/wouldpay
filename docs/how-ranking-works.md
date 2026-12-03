# How ideas are ranked (the brain)

The brain has two layers:

1. **Rules (free, offline, always on).** Pattern matching on post text and top comments.
2. **AI (optional).** Your chosen AI reads the top posts of one idea and writes a proper idea card.

## Step 1: keep only software problems

A post must mention software words (app, tool, automate, spreadsheet, API, workflow, CRM…). Posts about
physical businesses (restaurants, shops, apparel, real estate…) are dropped. Revenue stories go to **What earns**
instead of the idea list.

A revenue story needs a founder talking about money they earn ("my app makes $3k a month", "$2k MRR"). Prices
someone pays are not revenue: "too expensive at $300/month", "we pay $49 a month for Zapier", "it costs $20/mo" or
"$15/month for the pro plan" are skipped. The words nearest the amount decide ("costs", "pay", "expensive" mean a
price; "makes", "hit", "revenue" mean earnings). A buyer describing their own business ("my agency with 14 clients,
it's too expensive") is not counted as a founder's customers either.

## Step 1b: noise filters

Each filter can be switched off in **Settings → Noise filters**. Nothing is deleted: hidden posts are listed in
**Notebook → Hidden** with the reason, and "Show again" brings one back for good.

| Filter | What it catches | What happens |
| --- | --- | --- |
| Bug reports | 2 or more of: "steps to reproduce", "expected/actual behavior", error messages, stack traces, version numbers like 2.1.3, code or log blocks, "crash". A `bug` label or "[BUG]" title counts as 3; a title like "Add…", "Allow…", "Feature request" or an `enhancement` label takes 2 away | Hidden. If it mentions paying or switching tools (and isn't labelled a bug), it stays with a lower score |
| Personal tech help | Stack Exchange or "my laptop / iCloud / Windows 11" questions with no business and no money sign | Hidden |
| Already solved | Stack Exchange questions with an accepted answer | Lower score |
| Tutorials and opinion pieces | "10 tools for…", "How I…", "My plan to…", guides, `tutorial`/`beginners` tags, opinion threads ("Tell HN", "Is AI hype…", "I'm scared of…") | Hidden |
| Self-promotion | "I built X, check it out" without a request; Show HN / Launch HN posts | Hidden (revenue stories still go to What earns) |
| Single-product support | "How do I do X in Excel/Notion?" with no complaint about the tool | Lower score |
| Too short | fewer than 15 words and almost no discussion (link posts with comments are kept) | Hidden |
| Hiring posts | "Looking for a developer to build…", "budget is $…" | Moved to **Notebook → Paying to get it built** |
| Rants and chatter | App Store reviews with no wish for a missing feature; Bluesky posts that are not about software or don't ask for anything | Hidden |
| Duplicates | the same post seen in several places | Merged into one |

A lower score means the post counts 40 % less and the idea's score is multiplied by 0.8.

## Step 2: money signals

| Signal | Example phrases | Weight |
| --- | --- | --- |
| Says they'd pay | "I'd pay for", "take my money", "worth $X/month" | Highest |
| Already pays | "we pay $200/mo for", "too expensive", "cancelled my subscription" | High |
| Losing time or money | "10 hours a week", "losing leads", "manually", "every week" | High |
| A business has the problem | agency, clients, invoices, leads, CRM, Shopify | Medium |
| Pain or a request | "is there a tool", "frustrating", "nightmare", "alternative to" | Low |
| Workaround today | spreadsheets, copy-paste, a VA, Zapier chains | Bonus |
| Engagement | upvotes, comments, "me too" comments and 👍 reactions (counted on a log scale, so 200 reactions is not 10× 20), freshness | Small boost |

Posts with no money signal keep only 30 % of their score, however many upvotes they have.

## Step 3: group similar posts

Posts whose own words (title and opening) share several meaningful words are merged into one idea. The best post
leads. To keep unrelated posts apart:

- Only a post's own words count: the "(1★ review of <App>)" part of App Store titles, the story title on Hacker
  News comments and forum feed footers ("5 posts - 5 participants") are left out.
- Names of where a post lives (the app, the community or subreddit, the website) don't count as shared words, so
  two different complaints about the same app stay two ideas.
- Two posts need at least 3 shared words and a similarity of 0.4 (shared words ÷ √(words in A × words in B)).
  A new post is compared with a group's core words (those in at least half of its posts), not only the best post.

Web search results have no votes or comments, so they get a neutral engagement (about a small ordinary post)
instead of zero. They use the date Brave gives; when there is none, they get a middle freshness (0.75) and never
make an idea "rising".

## Step 4: what the brain extracts

- **Workarounds:** what people do today instead of using a proper tool.
- **Buyers:** role (agency owner, freelancer, bookkeeper, Shopify seller…) and business size.
- **Price anchors:** sentences that talk about a price (a dollar amount plus words like month, plan, pay,
  expensive). Damage or losses ("it cost me $10,000"), and amounts inside code or logs, are ignored.
- **Competitors:** about 150 known tools, with the complaint sentence when one is nearby. Names that are also
  everyday words (Close, Front, Linear, Later…) only count when written with a capital letter in the middle of a
  sentence and not used as a verb ("Close the window").
- **"Me too" counter:** agreeing replies ("same here", "+1", "I'd pay for this too") in the top comments of the
  30 best Reddit posts.
- **Opportunity type:** missing integration, automate a manual task, cheaper alternative, or unbundled feature.
- **Red flags:** enterprise sales, regulated field, depends on one platform's API, consumers may not pay,
  crowded market.
- **Proof match:** similar products from **What earns**.

## Step 5: six ratings and the score

| Rating | Based on (rules) |
| --- | --- |
| Demand | number of similar posts, upvotes, comments, "me too" count |
| Money | strongest money signal in the group |
| Competition gap ~ | competitors named with complaints |
| Build ease ~ | idea type, hard-build words (marketplace, hardware, compliance…) |
| Reach ~ | niche community, clear buyer role, several communities |
| Fit with you ~ | your profile: skills, interests, hours per week |

`~` marks ratings that rules can only guess. The overall score (0 to 100) weighs Money 30 %, Demand 25 %,
Gap 15 %, and Ease, Reach and Fit 10 % each, then subtracts 6 points per red flag. Ideas with no money signal at all
keep 60 % of their score.

Money in detail: says they'd pay = 3 points each (up to 2), already pays = 2.5 (up to 2), losing time or money = 2
(up to 2), business words = 1 (up to 3). Similar posts add 0.5 each. Under 2 points is 1/5, from 2 is 2/5, from 4
is 3/5, from 6.5 is 4/5, from 9 is 5/5.

### Money proof

Each idea can also have **money proof**: signs that people already pay for this kind of product. Each piece is
labelled by how far it can be trusted, strongest first:

| Level | Where it comes from | Money points added |
| --- | --- | --- |
| **Verified** | A similar startup whose revenue TrustMRR verified from its payment provider (needs your own TrustMRR key) | 3 |
| **Listed price** | A competitor's price found by **Check competitors** (search snippets such as "$29/mo"), or a paid App Store app | 2 |
| **Paid to build** | A budget in an Upwork job post found through web search ("$500 fixed", "$15–40/hour") | 1.5 |
| **Claimed** | A founder's own post claiming revenue (What earns); not verified | 1 |

Each level found counts once, and the points are added to the money points above; the Money rating is then scaled
again with the same steps (it never goes down). The score changes in proportion, so noise-filter penalties still
apply. Example: an idea with 4 money points (Money 3/5) and a Verified match gets 7 points, so Money 4/5.

How pieces are matched to an idea: a TrustMRR startup needs 2 shared words between the idea's titles and the
startup's name and description, or 1 word plus a matching category. An Upwork job needs 2 shared words (or is one
of the idea's own posts). Listed prices come only from the competitor check saved for that idea. Claimed revenue
uses the same matching as before (2 shared words, or 1 plus a category).

### Price suggestion and demand vs supply

Both need a saved **Check competitors** for the idea.

- **Price suggestion:** monthly prices are read from competitors' price hints ("$29/mo", "from $9 per user",
  "$290/year" counts as $24 a month; comparison sites such as G2 are skipped). With 2 or more, "most charge $X to
  $Y a month" is the middle half (25th to 75th percentile), and three plans are suggested: **Starter** = 25th
  percentile, **Pro** = median, **Business** = 75th percentile, each rounded to a common price point (9, 19, 29,
  49…). Paid App Store apps (one-time prices) and Upwork budgets (what people pay to get it built) are shown beside
  it, not mixed in.
- **Demand vs supply:** demand is the Demand rating, plus 1 when the idea is Growing (max 5). Supply (1 to 5) counts
  products found on the web plus App Store apps with 1,000+ ratings: 0 is 1, 1 is 2, 3 is 3, 5 is 4, 8 or more is 5.
  **🎯 Sweet spot:** demand 3 or more, and supply 2 or less, or supply 3 with a median price under $20 a month
  (few or cheap competitors). Sort by **Sweet spot**, or switch on **Sweet spots only**. It does not change the
  score.

## Step 6: rising, trends, alerts, watch words

- **🔥 rising:** at least 2 posts about the idea in the last 7 days, and more than in the 7 days before.
- **Trend (Growing / Steady / Fading):** the app counts the idea's posts in each of the last 8 weeks, from each
  post's own date (shown as a tiny line chart on the card). Web search results without a real date are left out.
  It then compares the last 2 weeks with the 4 weeks before, per week:
  - **Growing:** at least 3 posts in the last 2 weeks, and at least 1.5 times as many per week as before.
  - **Fading:** at least 3 posts in the 4 weeks before, and at most half as many per week in the last 2 weeks.
  - **Steady:** at least 3 posts in those 6 weeks, and neither of the above.
  - No label: fewer than 3 dated posts, too little to call a trend.

  After each refresh the app saves how many posts each idea had on each day (a small table, kept 9 weeks). So an
  idea keeps its history even when older posts fall outside the "last N days" window. A saved day never counts
  down; the larger of the saved and the current count is used. The trend does not change the score; use the
  **Growing** sort or the **Trend** filter.
- **👁 watch words:** your own words from Settings. Ideas that mention one get a chip, and a refresh that finds new
  matching posts shows a desktop notification. A word can be limited to branches (Settings → Watch words, or
  `wouldpay watch add no-show --branch clinics,salons`): then only posts and ideas of those branches count
  (tagged with the branch, or using its words or communities). Words without a limit count everywhere.
- **Alerts:** after each refresh one desktop notification lists what is new: ideas that newly turned **Growing**,
  new **money proof**, new matches to **your own ideas** (Notebook → Your ideas) and **new competitors** of
  starred ideas (the monthly re-check). Each is announced once (remembered in the database for a year). The very
  first refresh with this feature only remembers what is already there. Switch off in Settings
  (`growing_alerts = false`); the command-line refresh also prints them.

## Step 7: AI score (optional)

**AI check top 20** (Ideas page) sends the top ideas to your AI in batches of 10. For each idea the AI gives its
own six ratings, says what the post really is (product idea, bug report, opinion or tutorial, support question,
hiring, other) and must copy the exact sentence that shows someone would pay. The app checks that this sentence
really is in the post; if it isn't, Money is set to 1.

The AI's ratings go through the same formula and show as **AI 72** under the score ring. Sort by **AI score** to
use them. Anything the AI says is not a product idea is hidden (Notebook → Hidden, "by AI"). An **AI card** on an
idea also gives an AI score and wins over the quick check.

## Changing the instructions the AI uses

The AI's judging rules live in one file, `src/wouldpay/ai/judge.md`. After editing it, run
`python scripts/sync_instructions.py` to copy it into the Claude Code skill, `GEMINI.md` and `AGENTS.md`.

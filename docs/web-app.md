# Using the web app

Open it with the desktop shortcut or `wouldpay ui`. It runs only on your computer (`127.0.0.1`), so nobody
else on your network can reach it.

## Ideas

Each card is one idea. Similar posts are grouped, so "3 similar posts" means the complaint keeps coming up.

- **Score ring (0 to 100):** the overall opportunity score. Green is strongest.
- **Six bars:** Demand, Money, Gap (how badly current tools serve people), Ease (how easy to build), Reach (how
  easy to find buyers) and Fit (with your profile). A `~` means the rating is a rough rule-based guess; the AI card
  gives a proper judgement.
- **Chips:** idea type (SaaS, mini app, browser extension, API, marketing tool, workflow automation), opportunity
  type (cheaper alternative, unbundled feature, missing integration, automate a manual task), categories, source.
- **Red chips** are red flags. **Green chips** link to similar products with claimed revenue.

A small line chart with **Growing**, **Steady** or **Fading** shows the idea's posts per week over the last 8
weeks (hover for the numbers; see [How ideas are ranked](how-ranking-works.md)).

A 🏷 chip names the business branch an idea belongs to (see [Business branches](branches.md)).

Filters: search text, category, source, business branch, trend (growing, steady, fading), sort (best overall, AI score, rising,
growing, or any rating), hide red flags, rising only, and watch words only. **Include all posts** also searches every collected post, not only the ones
that became ideas (handy for "how many people mention invoice reminders at all?").
The share button exports Markdown or CSV, or copies the top 10 as a prompt for any AI chat.

**AI check top 20** asks your AI to re-score the top ideas in one go and hide ones that are not product ideas.
Ideas it checked show **AI 72** under the score ring. See [How ideas are ranked](how-ranking-works.md).

**✕ on a card** hides the idea; an **Undo** bar shows for a few seconds. When a filter is active (for example
Source = GitHub), **Hide all shown** hides everything listed. Hidden ideas stay hidden after refreshes.

Buttons on each card:

| Button | What it does |
| --- | --- |
| Details | Everything the brain found: reasons, buyers, workarounds, price anchors, competitors, posts |
| AI card | Asks your chosen AI for an idea card (problem, who pays, product, price, MVP, verdict) |
| Competitors | Check competitors (see below) |
| Copy to AI | Copies a ready prompt to paste into ChatGPT, Gemini or Claude in your browser |
| Open post | Opens the original post |
| ☆ | Saves to the notebook |
| ✕ | Hides the idea (Undo, or Notebook → Hidden) |

**Details** also has **Start building brief**: a Markdown build spec (problem, buyers, evidence, competitors,
MVP scope, pricing, stack, validation steps). It is downloaded and saved in `~/.local/share/wouldpay/briefs/`,
with a ready `claude "Read … and build the MVP"` command. Run the AI card first for a sharper brief.

## Price suggestion and sweet spots

After **Check competitors**, Details and the competitor table show a **price suggestion** ("most charge $19 to $49
a month", with Starter, Pro and Business plans) and **demand vs supply**. Ideas with high demand and few or cheap
competitors get a **🎯 sweet spot** chip; sort by it or use **Sweet spots only**. See
[How ideas are ranked](how-ranking-works.md#price-suggestion-and-demand-vs-supply).

## Money proof

**Details** shows a **Money proof** section with badges, strongest first: **Verified** (green; revenue verified by
TrustMRR, needs your key), **Listed price** (blue; a competitor's price from Check competitors, or a paid App Store
app), **Paid to build** (orange; a budget in an Upwork job post) and **Claimed** (grey; a founder's own revenue
post). The card shows the strongest one. They raise the Money rating, Verified most and Claimed least (see
[How ideas are ranked](how-ranking-works.md#money-proof)). Settings → **Money proof: TrustMRR** takes the key and
can delete the key and all TrustMRR data again.

## Check competitors

**Competitors** on a card (or **Check competitors** in Details) looks for products that already do what the idea
asks for. It takes the idea's main words (for example "invoice reminders") and runs:

- 3 Brave searches: "invoice reminders software", "… pricing" and "… alternatives". Only the search results are
  read (title, link, snippets); the competitors' websites are never visited. Names, links and price hints such as
  "$29/mo", "from $9 per user" or "free plan" come from those snippets. Reddit, Quora, LinkedIn and similar sites
  are skipped (they are discussions or people, not products). Comparison pages such as G2 are marked "review site".
- Apple's free iTunes Search API (store country from Settings): apps with their price, star rating and number of
  ratings. Developer names are not kept.

The result is a table, saved with your AI answers, so opening it again costs nothing. **Refresh** searches again
(3 more Brave searches). **Summarise with AI** asks your AI for a short verdict (who sells it, price range, gap,
build / niche down / skip); with Copy to AI the prompt is copied instead. Without a Brave key the web part is
skipped with a message and only the App Store is checked. Same from the terminal: `wouldpay validate ID`.

**Find gaps** (in the competitor table) looks for what people say the top 3 competitors lack: 2 Brave searches each
(`"Name" alternative` and `"Name" missing OR "wish it had" OR "doesn't support"`), so 6 searches per click. Only
search snippets are read, never the sites; sentences with a complaint word ("doesn't support", "wish it had",
"too expensive", "can't"…) are listed per competitor. Saved; click again to search again. Profiles of people
(LinkedIn and similar) are skipped. Terminal: `wouldpay validate ID --gaps`.

## What earns

Posts where founders share numbers like "$3k MRR", "180 paying customers" or "sold my SaaS". These are claims
people posted and are not verified. Export as Markdown or CSV.

## Branches

The **Branches** page puts business branches side by side (those that are on, and any branch with tagged
ideas): number of ideas, how many are Growing, sweet spots, **money strength** (the average of each idea's
strongest money proof: Claimed 1, Paid to build 1.5, Listed price 2, Verified 3; 0 when none), the average number
of competitors found (ideas with a saved competitor check), and the top 3 ideas.

Each branch also has a **pain map**: its ideas grouped by the job they are about (bookings and scheduling,
invoices and payments, staff and shifts, customer communication, reviews and marketing, inventory and orders,
compliance and records, reports and data, or Other), as a small bar list; hover a bar for examples. The words for
each job are in `config.py` (`PAIN_JOBS`, with extra words per branch in `BRANCH_JOBS`); the first job whose words
appear wins. Same in the terminal: `wouldpay branches stats`.

## Notebook

Four tabs: **Starred**, **Hidden**, **Paying to get it built** and **Your ideas**.

Starred ideas with a status (looking, validating, building, parked) and notes. Notes save when you click away.
**Validation kit** asks the AI for a weekend MVP scope, landing page text, 5 interview questions, where buyers
hang out and first steps. The notebook is shared with the AI plugins.

Tick 2 to 4 starred ideas and click **Compare** to see scores, ratings (rules and AI), buyers, prices,
competitors and red flags side by side.

The other tabs:

- **Hidden:** everything hidden by you, by a noise filter or by the AI check, with the reason. **Show again**
  brings an idea back for good (filters and the AI won't hide it again).
- **Paying to get it built:** posts where someone wants to pay a developer to build something. If several people
  want the same thing, it may be a product.

### Watching starred ideas

Once a month, during a refresh, **Check competitors** runs again for your starred ideas (up to 10 by default, the
ones checked longest ago first; Settings → "Re-check competitors of starred ideas", `watch_starred = 10`, 0 =
off). Competitors that were not there last time are flagged on the Notebook card ("🏁 2 new competitors since 3
Nov") and in the refresh alert. It costs 3 Brave searches per idea, so up to about 30 a month; the Brave estimate
in Settings includes it. Without a Brave key only the App Store is re-checked.

### Your ideas

Notebook → **Your ideas** keeps idea notes of your own (type them, one per block with an empty line between, or
import a .txt / .md file). They stay on this computer and are part of the backup file. Collected ideas that match
one get a **💡 matches your idea** chip, the note lists them, and a refresh sends an alert the first time a new
match appears. A match needs at least 3 shared words and a word overlap of 0.2 (the same measure grouping uses,
with a lower bar because notes are longer). Same in the terminal: `wouldpay my-ideas list | add TEXT |
import FILE | remove ID`.

## Weekly digest

The top 5 ideas from posts in the last 7 days. Download it or copy it to an AI.

## Refresh data

The **Refresh data** button asks which sources to collect from this time. Tick "Use this selection as my default"
to remember it. Ideas appear while the refresh runs.

**Dates** in the same dialog: **Since last refresh** (the default) only asks for posts newer than the last
download, which is much faster. Once every 7 days it becomes a full refresh by itself, so votes and comments stay
current. **Last 7, 30 or 90 days** collects exactly that period and ignores the cache.

While it runs, the header shows the source and how far it is (for example "Reddit · 5 of 40 · …"), the time
left, and a **Cancel** button. Cancelling keeps the posts downloaded so far. Only searches that will really
run are counted; recently downloaded ones are skipped up front.

Only one refresh runs at a time. If the daily timer, the command line or an AI tool is refreshing, the header
says so (for example "Refreshing (timer) …") and the button waits.

When it finishes, **Details** in the "Done" message (or a click on the header status) shows the report: for
each source the new posts, posts saved, requests, cached searches, errors and seconds.

The header also shows memory: "RAM: app X MB · PC Y GB free". It turns amber below 500 MB free and red below
250 MB. Hover it for the database size, the number of posts and the app's peak memory.

## Sources & import

Post counts per source, file import (CSV, JSON, RSS, text), a box to paste posts, and your RSS feed list.
See [Sources and import](sources.md).

Imports have an optional **Business branch** picker, and **Your sources by business branch** lets you attach each of
your own feeds and web searches to a branch. Their ideas then show under that branch in the Branch filter (see
[Your own sources in a branch](branches.md#your-own-sources-in-a-branch)).

**Recent refreshes** lists the last 10 runs (from any program) with their report.

**Clean up** keeps the database small: delete posts older than the longest time window (365 days by default),
delete one source's posts, or delete all downloaded posts (imports are kept). The database is compacted
afterwards. Posts behind starred ideas or saved AI answers are always kept. It is off while a refresh runs.
The same is available as `wouldpay clean` (see [CLI](cli.md)).

## Settings

Saved to `~/.config/wouldpay/config.toml` (keys go to `keys.toml`). From top to bottom:

- **AI for the Analyze buttons:** Claude Code, Codex CLI, Gemini CLI or Copy to AI, and how many ideas "AI check"
  looks at.
- **Your profile:** skills, interests and hours per week (used for the Fit rating).
- **Sources:** which sources are on by default, and the time window (last N days).
- **Noise filters:** each one can be switched off.
- **Watch words and alerts:** your watch words, with a branch picker next to each saved word ("only in" those
  branches); the **alerts** switch (Growing, new money proof, your-idea matches, new competitors); the number of
  starred ideas whose competitors are **re-checked monthly** (0 = off); and the optional daily refresh.
- **Source settings:** Reddit, Stack Exchange, GitHub, dev.to, Bluesky and App Store fields.
- **Web search (Brave):** the Brave key, the ready-made searches, your own searches, and the monthly Brave
  estimate (it includes branch packs and the monthly re-check, and turns red above the free credit).
- **Money proof: TrustMRR:** your TrustMRR key, how many startups are stored, and a button that removes the key
  and deletes all TrustMRR data.
- **Business branches:** the general branch (Software, AI and automation) and the packs, each with a switch; a
  warning when nothing at all would be searched; delete buttons for your own packs; **Build with AI** for a new
  pack. See [Business branches](branches.md).
- **Backup and restore:** one file with your notebook, notes, hidden list, AI answers, your own ideas and imports.

# Business branches

A **branch** is a pack of searches and words for one kind of business. Branches decide what is searched beyond
your general settings, and they tag ideas so you can filter by branch, compare branches and limit watch words.

Switch them on in Settings → **Business branches**, or with `wouldpay branches on ID` / `off ID`
(`wouldpay branches` lists them with the Brave estimate). Settings file: `branches = ["software-ai", "restaurants"]`.

## The branches

| Branch | id | On by default |
| --- | --- | --- |
| Software, AI and automation (the general branch, see below) | `software-ai` | yes |
| Restaurants and cafes | `restaurants` | no |
| Real estate | `real-estate` | no |
| Clinics (medical and dental practices) | `clinics` | no |
| Salons and beauty | `salons` | no |
| Trades (plumbers, electricians, HVAC) | `trades` | no |
| Bookkeeping and accounting | `bookkeeping` | no |
| Law firms | `law` | no |
| Fitness studios and trainers | `fitness` | no |
| E-commerce shops | `ecommerce` | no |
| EU (rules and cross-border: GDPR, EU VAT, e-invoicing) | `eu` | no |
| Tutoring and education | `tutoring` | no |
| Your own packs (Build with AI, see below) | your choice | on when saved |

The app reads English only; there are no local-language packs.

## What a pack adds

For the sources you have ticked, a pack adds:

- up to 4 **Reddit communities**, searched only through Brave (`site:reddit.com/r/<community> "is there" app OR
  software OR tool`). Reddit itself is never contacted.
- a few extra **web searches** (Brave), 1 to 2 **Stack Exchange** and **Hacker News** searches, and 1 to 3
  **App Store** search terms (low-star reviews), plus optional RSS feeds.
- **keywords:** ideas whose title or text uses one of them (as a whole word), or that come from one of the pack's
  communities, are tagged with the branch (🏷 chip). Filter with **Branch** on the Ideas page, or
  `wouldpay ideas --branch trades`.

Pack searches run **at most once a week** (cached for 7 days, also for the free sources). Communities plus web
searches are at most 6, so a pack costs at most about 26 Brave searches a month (the EU pack about 17).

## The general branch: Software, AI and automation

The rule is simple: **the general searches belong to the general branch.**

- While it is on (the default), everything you set per source runs: the subreddit groups, the Hacker News,
  Stack Exchange, GitHub, dev.to, Bluesky and App Store searches, the ready-made and your own web searches, and the
  feeds. On top come its own weekly AI searches: r/ChatGPT, r/AI_Agents, r/LocalLLaMA, r/automation and r/nocode
  (through Brave only), one more web search, and the Hacker News phrases "AI tool for" and "AI agent for". Its
  keywords (AI, ChatGPT, LLM, GPT, Claude, AI agent, prompt, workflow automation, Zapier, n8n, no-code…) tag ideas
  with this branch.
- Switch it **off** to search only the packs you pick (for example only Restaurants). The per-source settings are
  kept, just not used, until you switch it on again. The sources you tick still decide where the packs search.
- If it is off and no other pack is on, a refresh collects nothing; Settings shows a warning and the refresh
  report says so.

Settings files from before the general branch existed keep the general searches on: a file without `branches`,
or with a `branches` list saved before, gets `software-ai` added. New files carry `branches_version = 2`, so
switching it off sticks. Pack ids that no longer exist are ignored quietly.

## Your own pack (Build with AI)

Type a branch name (for example "dog groomers") and click **Build with AI**. Your own AI tool (Claude Code, Codex
or Gemini CLI, locked down as usual; or Copy to AI, where you paste the reply) drafts the pack as JSON. The app
checks it strictly (known keys only, real community names, at most 4 communities, at most 6 communities plus web
searches, 3 App Store terms and 25 keywords, no web addresses) and shows it for you to edit. Nothing is saved
until you click **Save pack**; it is then stored in `config.toml` under `[custom_branches.<id>]` and switched on.
A broken hand-edited pack is skipped, never fatal.

## Your own sources in a branch

- **Imports:** pick a branch next to the file upload or the paste box on Sources & import, or use
  `wouldpay import FILE --branch restaurants`. Every imported post gets that branch.
- **Your own feeds and web searches:** Sources & import → **Your sources by business branch** has a branch
  picker for each one. Settings file: a `[source_branches]` table, `"https://forum.example/feed" = "restaurants"`
  (feed URL or search text = branch id).
- **Your own packs** can hold feeds (`feeds = [["label", "https://…"]]`) and web searches (`web`).

Posts from these sources carry a `branch:<id>` tag, so their ideas show under that branch as well as ideas
matched by keywords. A post found again by another search keeps its tag; posts found by a pack's own searches are
tagged with the pack too. **Sources you attached are always collected** (when their source type, such as RSS
feeds or Web search, is ticked), even when that branch or the general branch is off; switching a branch off only
stops the pack's own searches.

## Branches page and pain map

The **Branches** page (`wouldpay branches stats`) puts branches side by side: ideas, Growing, sweet spots, money
strength, competitors found and top 3 ideas, plus a **pain map** of the jobs the branch's ideas are about. See
[Using the web app](web-app.md#branches).

## Watch words per branch

A watch word can count only in some branches (Settings → Watch words, or `wouldpay watch add no-show --branch
clinics,salons`). See [How ideas are ranked](how-ranking-works.md#step-6-rising-trends-alerts-watch-words).

## Brave searches a month

See the [budget in Sources](sources.md#brave-budget): with all 19 ready-made searches, a daily refresh, the
general branch and the monthly re-check of starred ideas, about **626** a month; about **652** with one more pack.

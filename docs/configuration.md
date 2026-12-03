# Settings

Settings live in `~/.config/wouldpay/config.toml`. Create it with `wouldpay init-config`, edit it in the
web app (Settings page) or any text editor. Delete a line to go back to the default.

| Key | Default | Meaning |
| --- | --- | --- |
| `days` | 30 | look at posts from the last N days |
| `proof_days` | 365 | time window for revenue stories |
| `top_n` | 20 | default list size |
| `cache_hours` | 6 | reuse downloaded data for this long |
| `appstore_days` | 365 | time window for App Store reviews |
| `reddit_interval` | 6.0 | seconds between Reddit requests (keep 6 or more) |
| `count_comments_for_top` | 30 | read comments of this many top posts for the "me too" counter (0 = off) |
| `sources` | all except `reddit` and `search` | sources to collect from: reddit, hn, stackexchange, github, devto, search, bluesky, appstore, feeds |
| `se_sites`, `se_phrases` | softwarerecs, superuser, webapps; … | Stack Exchange sites and searches |
| `github_queries`, `github_min_reactions` | "feature request", …; 10 | GitHub issue searches |
| `devto_tags` | saas, sideprojects, … | dev.to tags |
| `web_presets` | all | ready-made Brave web searches that are on (Reddit, Quora, Indie Hackers, Product Hunt, HubSpot, G2, Capterra, Trustpilot, Chrome Web Store, Upwork; see [Sources](sources.md#web-search)) |
| `web_queries` | [] | your own extra Brave web searches |
| `branches` | ["software-ai"] | branch packs that are on. `software-ai` (Software, AI and automation) is the general branch: while it is on, all the per-source searches in this table run; switch it off to search only other packs. Others: restaurants, real-estate, clinics, salons, trades, bookkeeping, law, fitness, ecommerce, eu, tutoring, or your own (see [Business branches](branches.md)) |
| `[source_branches]` | none | your own feeds (URL) or web searches (text) attached to a branch: `"https://…/feed" = "restaurants"`. Their posts are tagged with that branch and collected even if the branch is off |
| `branches_version` | 2 | written by the app; older files get `software-ai` switched on once |
| `[custom_branches.<id>]` | none | your own packs (label, subreddits, web, se_phrases, hn_phrases, appstore_terms, keywords, feeds); made with Build with AI in Settings |
| `feeds` | [] | your own RSS / Atom feed URLs |
| `feed_presets` | all except Lobsters (all posts) | suggested feeds that are on (tool forums, WordPress plugin reviews, developer communities) |
| `bluesky_queries` | "is there a tool", "I'd pay for", … | Bluesky searches |
| `appstore_terms`, `appstore_apps_per_term` | invoice, crm, scheduling, …; 3 | kinds of apps whose 1 to 3 star reviews are read, and how many apps per kind |
| `appstore_country` | "us" | App Store country (also used by Check competitors) |
| `appstore_days` | 365 | App Store reviews stay in the ranking this long |
| `hn_interval`, `reddit_interval` | 1.0, 6.0 | seconds between Hacker News / Reddit requests |
| `theme` | "dark" | dark or light (the sun/moon button in the header) |
| `github_labels` | `enhancement,feature,"feature request"` | GitHub issues must have one of these labels (empty = any) |
| `github_skip_bugs` | true | leave out issues labelled `bug` |
| `watch_starred` | 10 | once a month, re-run Check competitors for up to this many starred ideas and flag new competitors (3 Brave searches each; 0 = off) |
| `growing_alerts` | true | desktop alert after a refresh when an idea newly turns Growing or gets new money proof |
| `watch_words` | [] | notify me when a new post mentions one of these |
| `[watch_branches]` | none | limit a watch word to branches: `"no-show" = ["clinics", "salons"]`. Words not listed count everywhere; old `watch_words` lists need no change |
| `daily_refresh`, `daily_time` | false, "08:00" | optional automatic daily refresh (set it in the web app or with `wouldpay schedule`) |
| `ai_check_top` | 20 | how many top ideas "AI check" looks at |
| `[filters]` | all true | noise filters: bug_report, personal_help, answered, article, self_promo, product_support, too_short, hiring, no_wish, duplicates |
| `ai_provider` | "claude" | claude, codex, gemini or copy |
| `ai_timeout` | 240 | seconds before an AI request is stopped |
| `port` | 8765 | web app port |
| `proof_subreddits` | SaaS, SideProject, … | where revenue stories are searched |
| `search_phrases` | "is there a tool", … | Reddit-wide searches |
| `hn_phrases`, `hn_proof_phrases` | … | Hacker News searches |
| `hn_wish_phrases` | "wish existed", … | searched in Ask HN posts and comments ("what do you wish existed?" threads) |
| `[subreddits]` | startups, marketing, automation, business groups | subreddits to read, by group |
| `[profile]` | skills, interests, hours_per_week | used for the Fit rating and by the AI |

## Advanced: AI commands

To change how an AI tool is started, add for example:

```toml
[ai_commands]
claude = ["claude", "-p", "--output-format", "text", "--tools", "", "--strict-mcp-config", "--model", "sonnet"]
```

The prompt is sent on standard input. Keep the safety flags (see [AI analysis](ai.md)).

## API keys

Keys live in `~/.config/wouldpay/keys.toml` (only you can read it), for example `brave_api_key = "..."` and
`trustmrr_api_key = "..."`. The web app writes it for you. Environment variables `BRAVE_API_KEY`,
`TRUSTMRR_API_KEY` and `GITHUB_TOKEN` also work.
[`.env.example`](../.env.example) lists every environment variable WouldPay reads. WouldPay does not load a
`.env` file by itself: run `set -a; source .env; set +a` first. Git ignores `.env` and `keys.toml`.
Old settings files with `reddit_enabled` / `hn_enabled` are converted automatically.

## Where data is stored

`~/.local/share/wouldpay/`:

- `ideas.db`: posts (title, text, score, comment count, date, link), notebook and saved AI answers, the
  reports of the last 10 refreshes, and which refresh is running right now (so two can't run at once)
- `backups/`: daily copies of `ideas.db` (see below)
- `digests/`: weekly digest files
- `ui.log`, `ui.pid`: web app log and process id
- `mcp_token`: the secret path for MCP web mode
- `briefs/`: "start building" briefs

The daily refresh, when on, is two small files in `~/.config/systemd/user/` (`wouldpay-refresh.timer` and
`.service`). Turning it off removes them.

Set `WOULDPAY_HOME` to use another folder.

## Database backups

After every refresh that was not cancelled, WouldPay copies `ideas.db` to `backups/ideas-YYYY-MM-DD.db` (once a
day; a later refresh that day does nothing). The copy is made with SQLite's own backup, so it is safe while the
web app runs. The newest 7 copies are kept, plus the newest copy of each of the last 4 weeks that have one; older
ones are deleted. A failed backup only writes a warning and never stops a refresh.

- `wouldpay backup` makes today's copy now and shows its path and size; `wouldpay backup --list` lists them.
- `wouldpay backup FILE` still saves only your own data (notebook, notes, hidden list, AI answers, imports) as JSON.

To restore a copy: stop the web app (`wouldpay stop`) and any refresh, copy the backup over
`~/.local/share/wouldpay/ideas.db`, delete `ideas.db-wal` and `ideas.db-shm` next to it, then start the app again.

## How often data is downloaded

These are fixed, not settings:

- A normal refresh only asks for posts since each search's last good download, plus 1 day of overlap.
- Every 7 days a refresh is a full one (each source's whole time window), so votes and comments stay current.
- Only one refresh runs at a time. If a refresh's program stops sending signs of life for 15 minutes, or the
  program is gone, the next refresh takes over.
- The last 10 refresh reports are kept.

To shrink `ideas.db`, use the Clean-up box on **Sources & import** or `wouldpay clean` (see [CLI](cli.md)).

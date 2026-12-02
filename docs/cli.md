# Command line reference

```text
wouldpay refresh [--days N | --full] [--force] [--sources a,b] [--notify-watch]
                                           download new posts (6 hour cache), then show a per-source report
wouldpay refresh-log [--last] [--details] [--top N]   the last 10 refreshes and what each source did
wouldpay clean --old | --source NAME | --all-downloaded [--yes]   delete posts, then shrink the database
wouldpay sources                           list sources, on/off and post counts
wouldpay import FILE... [--label NAME] [--branch ID]
                                           import CSV / JSON / RSS / text files (- = standard input), optionally into a branch
wouldpay ideas [options]                   ranked ideas as Markdown (default) or CSV
    --category marketing|automation|sales|ecommerce|finance|developer|operations|<type>
    --source reddit|hn|stackexchange|github|devto|search|feed|import   --query TEXT   --days N   --top N
    --sort score|ai|newest|rising|growing|demand|money|gap|effort|reach|fit   --hide-flagged   --watch   --rising
    --trend growing|steady|fading          only ideas with this 8-week trend
    --sort sweet_spot  --sweet-spot        demand vs supply (ideas with a competitor check)
    --branch PACK                          only ideas of one business branch (restaurants, trades, …)
wouldpay branches [on|off ID...]           business branch packs: list them with the Brave estimate, or switch on/off
wouldpay branches stats                    branch dashboard: ideas, growing, money strength, top 3 and pain map
    --md FILE   --csv FILE   --refresh
wouldpay my-ideas [list|add TEXT|import FILE...|remove ID...]   your own idea notes and the ideas that match them
wouldpay proof [--topic T] [--top N] [--md FILE] [--csv FILE]
wouldpay digest [--notify] [--quiet]       top 5 from the last 7 days, saved to ~/.local/share/wouldpay/digests
wouldpay analyze [IDEA_ID] [--kit] [--provider claude|codex|gemini] [--again]
wouldpay copy-prompt [--category C] [--top N] [--out FILE]
wouldpay notebook list | star ID | unstar ID | note ID [--text T] [--status looking|validating|building|parked]
wouldpay hide ID [--reason TEXT]          hide an idea (stays hidden after refreshes)
wouldpay unhide ID                         show it again
wouldpay hidden                            list hidden ideas and why
wouldpay hiring                            posts where people want to pay to get something built
wouldpay check [--top N] [--provider P]    AI re-scores the top ideas and hides non-ideas
wouldpay validate ID [--refresh] [--terms "words"] [--json] [--ai] [--provider P] [--gaps]
                                           check competitors: 3 Brave searches + App Store apps with prices (saved)
wouldpay brief ID [--out FILE]             write a "start building" brief
wouldpay search TEXT                       search every collected post
wouldpay watch list|add|remove [WORDS...] [--branch clinics,salons]
                                           watch words (notified on refresh), optionally only in some branches
wouldpay schedule [--daily HH:MM | --off]  optional automatic daily refresh (systemd user timer)
wouldpay backup [--list]                   copy the database to backups/ now (also after each refresh)
wouldpay backup FILE / restore FILE        save or load notebook, notes, hidden list, AI answers, imports
wouldpay ui [--port N] [--no-browser]      start the web app
wouldpay dev [--port N] [--no-browser]     web app that restarts itself when source files change or are added
wouldpay stop                              stop the web app
wouldpay mcp [--transport stdio|http] [--port N]
wouldpay init-config [--overwrite]         write ~/.config/wouldpay/config.toml
```

## Refresh

By default `wouldpay refresh` only asks each source for posts **since its last good download** (plus one day
of overlap, so nothing is missed). Once every 7 days it does a **full** refresh instead, so vote and comment
counts stay current. Anything downloaded in the last 6 hours (`cache_hours`) is reused.

- `--full` collects each source's whole time window now.
- `--days N` collects exactly the last N days (1 to 365) and ignores the cache. It does not count as the
  weekly full refresh.
- `--force` ignores the cache and does a full refresh.

Only one refresh runs at a time. If the web app, the daily timer or an AI tool is already refreshing,
`wouldpay refresh` says who started it and stops (exit code 1). Press **Ctrl+C** to stop a refresh early:
the posts downloaded so far are kept and the partial report is saved (exit code 130).

While it runs, the progress line shows the source, how far it is in that source and the time left, for example
`Hacker News · 3 of 12 · Hacker News 'is there a tool' · about 2 min left`. At the end you get a table:

```text
Source          New  Saved  Requests  Cached  Errors  Seconds
-------------------------------------------------------------
Hacker News      14    212        12       0       0     18.4
GitHub            3     41         6       0       1      9.2
-------------------------------------------------------------
Total            17    253        18       0       1     27.6
```

**New** is posts never seen before, **Saved** is new plus updated, **Cached** is searches skipped because
they were downloaded recently.

`wouldpay refresh-log` lists the last 10 refreshes (from the web app, the command line, the daily timer or an
AI tool) with their status: ok, warnings (some errors), cancelled or failed. `--last` shows the newest one
with its table and errors, `--details` shows the table for every run.

## Clean up

`wouldpay clean` keeps the database small. Pick one:

- `--old`: downloaded posts older than the longest time window (`days`, `proof_days` and `appstore_days`,
  so 365 days by default). They are never shown anyway.
- `--source NAME`: every post from one source (reddit, hn, stackexchange, github, devto, bluesky, appstore,
  search or feed). Its download cache is cleared too, so the next refresh collects it again.
- `--all-downloaded`: every downloaded post. Imported posts stay.

Without `--yes` it only says what would be deleted. Posts behind a starred idea or a saved AI answer are
always kept, and so are your notebook, notes and hidden list. Afterwards the database file is compacted.
It refuses to run while a refresh is running.

Idea ids look like `reddit:1abc2de`, `hn:41234567`, `se:softwarerecs:123`, `gh:owner/repo#45` or `import:…`. They appear in CSV exports, the notebook and the plugins.

## Scheduled weekly digest (optional)

Run `crontab -e` and add a line to refresh and get a desktop notification every Monday at 9:00:

```cron
0 9 * * 1 DISPLAY=:0 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus $HOME/.local/bin/wouldpay digest --refresh --notify --quiet
```

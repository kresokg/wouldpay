# Troubleshooting

| Problem | Fix |
| --- | --- |
| "Reddit refused access" | Reddit closed its RSS feeds and new API access in late 2026, so direct reading is usually refused. Untick Reddit (direct) in Settings, tick Web search and add a free Brave key: it finds Reddit posts without contacting Reddit. See [Sources](sources.md#reddit). Do not lower `reddit_interval`. |
| "max clients have been reached" on reddit.com/prefs/apps | Reddit no longer gives out new API apps (since 31 Oct 2026). Use Web search instead. |
| Refresh is slow | Hacker News is fetched first and takes under a minute; ideas appear while the refresh runs. Reddit is slower on purpose (one request every 6 seconds, about 5 to 8 minutes on the first run). Later runs use the cache. Set `count_comments_for_top = 0` to skip the "me too" counter. |
| No ideas after refresh | Check the time window (`days`), and remove filters. Ideas need a software-related problem in the post. |
| Desktop icon does nothing | Right-click it and choose **Allow Launching**. Check `~/.local/share/wouldpay/ui.log`. |
| `wouldpay: command not found` | Log out and back in so `~/.local/bin` is on your PATH, or run `~/.local/bin/wouldpay`. |
| Port 8765 is busy | Set `port = 8770` in the settings file. |
| "Claude Code is not installed" | Install the Claude Code CLI, or the app uses the copy bundled with the Claude desktop app. Otherwise choose another AI or **Copy to AI** in Settings. |
| "installed but not signed in" | Open a terminal, run `claude` (or `codex` / `gemini`) once and sign in with your subscription. |
| AI reply "did not contain JSON" | Click **Ask AI again**. Some models add chatter; the app strips most of it. |
| A CLI changed its flags | Override the command in `[ai_commands]`, see [configuration](configuration.md). |
| Python 3.14 install fails on a library | Run `PYTHON=python3.13 ./scripts/install.sh` (or 3.12). |
| Plugin cannot find `wouldpay` | Use the full path `~/.local/bin/wouldpay` in the plugin's MCP config. |
| A source shows 0 posts | Check it is ticked in Settings. Web search needs a Brave key; RSS needs at least one feed. A source that fails 3 times is skipped for that run; see `ui.log`. |
| GitHub source is slow | It waits 7 seconds between searches. Set a `GITHUB_TOKEN` environment variable (a token with no scopes is enough) to make it faster. |
| Import says 0 posts | Text needs an empty line or `---` between posts; CSV needs a `title` or `text` column. Use the CSV template. |
| An idea I want disappeared | Check **Notebook → Hidden**: a noise filter or the AI check may have hidden it. Click **Show again**, or switch that filter off in Settings. |
| Daily refresh does not run | Run `systemctl --user status wouldpay-refresh.timer`. Turn it off and on again in Settings. It needs you to be logged in (or `loginctl enable-linger $USER`). |
| No desktop notification for watch words | Notifications use `notify-send` (package `libnotify-bin`). They only fire for posts that are new in that refresh. |

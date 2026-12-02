# Plugins: Claude Code, Gemini CLI, Codex and ChatGPT

All plugins use the same **MCP server** (`wouldpay mcp`), so they share data and the notebook with the web app.
Install the app first (`./scripts/install.sh`) so the `wouldpay` command exists.

## Tools the AI gets

| Tool | What it returns |
| --- | --- |
| `find_ideas(category, days, limit, source, sort_by, query, trend, branch)` | Short ranked list, about 100 to 150 tokens per idea. `sort_by="growing"` or `trend="growing"` for ideas talked about more and more (8-week trend), `branch="salons"` for one business branch |
| `find_proof(topic, limit)` | Claimed revenue posts |
| `get_idea(idea_id)` | Full detail for one idea (post text, top comments, competitors) |
| `save_idea(idea_id, note, status)` | Stars an idea in the shared notebook |
| `list_notebook()` | Your starred ideas |
| `build_brief(idea_id)` | A "start building" brief in Markdown |
| `check_competitors(idea_id, refresh, terms)` | Competitor names, links and price hints from 3 Brave searches, plus App Store apps with prices and rating counts. Saved, so asking again is free; `refresh` searches again. Not in read-only web mode (it spends Brave credit) |
| `find_gaps(idea_id, refresh)` | Complaints about the top 3 competitors from search snippets (6 Brave searches, saved) |
| `hide_idea(idea_id, reason)` | Hides an idea (the user can bring it back in the web app) |
| `refresh_data(force, sources, days, full)` | Downloads new posts since the last refresh (or the last `days` days, or a `full` refresh), optionally only from some sources, e.g. `["hn", "github"]` (slow, several minutes). Returns a per-source report. If another refresh is running it returns `busy` and downloads nothing |

Results are capped (top 20 by default) to keep token use low. A full `/ideas` run is roughly 10,000 to 20,000
tokens.

## Claude Code

The repository is a plugin marketplace. In Claude Code:

```
/plugin marketplace add ~/Projects/wouldpay
/plugin install wouldpay@wouldpay
```

(From GitHub instead of a local folder: `/plugin marketplace add kresokg/wouldpay`.)

Commands:

- `/ideas [category]`: top ideas with idea cards
- `/proof [topic]`: what is earning and lessons from it
- `/validate "your idea"`: checks an idea you already have
- `/save-idea <id> [note]`: saves to the notebook

The plugin also adds a **judge-ideas** skill with the rules for judging ideas. You can just ask in plain words,
for example "find marketing automation ideas people would pay for this month".

Claude Desktop: add the server in Settings → Developer → Edit config:

```json
{ "mcpServers": { "wouldpay": { "command": "/home/YOU/.local/bin/wouldpay", "args": ["mcp"] } } }
```

## Gemini CLI

```bash
gemini extensions install ~/Projects/wouldpay/integrations/gemini
```

This adds the MCP server, `GEMINI.md` with the judging rules, and the commands `/ideas`, `/proof` and `/validate`.
(Use `gemini extensions link` instead of `install` if you want edits in the folder to apply immediately.)

## Codex CLI (ChatGPT plan)

1. Add the server to `~/.codex/config.toml` (see `integrations/codex/config.toml.example`):

   ```toml
   [mcp_servers.wouldpay]
   command = "wouldpay"
   args = ["mcp"]
   ```

2. Optional: copy the judging rules and the prompt:

   ```bash
   cp integrations/codex/AGENTS.md ~/.codex/AGENTS.md          # or append to your existing file
   mkdir -p ~/.codex/prompts && cp integrations/codex/prompts/ideas.md ~/.codex/prompts/
   ```

   Then use `/prompts:ideas marketing` in Codex.

## ChatGPT app (optional, advanced)

The ChatGPT app can only reach MCP servers by web address, not programs on your PC. To connect it:

1. Start the server in web mode: `wouldpay mcp --transport http`. It prints a local address with a secret
   path, for example `http://127.0.0.1:8766/mcp/AbC123…`. Web mode exposes **read-only tools only**.
2. Open a tunnel, for example with Cloudflare: `cloudflared tunnel --url http://127.0.0.1:8766`.
3. In ChatGPT, enable developer mode for connectors and add a connector with the tunnel address plus the same
   secret path (`https://xxxx.trycloudflare.com/mcp/AbC123…`), no authentication.

Anyone with the full address can read your idea list while the tunnel runs, so keep it secret and stop the tunnel
(Ctrl+C) when done. To make a new secret, delete `~/.local/share/wouldpay/mcp_token`.

## Changing the judging rules

Edit `src/wouldpay/ai/judge.md`, then run `python scripts/sync_instructions.py`. It rewrites the Claude Code
skill, `GEMINI.md` and `AGENTS.md` from that one file.

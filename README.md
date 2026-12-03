# WouldPay

_Formerly “Reddit Ideas”. The command is now `wouldpay`._

Find **software, marketing and automation ideas that people would actually pay for**, by reading public posts on
Reddit (through web search), Hacker News, Stack Exchange, GitHub issues, dev.to, Bluesky, App Store reviews, RSS feeds (with ready-made suggestions you can switch on and off), web search and your own imports.
You pick which sources to use. Everything runs locally on your computer.

![A quick tour of the WouldPay web app: Ideas, Branches, What earns and Notebook](docs/media/pages-tour.gif)

<sub>Screenshots and recordings use made-up demo posts. Product names like ReportPilot and DashDeck are invented.</sub>

- **Money first.** Ideas rank higher when people say they'd pay, already pay for a worse tool, or lose time every week.
  **Money proof** adds evidence by trust level: verified revenue (TrustMRR, your key), listed competitor prices,
  budgets people posted to get it built, and claimed revenue.
- **A brain that explains itself.** Each idea gets six 1 to 5 ratings (Demand, Money, Competition gap, Build ease,
  Reach, Fit with you), likely buyers, price anchors, competitor complaints, workarounds and red flags, plus an
  8-week **trend** (Growing, Steady or Fading).
- **Check competitors in one click.** Who already sells it and at what price (search snippets and the App Store,
  sites are never visited), a **price suggestion** with plan tiers, a **sweet spot** badge for high demand with
  few or cheap competitors, and a **gap finder** for what the competitors lack.
- **Business branches.** Packs for restaurants, real estate, clinics, salons, trades, bookkeeping, law firms,
  fitness, e-commerce, tutoring and the EU, plus your own (drafted by your AI). The general **Software, AI and
  automation** branch is on by default. A **Branches** page compares them, with a pain map per branch.
- **Less noise.** Bug reports, tutorials, self-promotion and one-person tech questions are filtered out; hide
  anything else with one click. An optional **AI check** re-scores the top ideas and must quote proof of money.
- **Keeps watch for you.** Alerts when an idea starts Growing or gets new money proof, watch words (per branch if
  you like), a monthly competitor re-check of starred ideas, and **your own ideas** matched against new posts.
- **Use it your way.** A modern local web app with a desktop shortcut, a command line tool, and plugins for
  Claude Code, Gemini CLI, Codex and the ChatGPT app.
- **Optional AI** through the subscriptions you already have (Claude Code, Codex CLI, Gemini CLI). No API keys.
- **Private by design.** Only public posts, read slowly. No usernames or profile data are ever stored. English only.

## See it

| | |
| --- | --- |
| ![Ideas page with idea cards, scores and ratings](docs/media/ideas.png) | ![Details of one idea: why it ranks, buyers, prices and money proof](docs/media/details.png) |
| **Ideas:** each card is one idea, with a score out of 100 and six ratings. | **Details:** why it ranks, likely buyers, workarounds, price anchors and money proof. |
| ![Competitors dialog with prices and a price suggestion](docs/media/competitors.png) | ![The ranked ideas in the terminal](docs/media/terminal-ideas.png) |
| **Competitors:** who already sells it, at what price, and a suggested price. | **Terminal:** the same ranking with `wouldpay ideas`. |

More screenshots and a walk through every page: [Screenshots and tour](docs/screenshots.md).

## Install (Ubuntu)

```bash
git clone https://github.com/kresokg/wouldpay.git ~/Projects/wouldpay
cd ~/Projects/wouldpay
./scripts/install.sh
```

Then open **WouldPay** from your desktop or the app menu. Click **Refresh data** once; the first run takes a
few minutes because requests are spaced out politely.

## Quick tour

| Where | What you get |
| --- | --- |
| Web app → Ideas | Idea cards with score, ratings, reasons, 8-week trend, branch and sweet-spot chips, filters (branch, trend, sweet spots), sort, export, AI card, Copy to AI |
| Idea card → Competitors | Who already sells it and at what price, a price suggestion with Starter / Pro / Business tiers, Find gaps (what competitors lack), Summarise with AI; saved |
| Idea → Details | Everything the brain found, plus Money proof (verified, listed price, paid to build, claimed) |
| Web app → What earns | Claimed revenue posts (MRR, customers, sold) |
| Web app → Branches | Branches side by side (ideas, growing, money strength, competitors, top 3) with a pain map |
| Web app → Notebook | Starred ideas with notes and a monthly competitor re-check, compare, Hidden list, "Paying to get it built", Your ideas |
| Web app → Sources & import | Post counts per source, import files or pasted text, RSS feeds, and your own sources attached to a branch |
| Web app → Weekly digest | Top 5 opportunities from the last 7 days |
| Settings → Business branches | The general Software, AI and automation branch (on), niche packs and the EU pack (off), Build with AI for your own |
| Settings → Watch words and alerts | Watch words (per branch), alerts for Growing ideas, new money proof, your-idea matches and new competitors |
| `wouldpay ideas --branch trades --sort growing` | The same ranking in the terminal, Markdown or CSV |
| `wouldpay validate ID --gaps` | Check competitors and find gaps from the terminal |
| `wouldpay branches` / `wouldpay branches stats` | Packs on/off with the Brave estimate / the branch dashboard |
| `wouldpay my-ideas add "…"` | Your own idea notes and the collected ideas that match them |
| Claude Code `/ideas`, `/proof`, `/validate` | Chat with the tool; your AI writes the idea cards |

## Documentation

- [Getting started](docs/getting-started.md)
- [Screenshots and tour](docs/screenshots.md)
- [Using the web app](docs/web-app.md)
- [Sources and import](docs/sources.md)
- [Business branches](docs/branches.md)
- [How ideas are ranked (the brain)](docs/how-ranking-works.md)
- [AI analysis](docs/ai.md)
- [Plugins: Claude Code, Gemini CLI, Codex, ChatGPT](docs/plugins.md)
- [Command line reference](docs/cli.md)
- [Settings](docs/configuration.md)
- [Privacy, safety and data rules](docs/privacy-and-safety.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Developing](docs/developing.md)

## Third-party services

WouldPay ships with no API keys and no data. You bring your own Brave Search key (and, if you want verified
revenue, your own TrustMRR key) and must follow those services' terms. TrustMRR data must never be republished:
the app keeps it on your computer only. App Store lookups use Apple's public iTunes Search API, with no key.
Details in [Privacy, safety and data rules](docs/privacy-and-safety.md#third-party-services).

## License

MIT, see [LICENSE](LICENSE).

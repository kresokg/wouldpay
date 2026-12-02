# Sources and import

WouldPay can collect posts from several open sources. You choose which ones to use.

| Source | What it reads | Needs |
| --- | --- | --- |
| Reddit (direct) | Public subreddit posts and searches | Nothing, but usually refused now (see below). Off by default |
| Hacker News | Ask HN, Show HN and comments, plus "what do you wish existed" threads (open Algolia API) | Nothing |
| Stack Exchange | "Is there a tool…" questions on Software Recommendations, Super User and Web Apps | Nothing |
| GitHub issues | Popular feature requests on public repos (10+ reactions by default) | Nothing; a `GITHUB_TOKEN` environment variable makes it faster |
| dev.to | Top articles by tag (SaaS, side projects, automation…) | Nothing |
| Bluesky | Public posts matching searches like "is there a tool" and "I'd pay for" (open API) | Nothing |
| App Store reviews | 1 to 3 star reviews of the top apps for kinds of apps you pick (invoice, CRM…) | Nothing; Apple's feed is sometimes empty for an app, so a refresh can find fewer reviews |
| Web search | Ready-made searches for Reddit, Quora, Indie Hackers, Product Hunt, the HubSpot community, G2, Capterra, Trustpilot, the Chrome Web Store and Upwork jobs, plus your own. Found through Brave Search, without contacting those sites. **The way to get Reddit posts now** | A free Brave Search API key (off until you add one) |
| RSS feeds | Suggested feeds you switch on, plus any RSS or Atom feed you add (forums, blogs, newsletters, subreddit feeds) | Feed URLs |
| Imported | Files or text you import yourself | Nothing |

## Picking sources

- **Web app, one refresh:** click **Refresh data**, tick the sources you want, then **Start**. Tick
  "Use this selection as my default" to remember it.
- **Web app, default:** Settings → "Sources to collect from by default". Each source has its own settings below.
- **Command line:** `wouldpay sources` lists them with on/off and post counts.
  `wouldpay refresh --sources hn,stackexchange,github` collects from only those.
- **Settings file:** `sources = ["hn", "stackexchange", "github", "devto", "feeds"]`.

Ideas from every source are ranked together. Use the **Source** filter on the Ideas page (or `--source`) to see one.

## Bluesky and App Store

Settings → Bluesky and App Store settings: the Bluesky searches, the kinds of apps to read reviews of, how many apps
per kind (3 by default) and the store country (`us` by default). App Store reviews are shown for the last 365 days
(`appstore_days`), because Apple's feed often returns older reviews. Settings file: `bluesky_queries`,
`appstore_terms`, `appstore_apps_per_term`, `appstore_country`.

## Reddit

Reddit closed its public RSS feeds on 13 November 2026 and stopped accepting new Data API access requests on
31 October 2026. Public API access closes for everyone in March 2027. Reddit points developers to Devvit, which
only runs apps inside Reddit, so it can't feed a tool like WouldPay. Creating an app at reddit.com/prefs/apps now
fails (for example "max clients have been reached").

What this means in WouldPay:

- **Reddit (direct)** still tries Reddit's public JSON pages, but most networks are refused. It is off by default.
  When Reddit refuses, it is skipped for 3 hours and the refresh report says to use Web search.
- **Web search** finds Reddit threads (and other forums) through Brave Search with `site:reddit.com` searches,
  without contacting Reddit. You get the title, a few snippets and the link, but no upvote or comment counts.
  The default searches include "is there a tool", "I would pay for", "how do I automate", "alternative to",
  "is there an app", "takes me hours" and a revenue-story search (MRR, "paying customers").
- WouldPay never uses proxies, fake browser headers or other ways around a block.

## Web search

Settings → Web search (Brave) settings has ready-made searches with an on/off switch each (hover one to see the
exact search). All are on by default:

| Group | Searches |
| --- | --- |
| Reddit | "is there a tool", "is there an app", "I would pay for", "how do I automate", "takes me hours", "alternative to", revenue stories (MRR) |
| Q&A and communities | Quora ("is there a tool", "is there software"), Indie Hackers ("is there a tool", revenue stories), Product Hunt ("I wish it"), HubSpot community ("is there a way to") |
| Software reviews | G2 and Capterra ("I wish it had"), Trustpilot ("wish it had" software), Chrome Web Store ("wish it could") |
| Freelance jobs | Upwork job posts about automation and integrations. These are hiring posts, so most go to the Hiring list |

Add your own below the switches, for example `site:example.com "is there a tool"`.

Good to know:

- Only Brave's search results are read (title, a few snippets and the link). G2, Capterra, Trustpilot, the
  Chrome Web Store, Upwork and the others are never contacted, so their scraping rules are respected.
- There are no votes or star ratings in search results, so these posts rank on their words with a neutral
  engagement. The page date from Brave is used when it has one; posts without a date are treated as
  medium-fresh and never make an idea "rising".
- Each search is one request per refresh (searches from the last 6 hours are reused). See the budget below.
- Settings file: `web_presets = [...]` lists the ready-made searches that are on, `web_queries = [...]` your own.

## Business branches

Branch packs (restaurants, salons, trades, the EU pack, your own…) and the general **Software, AI and automation**
branch have their own page: [Business branches](branches.md).

## TrustMRR (verified revenue, optional)

With your own TrustMRR API key (Settings → Money proof, or `trustmrr_api_key` in `keys.toml`, or the
`TRUSTMRR_API_KEY` environment variable), each refresh checks once a week for the top 10 startups by revenue in
about 11 categories (SaaS, AI, marketing, productivity, sales, e-commerce, fintech, developer tools and others,
plus the categories of switched-on branch packs). Only the official list endpoint is used, one request every
6.5 seconds (the standard limit is 10 a minute), and the `X-RateLimit-*` headers are obeyed. The per-startup
detail endpoint is never called. Without a key nothing happens and nothing is shown.

## Brave budget

Brave's free monthly credit covers about **1,000 searches**. With a daily refresh:

| What | Brave searches a month |
| --- | --- |
| All 19 ready-made web searches (once a day) | about 570 |
| Software, AI and automation branch (weekly AI searches) | about 26 |
| Re-checking competitors of up to 10 starred ideas (monthly, 3 each) | up to 30 |
| **Default total** | **about 626** |
| Each extra branch pack (weekly) | about 26 (EU: about 17) |
| Each Check competitors click | 3 |
| Each Find gaps click | 6 |

With the general branch off, the ready-made searches are not run. Settings → Web search shows the estimate for
your choices (red above the free credit), and `wouldpay branches` prints it.

## Web search key

Get a free key at <https://brave.com/search/api/>. Paste it in Settings → Web search (Brave) settings. It is stored in
`~/.config/wouldpay/keys.toml`, readable only by you. You can also set the `BRAVE_API_KEY` environment variable.
Never paste the key into an AI chat.

## Your own sources in a branch

Imports, your own feeds and your own web searches can be attached to a branch: see
[Business branches](branches.md#your-own-sources-in-a-branch).

## Importing

Open **Sources & import** in the web app, or use `wouldpay import FILE... [--label NAME]` (`-` reads standard input).

| Format | How it is read |
| --- | --- |
| CSV / TSV | Columns `title`, `text`, `url`, `score`, `comments`, `date`, `community` (common other names work too). Download the template from the import page. |
| JSON | A list of objects with the same fields, or `{"posts": [...]}`. Reddit and HN JSON exports work. |
| RSS / Atom (`.xml`, `.rss`) | Every item becomes a post. |
| Text (`.txt`, `.md`, pasted) | One post per block, separated by an empty line or `---`. The first line is the title; a link in the block becomes its URL. |

Author or username columns are ignored on purpose. Importing the same post twice does not create a duplicate.

## Adding feeds

**Suggested feeds:** Sources & import → Suggested feeds. Each one has its own on/off switch:

- Tool forums: n8n feature requests, Make community, Shopify community, Bubble ideas
- WordPress plugin reviews: WooCommerce, Yoast SEO, Contact Form 7, Elementor, WPForms, Mailchimp for WP, Jetpack,
  WP Mail SMTP, plus the WooCommerce support forum
- Developer communities: Lobsters "ask" (on) and all of Lobsters (off by default)

In the settings file they are `feed_presets = ["n8n-features", ...]`; an empty list turns them all off.
Zapier, HubSpot, Airtable and Webflow forums don't publish working feeds, so they aren't included.

**Your own feeds:** Sources & import → Your own RSS / Atom feeds. Add URLs and click **Save and fetch now**, or set `feeds = [...]` in the
settings file. Feeds are collected on every refresh while "RSS feeds" is ticked.

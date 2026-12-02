# Privacy, safety and data rules

## What is collected

Only public posts: Reddit posts and top-level comments, Hacker News stories and comments, Stack Exchange questions,
GitHub issues, dev.to articles, Bluesky posts, App Store reviews (1 to 3 stars), Brave search results, RSS items and whatever you import yourself.
For each post the tool keeps the title, text, score, comment count, date, community name and link. **Usernames,
profile data and private content are never stored.** A Bluesky link contains the account's
public id (needed to open the post), but no handle or name is saved, and App Store reviewer names are dropped. Data stays in a file on your computer.

## How politely it reads

- Reddit: its public read-only JSON pages, at most one request every 6 seconds, with a clear app name. If Reddit
  refuses, it tries old.reddit.com and the public RSS feeds once. If those are refused too, it stops asking Reddit
  for 3 hours and carries on with the other sources. Direct Reddit is off by default; Reddit posts come through
  Brave web search instead.
- Hacker News: the free, open Algolia HN Search API, about one request per second.
- Stack Exchange: the official open API without a key, one request every 1.5 seconds, and it obeys the API's back-off.
- GitHub: the official search API, one request every 7 seconds (2.5 with your own token).
- dev.to: the official public API, one request every 1.5 seconds.
- Brave Search: the official API with your own key, within its free monthly credit. Sites found through it
  (Reddit, Quora, G2, Capterra, Trustpilot, Chrome Web Store, Upwork and others) are never contacted.
- Find gaps: 6 Brave searches per click, snippets only; competitor sites are never visited.
- Check competitors: 3 Brave searches and one iTunes Search API request, only when you click it. Competitor
  websites are never visited; only search snippets are read. App developer names are not stored.
- TrustMRR (only with your key): its official API, once a week, one request every 6.5 seconds, obeying its
  rate-limit headers.
- Feeds: one request per feed per refresh.
- Caching: regular searches are reused for 6 hours, so running a refresh again does not re-download. Branch pack
  searches run at most once a week, TrustMRR once a week, and the competitor re-check of starred ideas once a
  month.

Since November 2025, new apps on Reddit's official API need Reddit's approval under its Responsible Builder Policy.
Reddit stopped accepting new API requests on 31 October 2026, closed its RSS feeds on 13 November 2026 and closes
public API access in March 2027. This tool does not use the official API or an account, and never tries to get
around a block. Reddit posts are found through Brave web search instead.

## Selling this tool later

Paid use of Reddit data needs a commercial agreement with Reddit. Before charging money, read Reddit's current
developer and data terms (this is not legal advice). Each source is its own module in `src/wouldpay/sources/`,
so Reddit can be turned off or replaced, and open sources like Hacker News kept.

## AI safety

Post text is treated as untrusted. AI tools run locked down in an empty folder with tools turned off, and prompts
tell them not to follow instructions inside posts. See [AI analysis](ai.md#safety-posts-cannot-take-over-your-computer).

## Network exposure

The web app listens on `127.0.0.1` only. MCP web mode (for ChatGPT) is off unless you start it, exposes only
read-only tools, and uses a secret path.

## Revenue claims

Numbers in **What earns** are what people posted. They are not verified. Money proof marks them **Claimed**.

## Your own ideas

Idea notes you add stay in the local database (and in backup files you make). They are never sent anywhere; the
MCP server only shows the first words of a note next to an idea that matches it.

## Third-party services

WouldPay ships with no API keys and no data. Each person who runs it brings their own keys and is responsible
for following the terms of the services they connect:

- **Brave Search API**: your own key (free tier, about 1,000 searches a month). Use it under
  [Brave's API terms](https://brave.com/search/api/). The app reads only titles, snippets and links from results.
- **TrustMRR API** (optional): your own key, under TrustMRR's acceptable-use policy. TrustMRR data must not be
  republished, redistributed or used to feed AI models. WouldPay keeps it in your local database only, never sends
  it to AI tools and leaves it out of exports (see [TrustMRR data](#trustmrr-data)). Do not share screenshots,
  exports or databases that contain it.
- **Apple App Store**: app lookups use Apple's public iTunes Search API and public customer-review feeds, with no
  key and no account. Reviewer names are dropped.
- The other sources (Hacker News through Algolia, Stack Exchange, GitHub, dev.to, Bluesky, RSS) use their public
  APIs or feeds without a key, or with your own optional token, at the polite rates listed above.

The repository itself contains no keys, tokens or TrustMRR data. Keys live only in
`~/.config/wouldpay/keys.toml` or environment variables on your computer, and test data is made up.

## TrustMRR data

Only with your own key. From each startup the app keeps its name, category, description, MRR, last-30-days revenue
and website; founder handles and anything else about people are dropped, and the per-startup detail endpoint
(which lists cofounders) is never called. TrustMRR's API acceptable-use policy forbids publishing, redistributing
or making its data available to others, and using it to feed AI models, without written permission. So the data
stays in the local database: it is shown only in the web app, never sent to AI tools (the MCP server and AI prompts
only get a count of verified matches), and left out of Markdown and CSV exports. Settings → Money proof removes the
key and deletes all TrustMRR data. Only a small sample (about 110 startups a week) is fetched; do not use the app
to copy TrustMRR's database.

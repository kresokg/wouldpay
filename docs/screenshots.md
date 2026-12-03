# Screenshots and tour

A look at every part of WouldPay. All screenshots and recordings come from the real app, filled with made-up demo
posts. Product names like ReportPilot and DashDeck are invented, and no real usernames appear anywhere.

## The whole app in 30 seconds

![Scrolling through the Ideas, Branches, What earns and Notebook pages](media/pages-tour.gif)

## Ideas: the main list

![Ideas page with idea cards, scores and ratings](media/ideas.png)

Each card is one idea. The ring is the score out of 100, the bars are the six ratings (a `~` means the rules can
only guess), and the chips show the type, source, trend and money proof. Filters at the top narrow the list by
source, branch, trend or sweet spots. More in [Using the web app](web-app.md).

## Details and Competitors

![Details of one idea](media/details.png)

**Details** shows everything the brain found: why it ranks, likely buyers, workarounds, quotes about price,
competitors named and a suggested price. See [How ideas are ranked](how-ranking-works.md).

![Competitors dialog with prices and a price suggestion](media/competitors.png)

**Competitors** runs three Brave searches plus an App Store lookup, reads only the search snippets (never the
sites themselves), and suggests Starter, Pro and Business prices.

![Opening Details and Competitors on an idea](media/idea-details.gif)

The same two dialogs in motion.

## Branches

![Branches page comparing business niches](media/branches.png)

**Branches** compares business niches (restaurants, salons, bookkeeping and more) side by side, with a "pain map"
of the jobs their ideas are about. See [Business branches](branches.md).

## What earns

![What earns page with claimed revenue posts](media/earns.png)

**What earns** collects posts where founders share numbers like "$9k MRR". These are claims, not verified.

## Notebook

![Notebook with starred ideas and notes](media/notebook.png)

**Notebook** keeps starred ideas with a status and notes, plus tabs for hidden posts, people paying to get something
built, and your own ideas.

## Weekly digest

![Weekly digest with the top opportunities of the week](media/digest.png)

**Weekly digest** shows the top 5 opportunities from the last 7 days.

## Refresh data

![Refresh dialog where you pick sources for this run](media/refresh-dialog.png)

**Refresh data** lets you choose the sources for this run. Reddit direct is off by default because Reddit now
refuses most requests. See [Sources and import](sources.md).

## Settings

![Settings page](media/settings.png)

**Settings:** which AI to use, your skills and interests (for the Fit rating), default sources, noise filters, keys
and branches. See [Settings](configuration.md).

## Sources & import

![Sources and import page](media/import.png)

**Sources & import** shows post counts per source and lets you import files, paste text or add RSS feeds.

## In the terminal

![wouldpay ideas in the terminal](media/terminal-ideas.png)

`wouldpay ideas --top 2` prints the ranked list as Markdown. Add `--csv` or `--md` to save it.

![wouldpay sources in the terminal](media/terminal-sources.png)

`wouldpay sources` lists every source, whether it is on, and how many posts it has. All commands are in the
[Command line reference](cli.md).

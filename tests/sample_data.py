"""Made-up sample posts for tests and demos. They imitate the shape of real data only."""

import json
import time
from pathlib import Path

NOW = time.time()
DAY = 86400


def _t3(pid, sub, title, text, score, comments, age_days, author="should_never_be_stored"):
    return {"kind": "t3", "data": {
        "id": pid, "subreddit": sub, "title": title, "selftext": text, "score": score, "num_comments": comments,
        "created_utc": NOW - age_days * DAY, "permalink": f"/r/{sub}/comments/{pid}/x/", "author": author,
        "stickied": False, "over_18": False}}


REDDIT_POSTS = [
    _t3("a1", "marketing", "Is there a tool that builds client reports from GA4 and Meta ads automatically?",
        "I run a small agency with 14 clients. Every month I spend 10 hours a week copy pasting numbers from GA4 "
        "and Meta into Google Sheets. AgencyAnalytics is too expensive at $300/month for us. I'd pay $50/mo for "
        "something simple.", 240, 85, 3),
    _t3("a2", "agency", "Monthly client reporting is killing me",
        "We copy paste GA4 and Meta ads data into slides by hand for every client. Whatagraph is overkill and "
        "pricey. Any tool for client reports?", 130, 40, 6),
    _t3("a3", "smallbusiness", "How do I automate invoice reminders?",
        "I'm a freelancer and I chase unpaid invoices manually every week in Excel. Losing money on late "
        "payments. QuickBooks reminders are clunky. Would pay for a simple tool.", 80, 33, 10),
    _t3("a4", "SaaS", "We hit $4k MRR with a Shopify inventory sync app",
        "Our SaaS syncs inventory between Shopify and Etsy. 180 paying customers after 14 months.", 300, 120, 20),
    _t3("a5", "Entrepreneur", "Opening a bakery, need advice on ovens",
        "Looking at physical locations for my bakery and coffee shop.", 50, 20, 2),
    _t3("a6", "SideProject", "I built a habit tracker, check it out",
        "I just launched my app, feedback on my landing page please!", 12, 4, 1),
    _t3("a7", "automation", "Zapier can't handle my lead routing, alternatives?",
        "Our sales team gets leads from 3 forms and we route them to Pipedrive by hand. Zapier gets too expensive "
        "with this many tasks. Is there a tool that does lead routing for small teams?", 95, 41, 4),
    _t3("a8", "SaaS", "Sold my SaaS for $120k",
        "After 3 years my scheduling app for salons got acquired. It had $3.5k MRR.", 410, 160, 40),
]

REDDIT_LISTING = {"kind": "Listing", "data": {"children": REDDIT_POSTS}}

REDDIT_COMMENTS = [
    {"data": {"children": [REDDIT_POSTS[0]]}},
    {"data": {"children": [
        {"kind": "t1", "data": {"body": "Same here, following", "author": "x"}},
        {"kind": "t1", "data": {"body": "I'd pay for this too", "author": "y"}},
        {"kind": "t1", "data": {"body": "Try Looker Studio, it's free but slow and clunky.", "author": "z"}},
        {"kind": "t1", "data": {"body": "+1", "author": "w"}},
    ]}},
]

HN_HITS = {"hits": [
    {"objectID": "9001", "_tags": ["story", "ask_hn"], "title": "Ask HN: Is there a tool to monitor competitor pricing pages?",
     "story_text": "We check 20 competitor pricing pages manually every week. I'd pay for alerts.", "points": 120,
     "num_comments": 64, "created_at_i": int(NOW - 5 * DAY), "author": "nope"},
    {"objectID": "9002", "_tags": ["comment"], "story_title": "Ask HN: What are you working on?",
     "comment_text": "A Chrome extension that exports LinkedIn leads to a CRM. $2.1k MRR so far.", "points": None,
     "num_comments": None, "created_at_i": int(NOW - 12 * DAY), "author": "nope"},
]}

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>t3_r1</id><title>Is there an app to sync Notion and Google Calendar?</title>
<category term="productivity"/><link href="https://www.reddit.com/r/productivity/comments/r1/x/"/>
<published>2026-11-20T10:00:00+00:00</published>
<content type="html">&lt;p&gt;I copy paste tasks every day. Would pay for this.&lt;/p&gt; submitted by /u/someone [link]</content></entry>
</feed>"""


def write_fixtures(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "reddit_listing.json").write_text(json.dumps(REDDIT_LISTING))
    (folder / "hn_hits.json").write_text(json.dumps(HN_HITS))

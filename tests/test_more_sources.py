import json
import time

from wouldpay import pipeline
from wouldpay.config import Settings, dump, load
from wouldpay.sources import importer
from wouldpay.sources.devto import parse_articles
from wouldpay.sources.feeds import parse_feed
from wouldpay.sources.github import parse_issues
from wouldpay.sources.stackexchange import parse_items
from wouldpay.sources.websearch import parse_results
from wouldpay.store import Store

NOW = int(time.time())

SE = {"items": [{"question_id": 1, "title": "Is there a tool to sync Trello cards to Google Sheets automatically?",
                 "body": "<p>I copy paste every week. Would pay for this.</p>", "score": 12, "view_count": 5000,
                 "answer_count": 2, "creation_date": NOW - 86400, "link": "https://softwarerecs.stackexchange.com/q/1",
                 "owner": {"display_name": "secret_person"}}]}
GH = {"items": [{"number": 42, "title": "Feature request: export invoices to CSV", "body": "Please add CSV export, we do it manually",
                 "comments": 31, "reactions": {"total_count": 120}, "created_at": "2026-11-01T10:00:00Z",
                 "html_url": "https://github.com/acme/app/issues/42", "repository_url": "https://api.github.com/repos/acme/app",
                 "user": {"login": "secret_person"}},
                {"number": 7, "pull_request": {}, "title": "PR", "repository_url": "x"}]}
DEVTO = [{"id": 5, "title": "How my SaaS hit $2k MRR", "description": "Our tool for agencies now has 80 paying customers",
          "url": "https://dev.to/x/5", "positive_reactions_count": 40, "comments_count": 6,
          "published_at": "2026-11-10T08:00:00Z", "tag_list": ["saas", "startup"], "user": {"name": "secret_person"}}]
BRAVE = {"web": {"results": [
    {"title": "Is there a tool that tracks client invoices? : r/freelance",
     "url": "https://www.reddit.com/r/freelance/comments/abc123/is_there_a_tool/",
     "description": "I chase invoices <strong>manually</strong> in Excel", "extra_snippets": ["I'd pay $20/mo"]},
    {"title": "Forum thread", "url": "https://forum.example.com/t/9", "description": "copy paste between apps"}]}}
RSS2 = """<?xml version="1.0"?><rss version="2.0"><channel><title>Indie Forum</title>
<item><title>Is there an app for automating weekly reports?</title><link>https://f.example/1</link>
<description>&lt;p&gt;We do it by hand every week.&lt;/p&gt;</description><pubDate>Mon, 23 Nov 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_stackexchange():
    p = parse_items(SE, "softwarerecs")[0]
    assert p.uid == "se:softwarerecs:1" and p.source == "stackexchange" and "copy paste" in p.text
    assert "secret_person" not in str(p.to_dict())


def test_github_issues_skip_prs_and_authors():
    posts = parse_issues(GH)
    assert len(posts) == 1 and posts[0].community == "acme/app" and posts[0].metoo == 120
    assert "secret_person" not in str(posts[0].to_dict())


def test_devto():
    p = parse_articles(DEVTO)[0]
    assert p.uid == "devto:5" and p.community == "dev.to #saas" and p.score == 40


def test_websearch_maps_reddit_ids():
    posts = parse_results(BRAVE)
    assert posts[0].uid == "reddit:abc123" and posts[0].community == "r/freelance"
    assert posts[0].title == "Is there a tool that tracks client invoices?"
    assert "I'd pay $20/mo" in posts[0].text
    assert posts[1].uid.startswith("web:") and posts[1].community == "forum.example.com"


def test_rss2_feed():
    p = parse_feed(RSS2)[0]
    assert p.community == "Indie Forum" and "by hand" in p.text and p.source == "feed"


def test_import_csv_json_text():
    csv_text = "Title,Body,URL,Upvotes,Author\nIs there a tool for X?,We do it manually,https://a.example,12,bob\n"
    posts = importer.parse(csv_text, "my.csv")
    assert posts[0].title == "Is there a tool for X?" and posts[0].score == 12 and posts[0].community == "my"
    assert "bob" not in str(posts[0].to_dict())
    js = json.dumps({"posts": [{"headline": "Need an app", "content": "would pay", "link": "https://b"}]})
    assert importer.parse(js, "x.json")[0].url == "https://b"
    txt = "# First idea\nI copy paste invoices https://c.example\n\nSecond idea\nmore text"
    posts = importer.parse(txt, label="Notes")
    assert [p.title for p in posts] == ["First idea", "Second idea"] and posts[0].url == "https://c.example"
    assert importer.parse(RSS2, "feed.xml")[0].source == "feed"


def test_import_into_store_and_rank(tmp_path):
    store = Store(tmp_path / "t.db")
    n = pipeline.import_posts(store, "Is there a tool to automate client reports?\nI'd pay $50/mo, takes 10 hours a week by hand in Google Sheets for my agency",
                              label="Pasted")
    assert n == 1 and store.count_by_source() == {"import": 1}
    ideas = pipeline.load_ideas(Settings(), store)
    assert ideas and ideas[0].sources == ["import"]
    assert pipeline.filter_ideas(ideas, source="import")


def test_only_selected_sources_are_fetched(tmp_path):
    calls = []

    class Fake:
        ready = True

        def __getattr__(self, name):
            def f(*a, **k):
                calls.append(name)
                return []
            return f

    s = Settings(feeds=["https://f.example/rss"], feed_presets=[])
    store = Store(tmp_path / "t.db")
    fakes = {k: Fake() for k in ("reddit", "hn", "stackexchange", "github", "devto", "search", "feeds")}
    pipeline.refresh(s, store, sources=["github", "feeds"], clients=fakes)
    assert set(calls) == {"search", "fetch"}  # GitHubSource.search + FeedSource.fetch only
    assert len(calls) == len(s.github_queries) + 1


def test_settings_sources_roundtrip_and_migration(tmp_path):
    s = Settings(sources=["hn", "github"], feeds=["https://x/rss"])
    path = tmp_path / "c.toml"
    path.write_text(dump(s))
    loaded = load(path)
    assert loaded.sources == ["hn", "github"] and loaded.feeds == ["https://x/rss"]
    path.write_text("reddit_enabled = false\n")
    assert "reddit" not in load(path).sources and "hn" in load(path).sources

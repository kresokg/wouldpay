"""Bluesky, App Store reviews and the suggested-feed switches."""

from wouldpay.config import DEFAULT_FEED_PRESETS, FEED_PRESETS, Settings, dump, load
from wouldpay.sources.appstore import AppStoreSource, parse_reviews, parse_search, xml_to_payload
from wouldpay.sources.bluesky import parse_posts
from wouldpay.sources.feeds import FeedSource

APP_JSON = {"feed": {"entry": [
    {"im:name": {"label": "InvoiceApp"}},  # app description entry, no rating
    {"id": {"label": "111"}, "title": {"label": "No recurring invoices"}, "im:rating": {"label": "2"},
     "content": {"label": "I wish it could send recurring invoices, I'd pay more for that."},
     "im:voteSum": {"label": "4"}, "updated": {"label": "2026-11-20T10:00:00-07:00"},
     "author": {"name": {"label": "SomeReviewer"}}},
    {"id": {"label": "112"}, "title": {"label": "Great"}, "im:rating": {"label": "5"},
     "content": {"label": "Love it"}, "im:voteSum": {"label": "0"}, "updated": {"label": "2026-11-20T10:00:00-07:00"}},
]}}

APP_XML = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns:im="http://itunes.apple.com/rss" xmlns="http://www.w3.org/2005/Atom">
<entry><updated>2026-11-21T10:00:00-07:00</updated><id>222</id><title>Missing export</title>
<content type="text">Can't export to CSV, switching to another app.</content>
<content type="html">&lt;p&gt;html copy&lt;/p&gt;</content>
<im:voteSum>0</im:voteSum><im:rating>1</im:rating><author><name>Someone</name></author></entry>
<entry><updated>2026-11-21T10:00:00-07:00</updated><id>223</id><title>Fine</title>
<content type="text">ok</content><im:rating>4</im:rating></entry>
</feed>"""


def test_appstore_search_and_reviews():
    assert parse_search({"results": [{"trackId": 5, "trackName": "X"}, {"bundleId": "no"}]}) == [(5, "X")]
    posts = parse_reviews(APP_JSON, 5, "InvoiceApp")
    assert len(posts) == 1
    p = posts[0]
    assert p.uid == "appstore:5:111" and p.source == "appstore" and p.score == 4
    assert "2★" in p.title and "recurring" in p.text and p.tags == "rating:2"
    assert "SomeReviewer" not in (p.title + p.text + p.community)


def test_appstore_xml_feed():
    posts = parse_reviews(xml_to_payload(APP_XML), 7, "Notes")
    assert [p.uid for p in posts] == ["appstore:7:222"]
    assert posts[0].text.startswith("Can't export") and "Someone" not in posts[0].text


class _Resp:
    def __init__(self, data=None, text=""):
        self._data, self.text = data, text

    def json(self):
        return self._data


class _Http:
    def __init__(self):
        self.urls = []

    def get(self, url, params=None):
        self.urls.append(url)
        if "search" in url:
            return _Resp({"results": [{"trackId": 9, "trackName": "App"}]})
        if url.endswith("/xml"):
            return _Resp(text=APP_XML)
        return _Resp({"feed": {}})  # Apple's empty answer


def test_appstore_falls_back_between_url_styles():
    http = _Http()
    posts = AppStoreSource(client=http).search_reviews("notes", 1)
    assert [p.uid for p in posts] == ["appstore:9:222"]
    assert sum("customerreviews" in u for u in http.urls) == 3


def test_bluesky_parse():
    payload = {"posts": [{
        "uri": "at://did:plc:abc/app.bsky.feed.post/3kxyz",
        "record": {"text": "Is there a tool that turns invoices into a spreadsheet?\nI'd pay for it.",
                   "createdAt": "2026-11-28T14:58:58.046Z"},
        "author": {"handle": "someone.bsky.social", "displayName": "Some One"},
        "likeCount": 10, "repostCount": 2, "replyCount": 3}]}
    p = parse_posts(payload)[0]
    assert p.uid == "bsky:3kxyz" and p.source == "bluesky" and p.score == 12 and p.num_comments == 3
    assert p.url == "https://bsky.app/profile/did:plc:abc/post/3kxyz"
    assert "someone" not in (p.title + p.text + p.community).lower()


def test_feed_presets_switchable(tmp_path):
    s = Settings(feeds=["https://mine.example/rss"], feed_presets=["n8n-features"])
    assert s.feed_list == [(FEED_PRESETS["n8n-features"][2], FEED_PRESETS["n8n-features"][1]),
                           ("https://mine.example/rss", None)]
    path = tmp_path / "c.toml"
    path.write_text(dump(s))
    assert load(path).feed_presets == ["n8n-features"]
    s.feed_presets = []
    path.write_text(dump(s))
    assert load(path).feed_presets == []
    assert "lobsters" not in DEFAULT_FEED_PRESETS and "lobsters" in FEED_PRESETS


def test_feed_label_overrides_name():
    class H:
        def get(self, url, params=None):
            return _Resp(text="<rss><channel><title>Latest topics</title><item><title>Hi</title>"
                              "<link>https://x/1</link></item></channel></rss>")
    assert FeedSource(client=H()).fetch("https://x/rss", "Make community")[0].community == "Make community"


def _post(source, title, text=""):
    from wouldpay.models import Post
    return Post(uid=f"{source}:x", source=source, community="c", title=title, text=text, score=50,
                num_comments=10, created_utc=0, url="")


def test_no_wish_filter():
    from wouldpay.brain.noise import classify
    f = {}
    rant = _post("appstore", "Scam (1★ review of Invoice Maker)", "They charged me twice and support never answered. Stay away from these crooks, total scam.")
    wish = _post("appstore", "Almost perfect (3★ review of Notes)", "Nice app but I wish it could export to PDF with my logo, that is the one thing missing for my business.")
    politics = _post("bluesky", "empathy is presented as a tool for violence rather than as an alternative to it.",
                     "Long political thread about the government and the news this week, nothing about software at all here.")
    ask = _post("bluesky", "Is there a tool that captures video reference frame by frame for animators?",
                "I scrub through clips all day and would love something simpler than the big editors.")
    assert classify(rant, None, f).rule == "no_wish"
    assert classify(wish, None, f) is None
    assert classify(politics, None, f).rule == "no_wish"
    assert classify(ask, None, f) is None
    assert classify(rant, None, {"no_wish": False}) is None


def test_no_wish_catches_rants_and_politics():
    from wouldpay.brain.noise import classify
    for title, text in [("Too expensive (1★ review of Invoice Simple)", "WONT LET ME LOG IN after I paid, they charged me again and the price doubled."),
                        ("Never works (1★ review of Time App)", "This app doesn't work half the time and it crashes when I clock in at the job site.")]:
        assert classify(_post("appstore", title, text), None, {}).rule == "no_wish"
    pol = _post("bluesky", "Absolutely! The tin ears of the Labor government on gas", "$368 billion would pay for a lot of critical services and a gas export tax?")
    assert classify(pol, None, {}).rule == "no_wish"
    ask = _post("bluesky", "Is there an app that tells you when a senator sells their stock?", "Would be great for tracking the news this year honestly.")
    assert classify(ask, None, {}) is None
    clone = _post("appstore", "Clone invoice (3★ review of Invoice Maker)", "Good app but there is no way to duplicate an invoice and change the customer, please add it.")
    assert classify(clone, None, {}) is None


def test_appstore_reviews_use_longer_window(tmp_path):
    import time
    from wouldpay import pipeline
    from wouldpay.store import Store
    store = Store(tmp_path / "t.db")
    old = _post("appstore", "Missing export (2★ review of Notes)",
                "I wish it could export my notes to a spreadsheet for my business clients, I would pay for that feature.")
    old.created_utc = time.time() - 200 * 86400
    store.upsert_posts([old])
    s = Settings(days=30)
    uids = {p.uid for i in pipeline.load_ideas(s, store) for p in i.posts}
    assert old.uid in uids

from sample_data import HN_HITS, REDDIT_COMMENTS, REDDIT_LISTING, RSS

from wouldpay.sources.hn import parse_hits
from wouldpay.sources.reddit import parse_comments, parse_listing, parse_rss


def test_reddit_listing_parsed_without_authors():
    posts = parse_listing(REDDIT_LISTING)
    assert len(posts) == 8
    p = posts[0]
    assert p.uid == "reddit:a1" and p.community == "r/marketing"
    assert p.url.startswith("https://www.reddit.com/r/marketing/")
    assert "should_never_be_stored" not in str(p.to_dict())


def test_comments_count_me_too():
    text, metoo = parse_comments(REDDIT_COMMENTS)
    assert metoo == 3
    assert "Looker Studio" in text


def test_rss_fallback_strips_author():
    posts = parse_rss(RSS)
    assert posts[0].uid == "reddit:r1"
    assert "/u/" not in posts[0].text
    assert posts[0].community == "r/productivity"


def test_hn_hits():
    posts = parse_hits(HN_HITS)
    assert {p.uid for p in posts} == {"hn:9001", "hn:9002"}
    assert posts[0].community == "Ask HN"
    assert posts[1].kind == "comment"
    assert "nope" not in str([p.to_dict() for p in posts])


class _Resp:
    def __init__(self, status, payload=None, text=""):
        self.status, self.payload, self.text = status, payload, text

    def json(self):
        return self.payload


class FakeHTTP:
    """Simulates Reddit refusing JSON on www and old, but serving RSS."""

    def __init__(self, allow_old=False):
        self.urls = []
        self.allow_old = allow_old

    def get(self, url, params=None, retries=2):
        from wouldpay.sources.base import SourceError
        self.urls.append(url)
        if url.endswith(".rss"):
            return _Resp(200, text=RSS)
        if "old.reddit.com" in url and self.allow_old:
            return _Resp(200, REDDIT_LISTING)
        raise SourceError("HTTP 403", 403)


def test_reddit_falls_back_to_old_then_rss():
    from wouldpay.sources.reddit import RedditSource

    http = FakeHTTP(allow_old=True)
    src = RedditSource(client=http)
    assert len(src.subreddit_top("SaaS")) == 8 and src.base.startswith("https://old.")

    http = FakeHTTP(allow_old=False)
    src = RedditSource(client=http)
    posts = src.subreddit_top("SaaS")
    assert posts[0].uid == "reddit:r1" and src.json_blocked
    assert http.urls[-1] == "https://www.reddit.com/r/SaaS/top/.rss"
    src.search('"is there a tool"')
    assert http.urls[-1] == "https://www.reddit.com/search/.rss"

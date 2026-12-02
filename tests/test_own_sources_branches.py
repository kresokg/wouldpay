"""Your own feeds, web searches and imports attached to a business branch."""

import time

from wouldpay import branches, pipeline
from wouldpay.config import BRANCH_PACKS, GENERAL_BRANCH, Settings, dump, load
from wouldpay.models import Post
from wouldpay.store import Store

NOW = time.time()


def post(uid, title="Weekly table booking reminders, is there a tool? I'd pay for it", tags=""):
    return Post(uid=uid, source="feed", community="My forum", title=title, text="We do it by hand every week.",
                score=1, num_comments=0, created_utc=NOW, url=f"https://example.com/{uid}", tags=tags)


class FakeFeeds:
    def fetch(self, url, label=None):
        return [post("feed:" + url[-1])]


class FakeSearch:
    ready = True

    def __init__(self):
        self.queries = []

    def search(self, q, days):
        self.queries.append(q)
        return [post("web:" + str(len(self.queries)))]


def test_old_settings_files_still_load_and_mapping_is_saved(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('feeds = ["https://a.example/feed"]\nweb_queries = ["mine"]\n')
    old = load(path)
    assert old.feeds == ["https://a.example/feed"] and old.source_branches == {}
    s = Settings(feeds=["https://a.example/feed"], web_queries=['site:x.example "is there"'],
                 source_branches={"https://a.example/feed": "restaurants", 'site:x.example "is there"': "law"})
    path.write_text(dump(s))
    loaded = load(path)
    assert loaded.source_branches == s.source_branches and loaded.feeds == s.feeds
    assert loaded.branch_of("https://a.example/feed") == "restaurants" and loaded.branch_of("other") is None


def test_feed_and_web_search_posts_get_their_branch():
    s = Settings(feeds=["https://a.example/feed1"], feed_presets=[], web_presets=[], web_queries=["q1", "q2"],
                 source_branches={"https://a.example/feed1": "restaurants", "q2": "law"}, branches=[GENERAL_BRANCH])
    jobs = pipeline.plan_jobs(s, clients={"feeds": FakeFeeds(), "search": FakeSearch()})
    tags = {j.key: [p.tags for p in j.run(30)] for j in jobs if j.max_age_hours is None}
    assert tags["feed:https://a.example/feed1"] == ["branch:restaurants"]
    assert tags["web:q1"] == [""] and tags["web:q2"] == ["branch:law"]


def test_attached_sources_run_even_with_the_general_branch_off():
    s = Settings(branches=[], feeds=["https://a.example/feed1", "https://b.example/feed2"], feed_presets=[],
                 web_presets=[], web_queries=["q1", "q2"], source_branches={"https://a.example/feed1": "salons", "q2": "law"})
    keys = {j.key for j in pipeline.plan_jobs(s, clients={"feeds": FakeFeeds(), "search": FakeSearch()})}
    assert keys == {"feed:https://a.example/feed1", "web:q2"}
    assert branches.brave_estimate(s)["base"] == 30  # only the attached search


def test_pack_searches_tag_their_posts():
    s = Settings(branches=["law"], web_presets=[], hn_phrases=[], hn_proof_phrases=[], hn_wish_phrases=[])
    ws = FakeSearch()
    pack = [j for j in pipeline.plan_jobs(s, clients={"search": ws}) if j.max_age_hours]
    assert pack and all(p.tags == "branch:law" for j in pack for p in j.run(30))


def test_import_with_branch_and_branch_filter(tmp_path):
    st = Store(tmp_path / "i.db")
    text = "Is there an app for my dog grooming bookings? I'd pay $20/month\nWe track them by hand every week."
    assert pipeline.import_posts(st, text, "", "Groomers chat", branch="salons") == 1
    p = st.search_posts("grooming")[1][0]
    assert "branch:salons" in p.tags
    ideas = pipeline.load_ideas(Settings(), st)
    assert ideas and "salons" in ideas[0].branches
    assert pipeline.filter_ideas(ideas, branch="salons") == ideas[:1]
    assert pipeline.filter_ideas(ideas, branch="law") == []


def test_branch_tag_survives_being_found_again(tmp_path):
    st = Store(tmp_path / "k.db")
    st.upsert_posts([post("reddit:1", tags="branch:trades")])
    st.upsert_posts([post("reddit:1", tags="date:unknown")])  # a general search finds the same post later
    assert set(st.get_post("reddit:1").tags.split(",")) == {"date:unknown", "branch:trades"}


def test_custom_pack_feeds_are_collected_and_tagged():
    pack = branches.validate_pack({"label": "Dog groomers", "subreddits": ["doggrooming"],
                                   "keywords": ["groomer", "groomers", "grooming"],
                                   "feeds": [["Groomers forum", "https://g.example/feed9"]]})
    s = Settings(branches=["dog-groomers"], custom_branches={"dog-groomers": pack}, feed_presets=[])
    jobs = [j for j in pipeline.plan_jobs(s, clients={"feeds": FakeFeeds()}) if j.key.startswith("feed:")]
    assert [j.key for j in jobs] == ["feed:https://g.example/feed9"]
    assert jobs[0].run(30)[0].tags == "branch:dog-groomers"
    assert "dog-groomers" not in BRANCH_PACKS

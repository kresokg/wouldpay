"""Business branch packs: shape, jobs (weekly, Reddit only via Brave), tagging, Brave estimate, AI builder."""

import json
import time

import pytest

from wouldpay import branches, pipeline
from wouldpay.ai import packs as aipacks
from wouldpay.ai import runner
from wouldpay.config import BRANCH_PACKS, PACK_CACHE_HOURS, Settings, dump, load
from wouldpay.models import Idea, Post
from wouldpay.store import Store


class FakeSearch:
    ready = True

    def __init__(self):
        self.queries = []

    def search(self, q, days):
        self.queries.append(q)
        return []


class FakeSE:
    def __init__(self):
        self.calls = []

    def search(self, q, site, days):
        self.calls.append((site, q))
        return []


def test_builtin_packs_are_valid_and_cheap():
    assert len(BRANCH_PACKS) >= 10
    for pid, pack in BRANCH_PACKS.items():
        assert branches.validate_pack(pack)["label"] == pack["label"], pid
        qs = branches.web_queries(pack)
        assert 1 <= len(qs) <= 6
        assert all(q.startswith("site:reddit.com/r/") for q in qs[: len(pack["subreddits"])])


def test_brave_estimate_with_all_presets_and_one_pack():
    s = Settings(branches=["restaurants"])
    est = branches.brave_estimate(s)
    assert est["packs"] == {"restaurants": 26}  # 6 searches a week
    assert est["total"] == est["base"] + sum(est["packs"].values()) + est["watch"] and est["total"] <= est["free"]
    assert est["watch"] == 30
    assert branches.brave_estimate(s, packs=[])["packs"] == {}


def test_pack_jobs_run_weekly_and_reach_reddit_only_through_search():
    s = Settings(branches=["salons"], web_presets=[], se_sites=["softwarerecs"], hn_phrases=[], hn_proof_phrases=[],
                 hn_wish_phrases=[], appstore_terms=[])
    ws, se = FakeSearch(), FakeSE()
    jobs = pipeline.plan_jobs(s, clients={"search": ws, "stackexchange": se})
    pack = [j for j in jobs if j.max_age_hours == PACK_CACHE_HOURS]
    assert pack and all(j.label.startswith("[Salons") for j in pack)
    for j in pack:
        j.run(30)
    assert ws.queries == branches.web_queries(BRANCH_PACKS["salons"])
    assert ("softwarerecs", "salon booking") in se.calls
    assert not any(j.source == "reddit" for j in jobs)


def test_pack_searches_are_cached_for_a_week(tmp_path):
    st = Store(tmp_path / "x.db")
    s = Settings(sources=["search"], branches=["law"], web_presets=[], cache_hours=6)
    ws = FakeSearch()
    q = branches.web_queries(BRANCH_PACKS["law"])[0]
    st.log_fetch(f"web:{q}", True)
    st.db.execute("UPDATE fetch_log SET fetched_at = ?", (time.time() - 3 * 86400,))  # 3 days ago
    st.db.commit()
    pipeline.refresh(s, st, clients={"search": ws})
    assert q not in ws.queries and len(ws.queries) == len(branches.web_queries(BRANCH_PACKS["law"])) - 1


def _idea(title, community="Ask HN"):
    p = Post(uid="x:" + title[:5], source="hn", community=community, title=title, text="", score=1, num_comments=0,
             created_utc=time.time(), url="https://example.com")
    return Idea(id=p.uid, label=title, posts=[p])


def test_ideas_are_tagged_and_filtered_by_branch():
    a, b, c = (_idea("Is there an app for salon booking reminders?"), _idea("Tool for plumbers to send estimates"),
               _idea("Weekly report", community="r/Dentistry"))
    branches.tag_ideas([a, b, c], BRANCH_PACKS)
    assert a.branches == ["salons"] and b.branches == ["trades"] and c.branches == ["clinics"]
    assert pipeline.filter_ideas([a, b, c], branch="trades") == [b]
    assert a.compact()["branches"] == ["salons"]
    d = _idea("A spa-like dashboard")  # "spa" inside another word does not count
    branches.tag_ideas([d], BRANCH_PACKS)
    assert d.branches == []


def test_validate_pack_is_strict():
    good = {"label": "Dog groomers", "subreddits": ["r/doggrooming", "Dogtraining"], "web": [],
            "se_phrases": ["grooming software"], "hn_phrases": [], "appstore_terms": ["dog grooming"],
            "keywords": ["groomer", "groomers", "dog grooming"]}
    assert branches.validate_pack(good)["subreddits"] == ["doggrooming", "Dogtraining"]
    for bad in ({**good, "extra": 1}, {**good, "subreddits": ["not a sub!"]}, {**good, "keywords": ["x"]},
                {**good, "web": ["see https://evil.example"]}, {**good, "subreddits": ["a1", "b2", "c3", "d4", "e5"]},
                {**good, "label": ""}, [1, 2], {**good, "feeds": [["x", "http://insecure.example/feed"]]}):
        with pytest.raises(branches.PackError):
            branches.validate_pack(bad)


def test_ai_pack_builder_parses_and_checks(monkeypatch):
    reply = "Here you go:\n```json\n" + json.dumps({
        "name": "Wedding photographers", "subreddits": ["WeddingPhotography"], "web": ['"wedding photographers" "is there an app"'],
        "se_phrases": [], "hn_phrases": [], "appstore_terms": ["photo proofing"],
        "keywords": ["wedding photographer", "photo proofing", "client galleries"]}) + "\n```"
    seen = {}

    def fake_run(provider, prompt, timeout, overrides):
        seen["prompt"] = prompt
        return reply

    monkeypatch.setattr(runner, "run", fake_run)
    pack = aipacks.build_pack("wedding photographers", Settings(ai_provider="claude"))
    assert pack["label"] == "Wedding photographers" and pack["feeds"] == []
    assert "<branch_name>" in seen["prompt"]
    monkeypatch.setattr(runner, "run", lambda *a: '{"label": "x"}')
    with pytest.raises(branches.PackError):
        aipacks.build_pack("x", Settings(ai_provider="claude"))
    with pytest.raises(runner.AIError):
        aipacks.build_pack("x", Settings(ai_provider="copy"))


def test_custom_packs_and_branches_are_saved(tmp_path):
    pack = branches.validate_pack({"label": "Dog groomers", "subreddits": ["doggrooming"], "keywords": ["groomer", "groomers", "grooming salon"],
                                   "feeds": [["Groomers forum", "https://example.com/feed.xml"]]})
    s = Settings(branches=["law", "dog-groomers"], custom_branches={"dog-groomers": pack})
    path = tmp_path / "config.toml"
    path.write_text(dump(s))
    loaded = load(path)
    assert loaded.branches == ["law", "dog-groomers"]
    assert loaded.custom_branches["dog-groomers"] == pack
    assert list(loaded.active_packs) == ["law", "dog-groomers"]
    assert branches.slugify("Law", set()) == "law-2"  # never clashes with a built-in pack


# ---- the general branch ("Software, AI and automation") ---------------------------------------------
from wouldpay.config import GENERAL_BRANCH  # noqa: E402


class FakeHN:
    def __init__(self):
        self.calls = []

    def search(self, q, days, tags="(story,comment)"):
        self.calls.append(q)
        return []


def test_general_branch_is_first_and_on_by_default():
    assert list(BRANCH_PACKS)[0] == GENERAL_BRANCH
    assert BRANCH_PACKS[GENERAL_BRANCH]["label"] == "Software, AI and automation"
    s = Settings()
    assert s.general_on and list(s.active_packs) == [GENERAL_BRANCH]
    assert branches.brave_estimate(s)["packs"] == {GENERAL_BRANCH: 26}


def test_old_settings_files_keep_the_general_searches_on(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("days = 30\n")  # from before branches existed
    assert load(path).branches == [GENERAL_BRANCH]
    path.write_text('branches = ["law"]\n')  # saved by the first branch version, before the general branch
    assert load(path).branches == [GENERAL_BRANCH, "law"]
    s = Settings(branches=["law"])  # switched off by the user and saved now: stays off
    path.write_text(dump(s))
    assert load(path).branches == ["law"] and not load(path).general_on


def test_switching_the_general_branch_off_skips_the_general_searches():
    hn = FakeHN()
    on = pipeline.plan_jobs(Settings(hn_phrases=["general q"], hn_proof_phrases=[], hn_wish_phrases=[]), clients={"hn": hn})
    for j in on:
        j.run(30)
    assert "general q" in hn.calls and "AI agent for" in hn.calls  # general searches plus the AI extras
    hn = FakeHN()
    off = pipeline.plan_jobs(Settings(branches=["trades"], hn_phrases=["general q"]), clients={"hn": hn})
    for j in off:
        j.run(30)
    assert hn.calls == ["field service software"]  # only the trades pack
    assert branches.brave_estimate(Settings(branches=["trades"]))["base"] == 0


def test_nothing_on_gives_a_clear_warning(tmp_path):
    st = Store(tmp_path / "n.db")
    res = pipeline.refresh(Settings(branches=[], sources=["hn"]), st, clients={"hn": FakeHN()})
    assert res.requests == 0 and any("nothing was searched" in e for e in res.errors)


def test_general_branch_tags_ai_ideas():
    i = _idea("Is there an AI agent that answers my support email?")
    branches.tag_ideas([i], BRANCH_PACKS)
    assert GENERAL_BRANCH in i.branches

"""Monthly competitor re-check of starred ideas."""

import time

from wouldpay import alerts, validate
from wouldpay.config import Settings
from wouldpay.models import Idea, Post
from wouldpay.store import Store


def payload(*names):
    return {"web": {"results": [{"title": f"{n} - invoice reminders", "url": f"https://{n.lower()}.example/",
                                 "description": "from $9/mo"} for n in names]}}


class Web:
    ready = True

    def __init__(self, *names):
        self.names, self.calls = names, 0

    def raw(self, q, count=10):
        self.calls += 1
        return payload(*self.names)


class Apps:
    def search_apps(self, term, limit=10):
        return []


def idea(iid):
    p = Post(uid=iid, source="hn", community="x", title="Is there a tool for automatic invoice reminders?", text="",
             score=0, num_comments=0, created_utc=time.time(), url="")
    return Idea(id=iid, label=p.title, posts=[p])


def test_monthly_recheck_flags_new_competitors_and_is_capped(tmp_path):
    st = Store(tmp_path / "w.db")
    ideas = [idea(f"hn:{n}") for n in range(3)]
    for i in ideas:
        st.star(i.id, i.label)
        validate.check_competitors(i, Settings(), st, web=Web("Alpha"), apps=Apps())
    web = Web("Alpha", "Beta")
    got = alerts.watch_starred(Settings(watch_starred=2), st, ideas, web, Apps())
    assert web.calls == 6  # 2 ideas x 3 searches
    assert len(got) == 2 and "Beta" in got[0]["text"]
    rechecked = [validate.cached(st, i.id) for i in ideas]
    assert sum(1 for r in rechecked if r.get("new_since_last") == ["Beta"]) == 2
    again = Web("Gamma")
    assert alerts.watch_starred(Settings(watch_starred=2), st, ideas, again, Apps()) == [] and again.calls == 0  # monthly


def test_off_and_estimate(tmp_path):
    from wouldpay import branches

    st = Store(tmp_path / "w.db")
    i = idea("hn:1")
    st.star(i.id, i.label)
    web = Web("A")
    assert alerts.watch_starred(Settings(watch_starred=0), st, [i], web, Apps()) == [] and web.calls == 0
    assert branches.brave_estimate(Settings(watch_starred=0))["watch"] == 0
    assert branches.brave_estimate(Settings())["watch"] == 30

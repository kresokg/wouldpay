"""Growing and money-proof alerts after a refresh: announced once, never repeated, first run is quiet."""

from wouldpay import alerts, notify
from wouldpay.brain.money import Evidence
from wouldpay.config import Settings
from wouldpay.models import Idea, Post
from wouldpay.store import Store


def idea(iid, trend="", money=()):
    p = Post(uid=iid, source="hn", community="x", title="t", text="", score=0, num_comments=0, created_utc=0, url="")
    return Idea(id=iid, label=f"Idea {iid}", posts=[p], trend=trend, money_proof=[Evidence(lv, f"{lv} proof") for lv in money])


def test_first_run_is_quiet_then_only_new_things(tmp_path, monkeypatch):
    st = Store(tmp_path / "a.db")
    sent = []
    monkeypatch.setattr(notify, "send", lambda t, b: sent.append((t, b)) or True)
    s = Settings()
    assert alerts.after_refresh(s, st, [idea("1", "Growing")]) == [] and sent == []  # baseline
    got = alerts.after_refresh(s, st, [idea("1", "Growing"), idea("2", "Growing", ["listed"])])
    assert [a["kind"] for a in got] == ["growing", "money"] and len(sent) == 1
    assert "1 idea(s) growing" in sent[0][0] and "1 new money proof" in sent[0][0]
    assert alerts.after_refresh(s, st, [idea("1", "Growing"), idea("2", "Growing", ["listed"])]) == []  # no repeats
    assert len(sent) == 1


def test_switch_off(tmp_path, monkeypatch):
    st = Store(tmp_path / "a.db")
    sent = []
    monkeypatch.setattr(notify, "send", lambda t, b: sent.append(t) or True)
    alerts.after_refresh(Settings(), st, [])
    got = alerts.after_refresh(Settings(growing_alerts=False), st, [idea("9", "Growing")])
    assert got and sent == []  # still listed in the refresh report, but no desktop alert

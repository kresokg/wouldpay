"""Your own idea notes: stored locally, matched to collected ideas, backed up, alerted once."""

import time

from wouldpay import alerts, pipeline
from wouldpay.brain import mine
from wouldpay.cli import main
from wouldpay.config import Settings
from wouldpay.models import Idea, Post
from wouldpay.store import Store


def post(uid, title, text=""):
    return Post(uid=uid, source="hn", community="Ask HN", title=title, text=text, score=5, num_comments=2,
                created_utc=time.time(), url="https://example.com/" + uid)


def test_split_notes():
    assert mine.split_notes("Booking app for dog groomers\n\n  \nshort\n\nInvoice chaser for plumbers\nwith SMS") == [
        "Booking app for dog groomers", "Invoice chaser for plumbers with SMS"]


def test_match_and_store(tmp_path):
    st = Store(tmp_path / "m.db")
    assert st.add_my_ideas(["Booking reminders for dog groomers to cut no-shows", "Crypto tax bot"]) == 2
    assert st.add_my_ideas(["Crypto tax bot"]) == 0  # the same text again is skipped
    a = Idea(id="a", label="x", posts=[post("a", "Is there a tool for dog groomers to send booking reminders?",
                                            "No-shows cost our grooming salon money")])
    b = Idea(id="b", label="y", posts=[post("b", "Shopify inventory sync")])
    mine.match([a, b], st.my_ideas())
    assert [m["text"][:7] for m in a.my_matches] == ["Booking"] and b.my_matches == []
    assert a.compact()["matches_your_ideas"]


def test_backup_round_trip(tmp_path):
    st = Store(tmp_path / "a.db")
    st.add_my_ideas(["Booking reminders for dog groomers"])
    data = st.export_user_data()
    other = Store(tmp_path / "b.db")
    assert other.import_user_data(data)["my_ideas"] == 1
    assert [n["text"] for n in other.my_ideas()] == ["Booking reminders for dog groomers"]


def test_analyze_flags_and_alerts_once(tmp_path):
    st = Store(tmp_path / "c.db")
    st.upsert_posts([post("hn:1", "Is there an app for dog groomers to send booking reminders? I'd pay $20/month for software",
                          "No-shows at my grooming salon lose us money every week")])
    alerts.after_refresh(Settings(), st, [])  # first run: baseline
    st.add_my_ideas(["Booking reminders for dog groomers to cut no-shows"])
    ideas = pipeline.load_ideas(Settings(), st)
    assert ideas[0].my_matches
    got = alerts.after_refresh(Settings(), st, ideas)
    assert any(a["kind"] == "mine" for a in got)
    assert not any(a["kind"] == "mine" for a in alerts.after_refresh(Settings(), st, ideas))


def test_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WOULDPAY_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    f = tmp_path / "notes.md"
    f.write_text("Booking reminders for dog groomers\n\nInvoice chaser for plumbers")
    assert main(["my-ideas", "import", str(f)]) == 0
    assert main(["my-ideas", "remove", "1"]) == 0
    out = capsys.readouterr().out
    assert "Imported 2" in out and "[2] Invoice chaser" in out and "[1]" not in out.split("Removed.")[1]

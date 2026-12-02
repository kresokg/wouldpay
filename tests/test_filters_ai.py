"""Noise filters, hiding, AI scoring, briefs, scheduling, backup and the money/competitor fixes."""

import json
import time

from wouldpay import brief, pipeline, schedule
from wouldpay.ai import analyze, runner
from wouldpay.brain import noise, signals
from wouldpay.config import Profile, Settings
from wouldpay.models import Post
from wouldpay.sources.github import build_query
from wouldpay.store import Store

NOW = time.time()
DAY = 86400

IDEA_TEXT = ("I run a small agency with 12 clients. Every week I copy paste leads from Typeform into HubSpot by hand, "
             "about 5 hours a week. Zapier is too expensive at $70/month for us. I'd pay $20/month for a simple tool.")


def post(uid, title, text="", source="reddit", age_days=2.0, tags="", score=50, comments=10):
    return Post(uid=uid, source=source, community="test", title=title, text=text, score=score, num_comments=comments,
                created_utc=NOW - age_days * DAY, url=f"https://example.com/{uid}", tags=tags)


def classify(p):
    text = p.full_text
    return noise.classify(p, signals.detect(text), Settings().filters)


def settings_for(tmp_path):
    s = Settings()
    s.sources = ["hn"]
    return s


# ------------------------------------------------------------- noise filters
def test_bug_report_is_hidden():
    p = post("gh:a#1", "App crashes on startup after update",
             "Steps to reproduce: open the app. Expected behavior: it opens. Version 2.1.323 on macOS. "
             "TypeError: cannot read property of undefined. The tool is broken since the update.", source="github")
    v = classify(p)
    assert v and v.action == noise.HIDE and v.rule == "bug_report"


def test_bug_report_with_switching_is_kept_with_penalty():
    p = post("gh:a#2", "Export crashes with large files",
             "Steps to reproduce: export 10k rows. Error: timeout. Version 3.2.1. We pay $99/month for this tool "
             "and are switching to a competitor if this is not fixed.", source="github")
    v = classify(p)
    assert v and v.action == noise.PENALTY and v.rule == "bug_report"


def test_github_bug_label_counts():
    p = post("gh:a#3", "Sync stops working", "The sync tool stopped working yesterday for our whole team and nobody on the support side has replied to us yet.", source="github",
             tags="bug,area:sync")
    assert classify(p).rule == "bug_report"


def test_hiring_post_goes_to_hiring_list():
    p = post("r1", "Looking for a developer to build a booking app",
             "We need a simple app for our salon chain, budget is $3000. Booking tool with reminders.")
    assert classify(p).action == noise.HIRING


def test_article_and_self_promo_hidden():
    a = post("d1", "10 tools every SaaS founder should use in 2026",
             "A list of the software tools I use every day to run my startup and automate work.", source="devto")
    assert classify(a).rule == "article"
    b = post("d2", "My plan to stay ahead of AI", "Some thoughts on tools and automation and the future of work "
             "for developers in general.", source="devto")
    assert classify(b).rule == "article"
    c = post("r2", "I built a habit tracker app, check it out", "I made this tool over the weekend and launched it "
             "today. Feedback on my app welcome, link below.")
    assert classify(c).rule == "self_promo"


def test_personal_help_and_too_short():
    p = post("se:superuser:1", "How to transfer photos from iCloud to Google Drive",
             "I want to move my photos to Google Drive. Is there a tool that does it? I tried the export.",
             source="stackexchange")
    assert classify(p).rule == "personal_help"
    assert classify(post("r3", "Any app for this?", "", score=1, comments=0)).rule == "too_short"


def test_answered_question_gets_penalty():
    p = post("se:softwarerecs:2", "Tool to sync invoices between Stripe and Xero for my small business?",
             "Our team of 5 copies invoices by hand every week. Looking for a tool that syncs them automatically.",
             source="stackexchange", tags="answered,accounting")
    v = classify(p)
    assert v and v.action == noise.PENALTY and v.rule == "answered"


def test_real_idea_passes_and_filters_can_be_switched_off():
    assert classify(post("r4", "Is there a tool to send Typeform leads to HubSpot?", IDEA_TEXT)) is None
    s = Settings()
    s.filters["too_short"] = False
    p = post("r5", "Any app for this?", "", score=1, comments=0)
    assert noise.classify(p, signals.detect(p.full_text), s.filters) is None


def test_dedupe_keeps_best_copy():
    a = post("r6", "Same post", IDEA_TEXT, score=5)
    b = post("r7", "Same post", IDEA_TEXT, score=50)
    out = noise.dedupe([a, b])
    assert [p.uid for p in out] == ["r7"]


# ------------------------------------------------------------- money and competitor fixes
def test_damage_is_not_money_and_price_anchors_are_clean():
    sig = signals.detect("Told the tool to reboot a server, it destroyed containers and cost me $10,000. Broken app.")
    assert not sig.current_spend and not sig.price_anchors
    anchors = signals.price_anchors("Status line shows Σ$2.06 | 45% ctx. HubSpot is too expensive at $300/month for us.")
    assert anchors == ["HubSpot is too expensive at $300/month for us."]


def test_close_is_not_a_competitor_as_a_verb():
    found = signals.find_competitors("Close the window and reopen the app. Then close it again. The tool is slow.")
    assert "Close" not in found
    found = signals.find_competitors("We moved from Close to HubSpot because Close is clunky.")
    assert "Close" in found


def test_github_query_uses_labels():
    q = build_query('"feature request"', 90, 10, 'enhancement,feature', True)
    assert "label:enhancement,feature" in q and "-label:bug" in q and "is:issue" in q


# ------------------------------------------------------------- hiding, lists, AI
def _store_with(tmp_path, posts):
    st = Store(tmp_path / "t.db")
    st.upsert_posts(posts)
    return st


def test_hide_keep_and_lists(tmp_path):
    good = post("r10", "Is there a tool to send Typeform leads to HubSpot?", IDEA_TEXT)
    other = post("r11", "How do I automate invoice reminders for my clients?",
                 "I'm a freelancer and chase unpaid invoices manually every week in Excel. Would pay for a simple tool.")
    hiring = post("r12", "Hiring: looking for a developer to build a CRM sync tool",
                  "Our agency needs a tool that syncs leads. Budget is $2000.")
    bug = post("gh:x#1", "Crash on export", "Steps to reproduce: export. Expected behavior: file. Error: crash. v1.2.3 tool",
               source="github")
    st = _store_with(tmp_path, [good, other, hiring, bug])
    s = settings_for(tmp_path)
    data = pipeline.analyze(s, st)
    ids = {i.id for i in data.ideas}
    assert "r10" in ids and "r12" not in ids and "gh:x#1" not in ids
    assert [p.uid for p in data.hiring] == ["r12"]
    assert any(h["uid"] == "gh:x#1" and h["by"] == "filter" for h in data.hidden)

    idea = pipeline.find_idea(data.ideas, "r10")
    pipeline.hide_idea(st, idea)
    data = pipeline.analyze(s, st)
    assert "r10" not in {i.id for i in data.ideas}
    assert any(h["idea_id"] == "r10" and h["by"] == "you" for h in data.hidden)

    st.unhide_idea("r10")
    st.keep(["gh:x#1"])
    ids = {i.id for i in pipeline.analyze(s, st).ideas}
    assert "r10" in ids


def test_ai_check_scores_and_hides(tmp_path, monkeypatch):
    good = post("r20", "Is there a tool to send Typeform leads to HubSpot?", IDEA_TEXT)
    meh = post("r21", "How do I automate invoice reminders for my clients?",
               "I'm a freelancer and chase unpaid invoices manually every week in Excel. Would pay for a simple tool.")
    st = _store_with(tmp_path, [good, meh])
    s = settings_for(tmp_path)
    ideas = pipeline.load_ideas(s, st)
    reply = json.dumps([
        {"id": "r20", "post_type": "product idea", "ratings": {"demand": 4, "money": 5, "gap": 4, "effort": 4, "reach": 4, "fit": 5},
         "money_quote": "I'd pay $20/month for a simple tool.", "reason": "clear pain"},
        {"id": "r21", "post_type": "support question", "ratings": {"demand": 2, "money": 4, "gap": 2, "effort": 4, "reach": 3, "fit": 3},
         "money_quote": "I would definitely pay $500 for this", "reason": "how-to"},
    ])
    monkeypatch.setattr(runner, "run", lambda *a, **k: "Here you go:\n```json\n" + reply + "\n```")
    results = analyze.ai_check(ideas, s, st, provider="claude")
    assert len(results) == 2
    # invented quote -> money 1
    r21 = next(r for r in results if r["id"] == "r21")
    assert r21["ratings"]["money"] == 1 and r21["money_quote"] == ""
    data = pipeline.analyze(s, st)
    r20 = pipeline.find_idea(data.ideas, "r20")
    assert r20.ai_total is not None and r20.ai_ratings["money"] == 5
    assert "r21" not in {i.id for i in data.ideas}
    assert any(h["by"] == "ai" and "support question" in h["reason"] for h in data.hidden)
    assert pipeline.filter_ideas(data.ideas, sort_by="ai")[0].id == "r20"


def test_rising_and_watch_words(tmp_path):
    a = post("r30", "Is there a tool to send Typeform leads to HubSpot?", IDEA_TEXT, age_days=1)
    b = post("r31", "Tool to send Typeform leads to HubSpot automatically?", IDEA_TEXT + " Same problem here.", age_days=2)
    st = _store_with(tmp_path, [a, b])
    s = settings_for(tmp_path)
    s.watch_words = ["typeform", "invoice"]
    ideas = pipeline.load_ideas(s, st)
    top = ideas[0]
    assert top.rising and top.recent_posts == 2
    assert top.watch_hits == ["typeform"]
    assert pipeline.filter_ideas(ideas, watch_only=True)
    m = pipeline.watch_matches(s, st.new_posts_since(0))
    assert set(m) == {"typeform"} and len(m["typeform"]) == 2


def test_newest_added_sort(tmp_path):
    old = post("n1", "Is there a tool to send Typeform leads to HubSpot?", IDEA_TEXT, age_days=1)
    st = _store_with(tmp_path, [old])
    # first_seen is set when the post is first stored: backdate it so the later one is "newer"
    st.db.execute("UPDATE posts SET first_seen = ?", (NOW - 3 * DAY,))
    st.db.commit()
    new = post("n2", "Is there a tool to chase unpaid invoices for freelancers?",
               "I freelance with 15 clients and spend 4 hours a week chasing late invoices by email. FreshBooks is "
               "too expensive at $50/month for me. I'd pay $10/month for a simple reminder tool.", age_days=5)
    st.upsert_posts([new])
    assert st.get_post("n2").first_seen > st.get_post("n1").first_seen
    ideas = pipeline.load_ideas(settings_for(tmp_path), st)
    ordered = pipeline.filter_ideas(ideas, sort_by="newest")
    assert ordered[0].posts[0].uid == "n2"


def test_search_delete_and_backup(tmp_path):
    st = _store_with(tmp_path, [post("import:1", "Typeform to HubSpot sync", IDEA_TEXT, source="import"),
                                post("r40", "Other thing", "about invoices and tools for my small business team")])
    total, found = st.search_posts("hubspot")
    assert total == 1 and found[0].uid == "import:1"
    st.star("r40", "Other thing")
    st.hide(["r40"], "r40", "Other thing")
    backup = st.export_user_data()
    assert st.delete_posts("import", "test") == 1
    st2 = Store(tmp_path / "other.db")
    counts = st2.import_user_data(json.loads(json.dumps(backup)))
    assert counts["notebook"] == 1 and counts["hidden"] == 1 and counts["imported_posts"] == 1
    assert st2.search_posts("hubspot")[0] == 1


def test_brief_and_schedule(tmp_path):
    st = _store_with(tmp_path, [post("r50", "Is there a tool to send Typeform leads to HubSpot?", IDEA_TEXT)])
    idea = pipeline.load_ideas(settings_for(tmp_path), st)[0]
    text = brief.build_brief(idea, Profile(), {"product": "Typeform to HubSpot lead router", "price_guess": "$19/month"})
    for heading in ("## Problem", "## Evidence", "## MVP scope", "## Pricing", "Typeform to HubSpot lead router", "$19/month"):
        assert heading in text
    path = brief.save_brief(idea, text, tmp_path / "briefs")
    assert path.exists()
    units = schedule.unit_files("08:30")
    assert "OnCalendar=*-*-* 08:30:00" in units["wouldpay-refresh.timer"]
    assert "refresh --notify-watch" in units["wouldpay-refresh.service"]
    try:
        schedule.unit_files("8am")
        raise AssertionError("bad time accepted")
    except ValueError:
        pass


def test_parse_json_array():
    assert runner.parse_json('blah [{"a": 1}] end') == [{"a": 1}]
    assert runner.parse_json('{"b": [1, 2]}') == {"b": [1, 2]}


def test_settings_new_keys_roundtrip(tmp_path):
    from wouldpay.config import load, save
    s = Settings()
    s.filters["article"] = False
    s.watch_words = ["invoice"]
    s.github_labels = "enhancement"
    path = save(s, tmp_path / "c.toml")
    s2 = load(path)
    assert s2.filters["article"] is False and s2.filters["bug_report"] is True
    assert s2.watch_words == ["invoice"] and s2.github_labels == "enhancement"


def test_feature_requests_with_versions_are_not_bugs():
    p = post("gh:aws/emu#5", "Add persistence to maintain data across restarts",
             "Version: 1.4.2. Right now all data is lost when the emulator restarts. Expected behavior: data is kept. "
             "Would be great for our team's local testing workflow.", source="github", tags="enhancement")
    v = classify(p)
    assert v is None or v.rule != "bug_report"
    q = post("gh:x/y#9", "[BUG] 2.1.323 removed the status line with no replacement",
             "After upgrading to 2.1.323 the status line is gone. We pay $200/month for this tool.", source="github")
    assert classify(q).action == noise.HIDE


def test_link_posts_with_discussion_are_not_too_short():
    p = post("hn:1", "Friday – an open-source alternative to Devin", "", source="hn", score=120, comments=45)
    v = classify(p)
    assert v is None or v.rule != "too_short"


def test_launch_posts_are_self_promotion():
    p = post("hn:2", "Show HN: OmniDiff – compare any two documents", "We built a tool that diffs PDFs and Word "
             "files for legal teams and agencies. Pricing starts at $29/month.", source="hn")
    assert classify(p).rule == "self_promo"


def test_bundled_claude_fallback(tmp_path, monkeypatch):
    exe = tmp_path / ".config/Claude/claude-code/2.1.330/abc/claude"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(runner.shutil, "which", lambda name: None)
    cmd = runner.resolve("claude")
    assert cmd and cmd[0] == str(exe) and "--tools" in cmd


def test_issue_form_feature_request_and_opinion_threads():
    p = post("gh:hashicorp/az#1", "Allow to deploy app service, functions etc. with .NET11",
             "### Steps to Reproduce\nterraform apply\n### Expected Behaviour\nworks\n### Actual Behaviour\nerror\n"
             "```hcl\nresource x {}\n```\nOur team needs this tool support.", source="github", tags="enhancement,service/app-service")
    v = classify(p)
    assert v is None or v.rule != "bug_report"
    for title in ("Tell HN: Don't use AI to write your comments", "Ask HN: Is AI hype cooling down?",
                  "What's Left for Software Developers", "I'm Scared of AI"):
        q = post("hn:t", title, "Long discussion about tools, automation and software for teams and what comes next "
                 "for developers in this industry.", source="hn")
        assert classify(q) and classify(q).rule == "article", title

"""Grouping: unrelated posts that share only an app, story or site name stay apart; real repeats still group.

The "must not group" cases are modelled on false merges seen in a real database (shortened, no personal data).
"""

import time

from wouldpay.brain.group import group, own_text, post_tokens
from wouldpay.models import Post

NOW = time.time()


def _p(uid, title, text="", source="hn", community="Ask HN", kind="post", url=""):
    return Post(uid=uid, source=source, community=community, title=title, text=text, score=0, num_comments=0,
                created_utc=NOW, url=url or f"https://example.com/{uid}", kind=kind)


def _review(uid, title, text, app):
    return _p(uid, f"{title} (1★ review of {app})", text, source="appstore", community=f"App Store: {app[:40]}")


def _grouped(posts):
    return [{p.uid for p in g} for g in group(posts, tokens_of=post_tokens)]


def _apart(posts):
    return all(len(g) == 1 for g in _grouped(posts))


def test_reviews_of_one_app_do_not_group_on_the_app_name():
    zoho = "Zoho CRM - Sales & Marketing"
    assert _apart([
        _review("a1", "Constantly Crashes", "The app constantly crashes when I open a contact record.", zoho),
        _review("a2", "Can't login", "Two factor code never arrives so I cannot sign in on my phone.", zoho),
        _review("a3", "Invalid phone number", "Cannot enter a phone number with an extension, keeps saying invalid.", zoho),
        _review("a4", "Overwrites xlsx default", "It made itself the default program for spreadsheets on my phone.", zoho),
    ])
    sling = "Sling: Employee Scheduling App"
    assert _apart([
        _review("s1", "Laggy app", "Shift swaps take forever to load and the calendar freezes.", sling),
        _review("s2", "Church people are not employees", "We schedule volunteers and the wording says employees.", sling),
        _review("s3", "Keeps loading", "Stuck on the loading screen every morning since the update.", sling),
    ])
    simple = "Invoice Simple: Invoice Maker"
    assert _apart([
        _review("i1", "Money grab", "They keep raising the price of the yearly plan.", simple),
        _review("i2", "Won't let me log in", "Password reset email never comes, locked out of my invoices.", simple),
        _review("i3", "Update for Duo", "The new update removed the dark theme I liked.", simple),
    ])


def test_reviews_of_two_invoice_apps_do_not_group():
    assert _apart([
        _review("x1", "Scam", "Charged me after I deleted my account, invoice maker kept billing.", "Invoice Maker ▸ Estimate App"),
        _review("x2", "It won't let me delete", "Cannot delete an old invoice, the button does nothing.",
                "Invoice Simple: Invoice Maker"),
    ])


def test_comments_on_one_story_do_not_group_on_the_story_title():
    story = "Credit card skimming scripts using WebRTC found on popular shopping sites"
    posts = [
        _p("c1", story, "Virtual cards with a per-merchant limit make this much less painful.", kind="comment",
           community="HN comment"),
        _p("c2", story, "Asymmetric cryptography is already in widespread use for card payments.", kind="comment",
           community="HN comment"),
        _p("c3", story, "Content security policy would have blocked the outbound peer connection.", kind="comment",
           community="HN comment"),
    ]
    assert own_text(posts[0]).strip().startswith("Virtual cards")
    assert _apart(posts)


def test_for_hire_post_does_not_group_with_a_how_to_article():
    assert _apart([
        _p("f1", "Make and n8n automation builds, fixed price, scoped in writing",
           "Small automation studio building CRM lead workflows for agencies.", source="feed",
           community="Make community"),
        _p("f2", "Duplicate leads in CRM: build a safer n8n deduplication workflow",
           "Separate webhook retries from repeat inquiries and merge contacts.", source="devto",
           community="dev.to #automation"),
    ])


def test_real_repeats_still_group():
    # The same request, worded differently, in two places.
    a = _p("r1", "Is there a tool to sync Stripe invoices into QuickBooks?",
           "Every month I copy Stripe invoices into QuickBooks by hand.", source="reddit", community="r/smallbusiness")
    b = _p("r2", "Looking for an app that syncs Stripe invoices to QuickBooks",
           "Copying Stripe payouts and invoices into QuickBooks takes me a day.", source="hn", community="Ask HN")
    # A cross-post: same title and text on Reddit and HN.
    c = _p("r3", "Agency owners: how do you send monthly SEO reports to clients?",
           "We build client SEO reports from Search Console and GA4 in slides.", source="reddit", community="r/agency")
    d = _p("r4", "Agency owners: how do you send monthly SEO reports to clients?",
           "We build client SEO reports from Search Console and GA4 in slides.", source="hn", community="Ask HN")
    unrelated = _p("r5", "Best way to track gym workouts offline?", "Need a simple log for sets and reps.")
    groups = _grouped([a, c, b, d, unrelated])
    assert {"r1", "r2"} in groups and {"r3", "r4"} in groups and {"r5"} in groups


def test_web_result_site_name_does_not_count():
    g2 = "https://www.g2.com/products/acme-crm/reviews"
    assert _apart([
        _p("w1", "Acme CRM reviews", "I wish it had a proper Gmail sync for shared inboxes.", source="search",
           community="g2.com", url=g2),
        _p("w2", "Acme CRM reviews", "Reporting dashboards are slow and exports break on large lists.", source="search",
           community="g2.com", url=g2 + "?page=2"),
    ])


def test_forum_feed_footer_does_not_count():
    footer = "\n\n            \n5 posts - 5 participants\n\n            \nRead full topic"
    assert _apart([
        _p("d1", "Is there a way to import available items automatically?", "Going through everything by hand is tiresome."
           + footer, source="feed", community="Shopify community"),
        _p("d2", "What is the benefit of this community?", "Why not ask everything to an AI instead?" + footer,
           source="feed", community="Shopify community"),
    ])

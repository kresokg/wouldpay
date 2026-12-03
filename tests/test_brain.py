from sample_data import HN_HITS, REDDIT_LISTING

from wouldpay.brain import proof, signals
from wouldpay.brain.score import build_ideas, score_post
from wouldpay.config import Profile
from wouldpay.sources.hn import parse_hits
from wouldpay.sources.reddit import parse_listing


def _posts():
    return parse_listing(REDDIT_LISTING) + parse_hits(HN_HITS)


def test_money_signals():
    s = signals.detect("I'd pay $50/mo. We pay $300/month for HubSpot and it's too expensive. Takes 10 hours a week.")
    assert s.pay_intent and s.current_spend and s.loss
    assert "HubSpot" in s.competitors and s.competitors["HubSpot"]


def test_non_software_and_self_promo_filtered():
    posts = {p.uid: p for p in _posts()}
    assert score_post(posts["reddit:a5"]) is None  # bakery
    sp = score_post(posts["reddit:a6"])  # "I built ... check it out"
    assert sp is None or sp.score < 3


def test_red_flags():
    s = signals.detect("A tool for my patients' medical records that posts to TikTok")
    assert "Regulated field (health, finance, legal)" in s.red_flags
    assert "Depends on one platform's API" in s.red_flags


def test_opportunity_types():
    assert signals.detect("I copy paste between Stripe and Sheets").opportunity == "missing integration"
    assert signals.detect("Looking for a cheaper alternative to Hootsuite").opportunity == "cheaper alternative"


def test_proof_extraction():
    found = {p.post.uid: p for x in _posts() if (p := proof.extract(x))}
    assert found["reddit:a4"].monthly_usd == 4000 and found["reddit:a4"].customers == 180
    assert found["hn:9002"].claim == "$2.1k MRR"
    assert "reddit:a1" not in found  # "too expensive at $300/month" is not a revenue story


def test_ideas_ranked_and_grouped():
    posts = _posts()
    proofs = [p for x in posts if (p := proof.extract(x))]
    ideas = build_ideas(posts, Profile(), proofs)
    labels = [i.label for i in ideas]
    assert "Opening a bakery, need advice on ovens" not in labels
    top = ideas[0]
    assert {p.uid for p in top.posts} == {"reddit:a1", "reddit:a2"}  # the two reporting posts grouped
    assert top.ratings.money == 5
    assert "agency owner" in top.buyers
    assert all(1 <= v <= 5 for i in ideas for v in i.ratings.as_dict().values())
    # proof posts are not shown as ideas
    assert not any(i.id in ("reddit:a4", "reddit:a8") for i in ideas)
    compact = top.compact()
    assert len(compact["snippet"]) <= 200 and compact["link"].startswith("https://")


def test_proof_cross_posts_are_merged():
    from dataclasses import replace

    lead = {p.uid: p for p in _posts()}["reddit:a4"]
    copy = replace(lead, uid="reddit:a4-copy", community="indiehackers", score=1, num_comments=0)
    proofs = proof.dedupe(proof.rank([p for x in (lead, copy) if (p := proof.extract(x))]))
    assert len(proofs) == 1
    assert proofs[0].post.uid == "reddit:a4" and proofs[0].uids == {"reddit:a4", "reddit:a4-copy"}
    assert proofs[0].communities == [lead.community, "indiehackers"]
    # neither copy leaks into the ideas list
    ideas = build_ideas([lead, copy], Profile(), proofs)
    assert not any(p.uid in proofs[0].uids for i in ideas for p in i.posts)


def _post(title, text, kind="post"):
    from wouldpay.models import Post

    return Post(uid="t:1", source="reddit", community="r/SaaS", title=title, text=text, score=1, num_comments=0,
                created_utc=0, url="https://example.com/t1", kind=kind)


def test_prices_and_cost_complaints_are_not_revenue():
    """A price someone pays ("too expensive at $300/month") is not a founder earning $300 a month."""
    not_revenue = [
        ("Our team uses HubSpot for the SaaS", "It's too expensive at $300/month and the reporting is slow.", "comment"),
        ("HubSpot alternatives", "We pay $300/month for HubSpot, our app needs something cheaper.", "post"),
        ("Pricing rant", "Our startup is paying $49 per month for Zapier and I hate it.", "post"),
        ("Our tool costs $20/month", "We launched our app last week, it costs $20/month.", "post"),
        ("Launch", "Our app is $15/month for the pro plan, launched last week.", "post"),
        ("re: reports", "I run a small agency with 14 clients. AgencyAnalytics is too expensive at $300/month for us. "
         "I'd pay $50/mo for something simple. Our app stack is a mess.", "comment"),
    ]
    for title, text, kind in not_revenue:
        assert proof.extract(_post(title, text, kind)) is None, text


def test_real_revenue_still_found_next_to_prices():
    cases = {
        "After 8 months my app is at $3,000 MRR with 120 paying customers.": 3000,
        "Our SaaS now makes $5k a month in revenue.": 5000,
        "Our app costs $20/month and we just crossed $2,000/month in revenue.": 2000,  # price first, revenue second
        "My SaaS makes $4k a month now. Hosting costs $200 a month.": 4000,
        "We charge $29/month and our SaaS is now making $1.5k per month.": 1500,
    }
    for text, monthly in cases.items():
        found = proof.extract(_post("Milestone update", text))
        assert found and found.monthly_usd == monthly, text

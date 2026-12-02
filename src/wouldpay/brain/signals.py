"""Rule-based signal detection: the free, offline layer of the brain.

Every detector takes plain text and returns what it found, so results can be
shown to the user as reasons ("says they'd pay", "uses spreadsheets today").
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache


class PatternSet(list):
    """A list of compiled patterns plus one combined regex, so a text is scanned once instead of N times."""

    def __init__(self, patterns: list[str]):
        super().__init__(re.compile(p, re.I) for p in patterns)
        self.combined = re.compile("|".join(f"(?:{p})" for p in patterns), re.I)


def _rx(patterns: list[str]) -> PatternSet:
    return PatternSet(patterns)


# ---------------------------------------------------------------- money
PAY_INTENT = _rx([
    r"\bi'?d (happily |gladly |definitely )?pay\b", r"\bwould (happily |gladly |definitely )?pay\b",
    r"\bwilling to pay\b", r"\btake my money\b", r"\bi'?ll pay\b", r"\bpay good money\b",
    r"\bworth \$\s?\d+", r"\bhappy to pay\b", r"\bshut up and take\b",
])
CURRENT_SPEND = _rx([
    r"\bwe pay\b", r"\bi pay\b", r"\bpaying (for|\$?\d+)", r"\$\s?\d[\d,.]*\s?k?\s?(/|per |a )\s?(mo|month|yr|year|seat|user)\b",
    r"\btoo expensive\b", r"\boverpriced\b", r"\bcancel+(ed|ing)? (my |our )?subscription",
    r"\bprice (hike|increase)\b", r"\bpricing (is|got) (crazy|insane|ridiculous)", r"\bcosts? (us|me) \$\s?\d[\d,.]*\s?k?\s?(/|per |a |every )\s?(mo|month|yr|year|seat|user|week)\b",
])
LOSS = _rx([
    r"\b\d+\+?\s*(hours?|hrs?)\s*(a|per|each|every)\s*(day|week|month)\b",
    r"\blos(e|ing) (leads|money|customers|clients|sales|deals)\b", r"\bwast(e|ing) (of )?(time|hours|money)\b",
    r"\btakes forever\b", r"\bmanually\b", r"\bby hand\b", r"\bevery (single )?(day|week|month)\b",
    r"\bhours (of|on) (manual|copy)", r"\brepetitive\b",
])
BUSINESS = _rx([
    r"\bagenc(y|ies)\b", r"\bclients?\b", r"\bour team\b", r"\bmy team\b", r"\binvoic(e|es|ing)\b", r"\bleads?\b",
    r"\bcrm\b", r"\bb2b\b", r"\bmy (small )?business\b", r"\bsmall business\b", r"\bemployees\b", r"\bcustomers\b",
    r"\bfreelanc", r"\bcontractors?\b", r"\bbookkeep", r"\bshopify\b", r"\bstore\b", r"\bpayroll\b", r"\bpipeline\b",
])
PAIN = _rx([
    r"\bis there (a|an|any) (tool|app|software|service|way|saas|plugin|extension)\b",
    r"\bdoes anyone (know|use) (a|of|an)\b", r"\blooking for (a|an) (tool|app|software|solution)\b",
    r"\balternative to\b", r"\bfrustrat", r"\bnightmare\b", r"\bi hate\b", r"\btedious\b",
    r"\bhow (do|can|should) (i|you|we) automate\b", r"\bcopy(ing)?[- ]?(and[- ])?past(e|ing)\b",
    r"\bdrives me (crazy|nuts)\b", r"\bpain in the\b", r"\bstruggl", r"\bsucks\b", r"\bwish there (was|were)\b",
    r"\bso annoying\b", r"\bkilling me\b", r"\bthere has to be a better way\b",
])
WORKAROUND = _rx([
    r"\bspreadsheets?\b", r"\bgoogle sheets?\b", r"\bexcel\b", r"\bvirtual assistant\b", r"\bva\b",
    r"\bhired (someone|a)\b", r"\bintern\b", r"\bzapier\b", r"\bmake\.com\b", r"\bn8n\b", r"\bscripts?\b",
    r"\bduct[- ]tape", r"\bhack(ed|y)? (it )?together\b", r"\bworkaround\b", r"\bnotion template\b",
    r"\bairtable\b", r"\bmanually\b", r"\bby hand\b", r"\bcopy(ing)?[- ]?(and[- ])?past",
])
SOFTWARE = _rx([
    r"\bapps?\b", r"\btools?\b", r"\bsaas\b", r"\bsoftware\b", r"\bautomat", r"\bplugins?\b", r"\bextensions?\b",
    r"\bapi\b", r"\bdashboards?\b", r"\bspreadsheets?\b", r"\bscripts?\b", r"\bintegrat", r"\bworkflows?\b",
    r"\bzapier\b", r"\bn8n\b", r"\bcrm\b", r"\bchrome\b", r"\bwebsite\b", r"\bplatform\b", r"\bbot\b",
    r"\bsync", r"\bexport", r"\breport(s|ing)?\b", r"\bnotifications?\b", r"\bdatabase\b",
])
NON_SOFTWARE = _rx([
    r"\brestaurant", r"\bfood truck", r"\bbakery\b", r"\bcoffee shop\b", r"\bcafe\b", r"\bclothing\b", r"\bt-?shirts?\b",
    r"\bapparel\b", r"\bphysical product", r"\breal estate\b", r"\brental propert", r"\bfranchise\b", r"\bvending\b",
    r"\bsalon\b", r"\bretail store\b", r"\bcleaning business\b", r"\blawn\b", r"\blandscaping\b", r"\bcar wash\b",
    r"\blaundromat\b", r"\bdropshipping\b", r"\bamazon fba\b", r"\bprint on demand\b",
])
SELF_PROMO = _rx([
    r"\bi (just )?(built|made|launched|created|shipped)\b", r"\bcheck (it )?out\b", r"\bfeedback on my\b",
    r"\bwe just launched\b", r"\bintroducing\b", r"\bmy (new )?(app|tool|saas|startup|product) (is|helps)\b",
    r"\bwaitlist\b", r"\bproduct hunt\b",
])

# ---------------------------------------------------------------- categories & types
CATEGORIES: dict[str, list[re.Pattern]] = {
    "marketing": _rx([r"\bseo\b", r"\bads?\b", r"\bsocial media\b", r"\bemail marketing\b", r"\bnewsletter", r"\bcontent\b",
                      r"\bcampaigns?\b", r"\binstagram\b", r"\btiktok\b", r"\blinkedin\b", r"\banalytics\b", r"\bppc\b",
                      r"\bgoogle ads\b", r"\bcopywriting\b", r"\bmarketing\b", r"\bbrand", r"\binfluencer"]),
    "automation": _rx([r"\bautomat", r"\bworkflows?\b", r"\bzapier\b", r"\bn8n\b", r"\bmake\.com\b", r"\bmanually\b",
                       r"\bcopy(ing)?[- ]?(and[- ])?past", r"\bby hand\b", r"\bscripts?\b", r"\bintegrat", r"\brepetitive\b"]),
    "sales": _rx([r"\bcrm\b", r"\bpipeline\b", r"\boutreach\b", r"\bcold (email|call)", r"\bprospect", r"\bleads?\b",
                  r"\bsales\b", r"\bdeals?\b"]),
    "ecommerce": _rx([r"\bshopify\b", r"\betsy\b", r"\bamazon seller", r"\becommerce\b", r"\be-commerce\b", r"\binventory\b",
                      r"\bwoocommerce\b", r"\borders?\b"]),
    "finance": _rx([r"\binvoic", r"\bbookkeep", r"\baccounting\b", r"\bquickbooks\b", r"\bxero\b", r"\bexpenses?\b",
                    r"\btax(es)?\b", r"\bpayroll\b", r"\breceipts?\b"]),
    "developer": _rx([r"\bdevelopers?\b", r"\bgithub\b", r"\bdeploy", r"\bci/cd\b", r"\bcode\b", r"\bdevops\b", r"\bapi\b",
                      r"\bkubernetes\b", r"\blogs?\b"]),
    "operations": _rx([r"\bscheduling\b", r"\bonboarding\b", r"\bhiring\b", r"\bproject management\b", r"\btimesheets?\b",
                       r"\bsupport tickets?\b", r"\bcustomer support\b", r"\bdocuments?\b", r"\bcompliance\b"]),
}

BUYER_ROLES: dict[str, list[re.Pattern]] = {
    "agency owner": _rx([r"\bagenc(y|ies)\b"]),
    "freelancer": _rx([r"\bfreelanc"]),
    "bookkeeper / accountant": _rx([r"\bbookkeep", r"\baccountants?\b", r"\bcpa\b"]),
    "ecommerce seller": _rx([r"\bshopify\b", r"\betsy seller", r"\bstore owner", r"\becommerce\b", r"\bamazon seller"]),
    "marketer": _rx([r"\bmarketers?\b", r"\bmarketing (team|manager|lead)\b", r"\bsocial media manager"]),
    "sales team": _rx([r"\bsales (team|rep|reps|manager)\b", r"\bsdrs?\b", r"\baccount executives?\b"]),
    "founder": _rx([r"\bfounders?\b", r"\bco-?founder\b", r"\bmy startup\b"]),
    "developer": _rx([r"\bdevelopers?\b", r"\bdevs\b", r"\bengineers?\b"]),
    "consultant / coach": _rx([r"\bconsultants?\b", r"\bcoach(es|ing)?\b"]),
    "recruiter": _rx([r"\brecruit(er|ers|ing)\b"]),
    "real estate agent": _rx([r"\brealtors?\b", r"\breal estate agents?\b"]),
    "content creator": _rx([r"\bcreators?\b", r"\byoutubers?\b", r"\bpodcast", r"\bnewsletter (writer|owner)"]),
    "small business owner": _rx([r"\bsmall business\b", r"\bmy business\b", r"\bbusiness owner"]),
    "IT / sysadmin": _rx([r"\bsysadmin", r"\bit (team|department|admin)\b", r"\bmsp\b"]),
    "project manager": _rx([r"\bproject managers?\b", r"\bpms?\b"]),
}

SIZE = [
    ("solo", _rx([r"\bsolo\b", r"\bjust me\b", r"\bone[- ]person\b", r"\bsolopreneur", r"\bfreelanc"])),
    ("small team", _rx([r"\bsmall team\b", r"\bteam of (\d|[a-z]+)\b", r"\b\d{1,2} (employees|people|staff)\b", r"\bsmall business\b"])),
    ("mid-size or larger", _rx([r"\benterprise\b", r"\b\d{3,} (employees|people)\b", r"\bfortune 500\b"])),
]

KNOWN_TOOLS = [
    "Zapier", "Make.com", "n8n", "HubSpot", "Salesforce", "Pipedrive", "Mailchimp", "Klaviyo", "ConvertKit", "Kit",
    "Beehiiv", "Substack", "Hootsuite", "Buffer", "Sprout Social", "Canva", "Figma", "Notion", "Airtable", "ClickUp",
    "Asana", "Trello", "Monday.com", "Jira", "Slack", "QuickBooks", "Xero", "FreshBooks", "Stripe", "PayPal",
    "Shopify", "WooCommerce", "Etsy", "Semrush", "Ahrefs", "Moz", "Google Analytics", "GA4", "Looker Studio",
    "Tableau", "Power BI", "Calendly", "Typeform", "Jotform", "DocuSign", "PandaDoc", "Apollo", "Lemlist",
    "Instantly", "Sales Navigator", "ZoomInfo", "Intercom", "Zendesk", "Freshdesk", "Gorgias", "Webflow",
    "WordPress", "Wix", "Squarespace", "Bubble", "Retool", "Google Sheets", "Excel", "ChatGPT", "Jasper",
    "Grammarly", "Loom", "Descript", "Otter", "Fireflies", "Toggl", "Harvest", "Gusto", "Rippling", "Deel",
    "Close", "Copper", "Keap", "ActiveCampaign", "GoHighLevel", "Hunter", "Clay", "Phantombuster", "Later",
    "Metricool", "SocialBee", "Agorapulse", "Brevo", "Sendinblue", "Constant Contact", "Postmark", "Twilio",
    "Gong", "Outreach", "Salesloft", "Smartlead", "Lusha", "Wave", "Bench", "Expensify", "Ramp", "Brex",
    "Dext", "Hubstaff", "Basecamp", "Linear", "Confluence", "Coda", "Smartsheet", "Wrike", "Teamwork",
    "Help Scout", "Front", "Superhuman", "Mixpanel", "Amplitude", "Hotjar", "Matomo", "Plausible",
    "Supermetrics", "Funnel.io", "Databox", "AgencyAnalytics", "Whatagraph", "SE Ranking", "Surfer",
    "Clearscope", "Frase", "Jasper", "Writesonic", "Copy.ai", "Lovable", "Bolt", "Cursor", "Vercel",
]
# Ambiguous everyday words only count when capitalised in the original text.
_CASE_SENSITIVE = {"Kit", "Close", "Later", "Wave", "Bench", "Front", "Linear", "Bolt", "Clay", "Outreach",
                   "Harvest", "Copper", "Hunter", "Otter", "Ramp", "Excel", "Moz", "Coda", "Make.com"}
_TOOL_RX = {
    t: re.compile(r"(?<![\w.])" + re.escape(t) + r"(?![\w])", 0 if t in _CASE_SENSITIVE else re.I)
    for t in dict.fromkeys(KNOWN_TOOLS)
}
_TOOLS_CI = sorted((t for t in _TOOL_RX if t not in _CASE_SENSITIVE), key=len, reverse=True)
_TOOLS_CS = sorted((t for t in _TOOL_RX if t in _CASE_SENSITIVE), key=len, reverse=True)
_ANY_TOOL_CI = re.compile(r"(?<![\w.])(?:" + "|".join(re.escape(t) for t in _TOOLS_CI) + r")(?![\w])", re.I)
_ANY_TOOL_CS = re.compile(r"(?<![\w.])(?:" + "|".join(re.escape(t) for t in _TOOLS_CS) + r")(?![\w])")
_CANON = {t.lower(): t for t in _TOOLS_CI}
NEGATIVE = re.compile(
    r"\b(expensive|pricey|overpriced|can'?t|cannot|doesn'?t|does not|won'?t|lacks?|missing|clunky|slow|buggy|hate|"
    r"limited|overkill|complicated|sucks|terrible|annoying|bloated|confusing|broken|too much|frustrat|nightmare|"
    r"only (lets|allows)|no way to|not great|awful|painful)\b",
    re.I,
)

OPPORTUNITY_TYPES: list[tuple[str, list[re.Pattern]]] = [
    ("missing integration", _rx([r"\bintegrat", r"\bsync(ing|s)?\b", r"\bcopy(ing)?[- ]?(and[- ])?past", r"\bdoesn'?t (talk|connect) to\b",
                                  r"\bexport\w* .{0,40}\bimport", r"\bbetween \w+ and \w+\b", r"\bconnect \w+ (to|with)\b"])),
    ("automate a manual task", _rx([r"\bmanually\b", r"\bby hand\b", r"\bevery (single )?(day|week|month)\b", r"\bautomat",
                                     r"\brepetitive\b", r"\bhours (a|per|every) (day|week)\b"])),
    ("cheaper alternative", _rx([r"\balternative to\b", r"\bcheaper\b", r"\btoo expensive\b", r"\boverpriced\b",
                                  r"\bfree (version|alternative)\b", r"\bprice (hike|increase)\b"])),
    ("unbundled feature", _rx([r"\bonly (use|need)\b", r"\bjust need (one|the|a)\b", r"\bbloated\b", r"\boverkill\b",
                                r"\ball i (need|want) is\b", r"\b\d+% of (it|the features)\b"])),
]

RED_FLAGS: list[tuple[str, list[re.Pattern]]] = [
    ("Selling means slow enterprise sales", _rx([r"\benterprise\b", r"\bfortune 500\b", r"\bprocurement\b", r"\bsoc ?2\b",
                                                  r"\bit department\b", r"\bsecurity review\b"])),
    ("Regulated field (health, finance, legal)", _rx([r"\bhipaa\b", r"\bpatients?\b", r"\bmedical\b", r"\bhealth records\b",
                                                       r"\blegal advice\b", r"\blaw firm", r"\btax filing\b", r"\bfinancial advice\b",
                                                       r"\bbanking\b", r"\binsurance claims?\b", r"\bclinic\b"])),
    ("Depends on one platform's API", _rx([r"\btiktok\b", r"\binstagram\b", r"\blinkedin (automation|scrap|api)",
                                            r"\bfacebook (api|groups?)\b", r"\btwitter api\b", r"\bx api\b", r"\byoutube api\b",
                                            r"\breddit api\b", r"\bwhatsapp\b", r"\bseller central\b"])),
]
CONSUMER = _rx([r"\bmy (mom|dad|kids?|family|girlfriend|boyfriend|wife|husband)\b", r"\bpersonal use\b", r"\bhobby\b",
                r"\bfor fun\b", r"\bstudents?\b", r"\bfree app\b"])
CROWDED = _rx([r"\bso many (tools|apps|options)\b", r"\bhundreds of (tools|apps)\b", r"\btried (them all|everything)\b"])

HARD_BUILD = _rx([r"\bmarketplace\b", r"\bhardware\b", r"\bcompliance\b", r"\breal[- ]time video\b", r"\bnative (ios|android) app\b",
                  r"\bmachine learning model\b", r"\bbank(ing)? integration\b", r"\bpayments? processing\b"])

MONEY_AMOUNT = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?\s?[km]?\b(?:\s?(?:/|per |a )\s?(?:mo|month|yr|year|seat|user|hour|week))?", re.I)


@dataclass
class Signals:
    pay_intent: list[str] = field(default_factory=list)
    current_spend: list[str] = field(default_factory=list)
    loss: list[str] = field(default_factory=list)
    business: list[str] = field(default_factory=list)
    pain: list[str] = field(default_factory=list)
    workaround: list[str] = field(default_factory=list)
    software: int = 0
    non_software: int = 0
    self_promo: bool = False
    categories: list[str] = field(default_factory=list)
    buyers: list[str] = field(default_factory=list)
    size: str = ""
    competitors: dict[str, list[str]] = field(default_factory=dict)
    price_anchors: list[str] = field(default_factory=list)
    opportunity: str = "niche tool"
    red_flags: list[str] = field(default_factory=list)
    hard_build: bool = False

    @property
    def money_points(self) -> float:
        """Weighted money evidence. Saying "I'd pay" counts most, then current spend, then lost time.

        Each kind is capped (2 or 3 hits) so one post repeating the same phrase cannot inflate it.
        """
        return (3.0 * min(len(self.pay_intent), 2) + 2.5 * min(len(self.current_spend), 2)
                + 2.0 * min(len(self.loss), 2) + 1.0 * min(len(self.business), 3))

    @property
    def has_money_signal(self) -> bool:
        """Any sign of real money: willing to pay, already paying, or losing time/money. Business words alone do not count."""
        return bool(self.pay_intent or self.current_spend or self.loss)

    @property
    def is_software(self) -> bool:
        """About software, unless there is a non-software hint and only one weak software word."""
        if self.software == 0:
            return False
        return not (self.non_software and self.software < 2)


def _found(patterns, text: str, limit: int = 6) -> list[str]:
    """Distinct matches (lower-cased), at most `limit`."""
    if isinstance(patterns, PatternSet):
        out: list[str] = []
        for m in patterns.combined.finditer(text):
            v = m.group(0).strip().lower()
            if v and v not in out:
                out.append(v)
                if len(out) >= limit:
                    break
        return out
    return [m.group(0).strip().lower() for p in patterns if (m := p.search(text))]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+(?:-{3,}\n+)?", text) if s.strip() and s.strip() != "---"]


_SENTENCE_START = re.compile(r"(^|[.!?:\n]|[-*#>]\s?)\s*[\"'(\[]?$")
_VERB_AFTER = re.compile(r"\s+(the|this|that|it|a|an|all|out|to|up|down|off|in|on|#\d|and|or|button|window|tab|dialog)\b", re.I)


def _real_name(text: str, m: re.Match) -> bool:
    """Ambiguous names (Close, Front, Linear…) count only mid-sentence and not used as a plain verb or word."""
    before = text[max(0, m.start() - 4): m.start()]
    if _SENTENCE_START.search(text[max(0, m.start() - 6): m.start()]) or m.start() == 0:
        return False
    if _VERB_AFTER.match(text, m.end()):
        return False
    return not before.endswith("/")


def find_competitors(text: str) -> dict[str, list[str]]:
    """Known tools named in the text, each with up to 3 sentences that complain about it.

    A tool with complaints suggests a gap; a tool named without complaints is just context.
    """
    present = [_CANON[m.group(0).lower()] for m in _ANY_TOOL_CI.finditer(text)]
    present += [m.group(0) for m in _ANY_TOOL_CS.finditer(text) if _real_name(text, m)]
    found: dict[str, list[str]] = {}
    if not present:
        return found
    sentences = _sentences(text)
    for tool in dict.fromkeys(present):
        rx = _TOOL_RX[tool]
        complaints = [s[:160] for s in sentences if rx.search(s) and NEGATIVE.search(s)]
        found[tool] = complaints[:3]
    return found


_PRICE_CONTEXT = re.compile(r"\b(pay|paying|paid|price|pricing|priced|cost|costs|plan|subscription|month|monthly|mo|year|"
                            r"yearly|annual|seat|user|license|expensive|cheap|cheaper|budget|charge|charges|fee|worth)\b", re.I)
_DAMAGE = re.compile(r"\b(cost me|lost|damage|destroyed|fine[ds]?|bill (was|of)|refund|charged me twice|wasted)\b", re.I)
_CLEAN_AMOUNT = re.compile(r"(?:^|(?<=[\s(\[\"'~≈]))" + MONEY_AMOUNT.pattern, re.I)


def price_anchors(text: str) -> list[str]:
    """Sentences that talk about a price, e.g. "X is too expensive at $300/month".

    Skips code or log lines (mostly symbols), amounts glued to other characters ("Σ$2.06") and
    sentences about damage or losses ("it cost me $10,000"), which are not prices.
    """
    anchors: list[str] = []
    for sentence in _sentences(text):
        letters = sum(ch.isalpha() for ch in sentence)
        if len(sentence) < 15 or letters < 0.55 * len(sentence):
            continue
        if _CLEAN_AMOUNT.search(sentence) and _PRICE_CONTEXT.search(sentence) and not _DAMAGE.search(sentence):
            s = " ".join(sentence.split())
            anchors.append(s if len(s) <= 160 else s[:159] + "…")
        if len(anchors) >= 5:
            break
    return anchors


@lru_cache(maxsize=50_000)
def detect(text: str) -> Signals:
    """Run every detector on a text. Cached: the same text is never scanned twice. Do not mutate the result."""
    s = Signals()
    s.software = len(_found(SOFTWARE, text, limit=3))
    if s.software == 0 and (_ANY_TOOL_CI.search(text) or _ANY_TOOL_CS.search(text)):
        s.software = 1  # naming a software product (HubSpot, Stripe…) counts as a software topic
    if s.software == 0:
        return s  # not about software: skip the expensive detectors
    s.pay_intent = _found(PAY_INTENT, text)
    s.current_spend = _found(CURRENT_SPEND, text)
    s.loss = _found(LOSS, text)
    s.business = _found(BUSINESS, text)
    s.pain = _found(PAIN, text)
    s.workaround = _found(WORKAROUND, text)
    s.non_software = len(_found(NON_SOFTWARE, text))
    s.self_promo = bool(_found(SELF_PROMO, text))
    s.categories = [c for c, pats in CATEGORIES.items() if _found(pats, text)]
    s.buyers = [r for r, pats in BUYER_ROLES.items() if _found(pats, text)]
    for size, pats in SIZE:
        if _found(pats, text):
            s.size = size
            break
    s.competitors = find_competitors(text)
    s.price_anchors = price_anchors(text)
    for name, pats in OPPORTUNITY_TYPES:
        if _found(pats, text):
            s.opportunity = name
            break
    s.red_flags = [name for name, pats in RED_FLAGS if _found(pats, text)]
    if _found(CONSUMER, text) and not s.business:
        s.red_flags.append("Consumers may not pay")
    if sum(1 for c in s.competitors.values() if c) >= 4 or _found(CROWDED, text):
        s.red_flags.append("Crowded market")
    s.hard_build = bool(_found(HARD_BUILD, text))
    return s


def merge(sigs: list[Signals]) -> Signals:
    """Combine the signals of several posts (used for a group of similar posts)."""
    m = Signals()
    for s in sigs:
        for name in ("pay_intent", "current_spend", "loss", "business", "pain", "workaround", "categories",
                     "buyers", "red_flags", "price_anchors"):
            target = getattr(m, name)
            target.extend(v for v in getattr(s, name) if v not in target)
        m.software = max(m.software, s.software)
        m.non_software = max(m.non_software, s.non_software)
        m.hard_build = m.hard_build or s.hard_build
        m.size = m.size or s.size
        for tool, complaints in s.competitors.items():
            m.competitors.setdefault(tool, [])
            m.competitors[tool].extend(c for c in complaints if c not in m.competitors[tool])
    kinds = Counter(s.opportunity for s in sigs if s.opportunity != "niche tool")
    m.opportunity = kinds.most_common(1)[0][0] if kinds else "niche tool"
    return m


def idea_type(text: str, sig: Signals) -> str:
    """Rough kind of product to build, checked from most to least specific (extension, API, automation…)."""
    t = text.lower()
    if re.search(r"\b(chrome|browser|firefox) (extension|plugin|add-?on)\b", t):
        return "browser extension"
    if re.search(r"\bapi\b", t) and "developer" in sig.categories:
        return "API"
    if "automation" in sig.categories and sig.opportunity in ("automate a manual task", "missing integration"):
        return "workflow automation"
    if "marketing" in sig.categories:
        return "marketing tool"
    if sig.business:
        return "SaaS"
    return "mini app"

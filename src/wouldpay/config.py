"""Settings: built-in defaults, optionally overridden by a TOML file.

The settings file lives at ~/.config/wouldpay/config.toml.
Create it with `wouldpay init-config` and edit it in any text editor.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

APP = "wouldpay"


def data_dir() -> Path:
    base = os.environ.get("WOULDPAY_HOME")
    if base:
        path = Path(base)
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        path = root / APP
    path.mkdir(parents=True, exist_ok=True)
    return path


def keys_path() -> Path:
    """Local file for optional API keys (kept out of config.toml, readable only by you)."""
    return config_path().parent / "keys.toml"


def config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return base / APP / "config.toml"


DEFAULT_SUBREDDITS = {
    "startups": ["startups", "SideProject", "Entrepreneur", "SaaS", "microsaas", "indiehackers", "webdev", "nocode"],
    "marketing": ["marketing", "digital_marketing", "socialmedia", "SEO", "PPC", "emailmarketing", "sales"],
    "automation": ["automation", "zapier", "n8n", "sysadmin"],
    "business": ["smallbusiness", "freelance", "Accounting", "ecommerce"],
}

DEFAULT_PROOF_SUBREDDITS = ["SaaS", "SideProject", "microsaas", "Entrepreneur", "indiehackers"]

DEFAULT_SEARCH_PHRASES = [
    '"is there a tool"',
    '"is there an app"',
    '"I\'d pay for"',
    '"would pay for"',
    '"how do I automate"',
    '"alternative to"',
    '"copy paste between"',
    '"manually every week"',
    '"Zapier can\'t"',
    '"automate reporting"',
    '"takes me hours"',
    '"by hand"',
]

DEFAULT_HN_PHRASES = [
    "is there a tool",
    "I'd pay for",
    "would pay for",
    "how do you automate",
    "alternative to",
    "wish there was",
    "manually",
]

DEFAULT_HN_PROOF_PHRASES = ["MRR", "revenue", "paying customers", "profitable"]
# Always searched in Ask HN posts and their comments ("Ask HN: what do you wish existed?" threads)
HN_WISH_PHRASES = ["wish existed", "what tool do you wish", "what software do you wish"]

# Every source the app knows: id -> (label, short description)
SOURCES = {
    "reddit": ("Reddit (direct)", "Reddit's public pages. Often refused: Reddit closed its RSS feeds and new API access in "
                                  "late 2026. Use Web search to find Reddit posts instead"),
    "hn": ("Hacker News", "Ask HN, Show HN and comments via the open Algolia API"),
    "stackexchange": ("Stack Exchange", "\"Is there a tool…\" questions on Software Recommendations, Super User, Web Apps"),
    "github": ("GitHub issues", "Popular feature requests and complaints on public repos"),
    "devto": ("dev.to", "Articles by tag: SaaS, side projects, indie hackers, automation"),
    "search": ("Web search (Brave)", "Reddit, Quora, Indie Hackers, Product Hunt, software reviews (G2, Capterra, Trustpilot, "
                             "Chrome Web Store) and Upwork jobs, found via Brave Search without contacting those sites "
                             "(needs a free API key)"),
    "bluesky": ("Bluesky", "Public Bluesky posts found with its open search (no account needed)"),
    "appstore": ("App Store reviews", "1 to 3 star reviews of popular business apps (\"I wish it could…\")"),
    "feeds": ("RSS feeds", "Suggested forum feeds you switch on, plus any RSS or Atom feed you add"),
}
DEFAULT_SOURCES = ["hn", "stackexchange", "github", "devto", "bluesky", "appstore", "feeds"]
LABELS = {"reddit": "Reddit", "hn": "Hacker News", "stackexchange": "Stack Exchange", "github": "GitHub",
          "devto": "dev.to", "search": "Web search (Brave)", "feed": "Feed", "import": "Imported",
          "bluesky": "Bluesky", "appstore": "App Store"}

# Suggested feeds (checked to work). id -> (group, label, url). Switch each on or off on the Sources & import page.
FEED_PRESETS = {
    "n8n-features": ("Tool forums", "n8n community: feature requests", "https://community.n8n.io/c/feature-requests/5.rss"),
    "make-latest": ("Tool forums", "Make community", "https://community.make.com/latest.rss"),
    "shopify-latest": ("Tool forums", "Shopify community", "https://community.shopify.com/latest.rss"),
    "bubble-ideas": ("Tool forums", "Bubble forum: ideas", "https://forum.bubble.io/c/idea/7.rss"),
    "wp-woocommerce": ("WordPress plugin reviews", "WooCommerce reviews", "https://wordpress.org/support/plugin/woocommerce/reviews/feed/"),
    "wp-yoast": ("WordPress plugin reviews", "Yoast SEO reviews", "https://wordpress.org/support/plugin/wordpress-seo/reviews/feed/"),
    "wp-cf7": ("WordPress plugin reviews", "Contact Form 7 reviews", "https://wordpress.org/support/plugin/contact-form-7/reviews/feed/"),
    "wp-elementor": ("WordPress plugin reviews", "Elementor reviews", "https://wordpress.org/support/plugin/elementor/reviews/feed/"),
    "wp-wpforms": ("WordPress plugin reviews", "WPForms reviews", "https://wordpress.org/support/plugin/wpforms-lite/reviews/feed/"),
    "wp-mailchimp": ("WordPress plugin reviews", "Mailchimp for WP reviews", "https://wordpress.org/support/plugin/mailchimp-for-wp/reviews/feed/"),
    "wp-jetpack": ("WordPress plugin reviews", "Jetpack reviews", "https://wordpress.org/support/plugin/jetpack/reviews/feed/"),
    "wp-mail-smtp": ("WordPress plugin reviews", "WP Mail SMTP reviews", "https://wordpress.org/support/plugin/wp-mail-smtp/reviews/feed/"),
    "wp-woocommerce-support": ("WordPress plugin forums", "WooCommerce support forum", "https://wordpress.org/support/plugin/woocommerce/feed/"),
    "lobsters-ask": ("Developer communities", "Lobsters: ask", "https://lobste.rs/t/ask.rss"),
    "lobsters": ("Developer communities", "Lobsters", "https://lobste.rs/rss"),
}
DEFAULT_FEED_PRESETS = [k for k in FEED_PRESETS if k != "lobsters"]
DEFAULT_BLUESKY_QUERIES = ['"is there a tool"', '"is there an app"', '"I\'d pay for"', '"looking for an app"',
                           '"wish there was an app"', '"looking for a tool"']
DEFAULT_APPSTORE_TERMS = ["invoice", "crm", "scheduling", "time tracking", "email marketing", "social media planner",
                          "bookkeeping", "inventory"]

DEFAULT_SE_SITES = ["softwarerecs", "superuser", "webapps"]
DEFAULT_SE_PHRASES = ["is there a tool", "is there an app", "automate", "software for"]
DEFAULT_GITHUB_QUERIES = ['"feature request"', '"would pay"', '"is there a way to"', '"please add"']
DEFAULT_DEVTO_TAGS = ["saas", "sideprojects", "indiehackers", "startup", "automation", "productivity", "marketing"]
DEFAULT_WEB_QUERIES: list[str] = []  # your own extra web searches (the ready-made ones are in WEB_PRESETS)

# Ready-made web searches (Brave). id -> (group, label, query). Each one is one search per refresh; switch them
# on or off in Settings -> Web search. The sites themselves are never contacted: only Brave's search results are read.
WEB_PRESETS = {
    "reddit-tool": ("Reddit", "Reddit: \"is there a tool\"", 'site:reddit.com "is there a tool"'),
    "reddit-app": ("Reddit", "Reddit: \"is there an app\"", 'site:reddit.com "is there an app"'),
    "reddit-pay": ("Reddit", "Reddit: \"I would pay for\"", 'site:reddit.com "I would pay for"'),
    "reddit-automate": ("Reddit", "Reddit: \"how do I automate\"", 'site:reddit.com "how do I automate"'),
    "reddit-hours": ("Reddit", "Reddit: \"takes me hours\"", 'site:reddit.com "takes me hours" automate'),
    "reddit-alternative": ("Reddit", "Reddit: \"alternative to\"", 'site:reddit.com "alternative to" software'),
    "reddit-mrr": ("Reddit", "Reddit: revenue stories (MRR)", 'site:reddit.com MRR "paying customers"'),
    "quora-tool": ("Q&A and communities", "Quora: \"is there a tool\"", 'site:quora.com "is there a tool"'),
    "quora-software": ("Q&A and communities", "Quora: \"is there software\"", 'site:quora.com "is there software"'),
    "ih-tool": ("Q&A and communities", "Indie Hackers: \"is there a tool\"", 'site:indiehackers.com "is there a tool"'),
    "ih-mrr": ("Q&A and communities", "Indie Hackers: revenue stories (MRR)", 'site:indiehackers.com MRR "paying customers"'),
    "ph-wish": ("Q&A and communities", "Product Hunt: \"I wish it\"", 'site:producthunt.com "I wish it"'),
    "hubspot-way": ("Q&A and communities", "HubSpot community: \"is there a way to\"",
                    'site:community.hubspot.com "is there a way to"'),
    "g2-wish": ("Software reviews", "G2 reviews: \"I wish it had\"", 'site:g2.com "I wish it had"'),
    "capterra-wish": ("Software reviews", "Capterra reviews: \"I wish it had\"", 'site:capterra.com "I wish it had"'),
    "trustpilot-wish": ("Software reviews", "Trustpilot reviews: \"wish it had\" software",
                        'site:trustpilot.com "wish it had" software'),
    "chrome-wish": ("Software reviews", "Chrome Web Store: \"wish it could\"",
                    'site:chromewebstore.google.com "wish it could"'),
    "upwork-automate": ("Freelance jobs", "Upwork jobs: automate", "site:upwork.com/freelance-jobs automate"),
    "upwork-integration": ("Freelance jobs", "Upwork jobs: integration", "site:upwork.com/freelance-jobs integration"),
}
DEFAULT_WEB_PRESETS = list(WEB_PRESETS)
BRAVE_FREE_SEARCHES = 1000  # Brave's free monthly credit ($5) covers about this many searches

# Business branches ("niche packs"): ready-made searches for one kind of business. Switch packs on in Settings
# (config key `branches`). Reddit communities are searched only through Brave (`site:reddit.com/r/X`), never
# directly. Pack searches are cached for a week, so a pack costs about 26 Brave searches a month (6 a week).
# `keywords` tag ideas with the branch (whole words, any case). See wouldpay/branches.py.
#   subreddits: up to 4 · web: up to 2 extra Brave searches · se_phrases / hn_phrases: Stack Exchange and Hacker
#   News searches · appstore_terms: kinds of apps whose low-star reviews are read · feeds: optional [label, url]
GENERAL_BRANCH = "software-ai"
BRANCH_PACKS: dict[str, dict] = {
    # The general branch, on by default. When it is on, the general searches in your per-source settings run (the
    # subreddit groups, HN / Stack Exchange / GitHub / dev.to / Bluesky / App Store searches, the ready-made web
    # searches and feeds), plus the AI searches below (weekly, like any pack). When it is off, only other packs run.
    GENERAL_BRANCH: {
        "label": "Software, AI and automation",
        "subreddits": ["ChatGPT", "AI_Agents", "LocalLLaMA", "automation"],
        "web": ['site:reddit.com/r/nocode "is there" app OR tool', '"AI tool" "I would pay for"'],
        "se_phrases": [], "hn_phrases": ["AI tool for", "AI agent for"],
        "appstore_terms": [], "feeds": [],
        "keywords": ["ai", "artificial intelligence", "chatgpt", "gpt", "llm", "llms", "openai", "claude",
                     "gemini", "ai agent", "ai agents", "prompt", "prompts", "workflow automation", "automation",
                     "automate", "zapier", "n8n", "make.com", "no-code", "nocode"],
    },
    "restaurants": {
        "label": "Restaurants and cafes",
        "subreddits": ["restaurateur", "KitchenConfidential", "barowners", "foodtrucks"],
        "web": ['"restaurant owners" "is there an app"', 'restaurant "software" "I wish it"'],
        "se_phrases": ["restaurant software"], "hn_phrases": ["restaurant software"],
        "appstore_terms": ["restaurant pos", "restaurant reservations"], "feeds": [],
        "keywords": ["restaurant", "restaurants", "restaurateur", "cafe", "café", "bistro", "diner", "food truck",
                     "bar owner", "kitchen staff", "menu prices", "table booking", "food cost", "front of house",
                     "line cooks", "catering"],
    },
    "real-estate": {
        "label": "Real estate",
        "subreddits": ["realtors", "RealEstate", "PropertyManagement", "Landlord"],
        "web": ['"real estate agents" "is there a tool"', '"property managers" "is there software"'],
        "se_phrases": ["real estate software"], "hn_phrases": ["property management software"],
        "appstore_terms": ["real estate crm", "property management"], "feeds": [],
        "keywords": ["realtor", "realtors", "real estate", "property management", "property manager", "landlord",
                     "landlords", "tenant", "tenants", "brokerage", "mls", "rental property", "open house",
                     "leasing"],
    },
    "clinics": {
        "label": "Clinics (medical and dental practices)",
        "subreddits": ["Dentistry", "physicaltherapy", "Chiropractic", "optometry"],
        "web": ['"medical practice" "is there software"', '"dental office" "is there a tool"'],
        "se_phrases": ["clinic software"], "hn_phrases": ["medical practice software"],
        "appstore_terms": ["dental practice", "patient scheduling"], "feeds": [],
        "keywords": ["clinic", "clinics", "dental", "dentist", "dentists", "patients", "practice management",
                     "medical practice", "chiropractor", "physiotherapy", "physical therapy", "optometrist", "ehr",
                     "emr", "no-shows", "front desk"],
    },
    "salons": {
        "label": "Salons and beauty",
        "subreddits": ["Hairstylist", "Nails", "Esthetics", "Barber"],
        "web": ['"salon owners" "is there an app"', '"booking app" salon "I wish"'],
        "se_phrases": ["salon booking"], "hn_phrases": ["salon software"],
        "appstore_terms": ["salon booking", "barber appointments"], "feeds": [],
        "keywords": ["salon", "salons", "hairstylist", "hair stylist", "barber", "barbershop", "nail tech",
                     "esthetician", "spa", "beauty business", "lash tech", "lash", "stylists", "booth rent"],
    },
    "trades": {
        "label": "Trades (plumbers, electricians, HVAC)",
        "subreddits": ["Plumbing", "electricians", "HVAC", "Construction"],
        "web": ['contractors "is there an app" estimates', '"field service" software "I wish"'],
        "se_phrases": ["contractor software"], "hn_phrases": ["field service software"],
        "appstore_terms": ["field service", "contractor estimates"], "feeds": [],
        "keywords": ["plumber", "plumbers", "plumbing", "electrician", "electricians", "hvac", "contractor",
                     "contractors", "handyman", "roofing", "field service", "service calls", "tradesman", "tradespeople",
                     "job estimates", "dispatching"],
    },
    "bookkeeping": {
        "label": "Bookkeeping and accounting",
        "subreddits": ["Bookkeeping", "Accounting", "taxpros", "QuickBooks"],
        "web": ['bookkeepers "is there a tool"', 'accountants "automate" "every month"'],
        "se_phrases": ["bookkeeping software"], "hn_phrases": ["bookkeeping software"],
        "appstore_terms": ["bookkeeping", "receipt scanner"], "feeds": [],
        "keywords": ["bookkeeper", "bookkeepers", "bookkeeping", "accountant", "accountants", "accounting firm",
                     "cpa", "tax prep", "reconciliation", "reconcile", "payroll", "month-end", "quickbooks", "xero",
                     "chart of accounts"],
    },
    "law": {
        "label": "Law firms",
        "subreddits": ["LawFirm", "Lawyertalk", "paralegal", "legaltech"],
        "web": ['"law firm" "is there software"', 'lawyers "is there a tool" intake'],
        "se_phrases": ["law firm software"], "hn_phrases": ["legal software"],
        "appstore_terms": ["law practice", "legal billing"], "feeds": [],
        "keywords": ["law firm", "law firms", "lawyer", "lawyers", "attorney", "attorneys", "paralegal",
                     "paralegals", "legal practice", "case management", "billable hours", "clio", "legal intake",
                     "court filings"],
    },
    "fitness": {
        "label": "Fitness studios and trainers",
        "subreddits": ["personaltraining", "gymowners", "yogateachers", "crossfit"],
        "web": ['"gym owners" "is there software"', '"personal trainers" "is there an app"'],
        "se_phrases": ["gym management software"], "hn_phrases": ["gym software"],
        "appstore_terms": ["gym management", "fitness class booking"], "feeds": [],
        "keywords": ["gym", "gyms", "gym owner", "fitness studio", "personal trainer", "personal trainers",
                     "personal training", "yoga studio", "pilates", "class booking", "crossfit", "fitness coach",
                     "workout plans"],
    },
    "ecommerce": {
        "label": "E-commerce shops",
        "subreddits": ["ecommerce", "shopify", "FulfillmentByAmazon", "EtsySellers"],
        "web": ['"shopify store" "is there an app"', '"etsy sellers" "is there a tool"'],
        "se_phrases": ["ecommerce software"], "hn_phrases": ["shopify app"],
        "appstore_terms": ["shopify", "inventory management"], "feeds": [],
        "keywords": ["shopify", "etsy", "amazon seller", "amazon fba", "ecommerce", "e-commerce", "online store",
                     "woocommerce", "dropshipping", "fulfillment", "product listings", "abandoned cart", "sku",
                     "skus"],
    },
    "eu": {
        "label": "EU (rules and cross-border)",
        "subreddits": ["europe", "eupersonalfinance"],
        "web": ['GDPR "is there a tool" small business', '"EU VAT" OR "OSS VAT" "is there an app" OR "is there a tool"'],
        "se_phrases": ["GDPR tool"], "hn_phrases": ["GDPR compliance tool"], "appstore_terms": [], "feeds": [],
        "keywords": ["gdpr", "eu vat", "oss vat", "vat moss", "european union", "sepa", "peppol", "e-invoicing",
                     "cookie consent", "eu ai act", "nis2"],
    },
    "tutoring": {
        "label": "Tutoring and education",
        "subreddits": ["Tutoring", "Teachers", "edtech", "homeschool"],
        "web": ['tutors "is there an app"', 'teachers "is there a tool" grading'],
        "se_phrases": ["tutoring software"], "hn_phrases": ["tutoring software"],
        "appstore_terms": ["tutoring", "lesson planner"], "feeds": [],
        "keywords": ["tutor", "tutors", "tutoring", "teacher", "teachers", "lesson plans", "lesson planning",
                     "students", "classroom", "grading", "homeschool", "edtech", "course creators", "school"],
    },
}
# Pain map: the job an idea is about, by its words (whole words, any case). Checked in this order; the first job
# with a match wins, else "other". BRANCH_JOBS adds words for one branch.
PAIN_JOBS: dict[str, list[str]] = {
    "Bookings and scheduling": ["booking", "bookings", "book appointments", "appointment", "appointments", "schedule",
                                "scheduling", "calendar", "reservation", "reservations", "no-show", "no-shows"],
    "Invoices and payments": ["invoice", "invoices", "invoicing", "payment", "payments", "billing", "quote", "quotes",
                              "estimate", "estimates", "deposit", "deposits", "receipts", "late payments"],
    "Staff and shifts": ["staff", "employees", "employee", "shift", "shifts", "rota", "timesheet", "timesheets",
                         "payroll", "hiring", "onboarding", "contractors"],
    "Customer communication": ["reminder", "reminders", "sms", "text message", "follow up", "follow-up", "emails",
                               "email", "inbox", "chat", "customer messages", "whatsapp"],
    "Reviews and marketing": ["review", "reviews", "google reviews", "marketing", "social media", "instagram",
                              "seo", "ads", "leads", "newsletter", "campaign"],
    "Inventory and orders": ["inventory", "stock", "orders", "order", "supplier", "suppliers", "purchase orders",
                             "sku", "skus", "shipping", "fulfillment"],
    "Compliance and records": ["compliance", "gdpr", "hipaa", "audit", "records", "paperwork", "forms", "consent",
                               "licence", "license", "certificates", "tax"],
    "Reports and data": ["report", "reports", "reporting", "dashboard", "spreadsheet", "spreadsheets", "excel",
                         "google sheets", "analytics", "data entry"],
}
BRANCH_JOBS: dict[str, dict[str, list[str]]] = {
    "restaurants": {"Bookings and scheduling": ["table booking", "covers"], "Inventory and orders": ["food cost", "menu"]},
    "clinics": {"Compliance and records": ["patient records", "ehr", "emr", "charting"]},
    "trades": {"Invoices and payments": ["job quotes"], "Bookings and scheduling": ["dispatch", "dispatching", "service calls"]},
    "real-estate": {"Customer communication": ["showings", "tenant messages"], "Invoices and payments": ["rent collection"]},
    "tutoring": {"Bookings and scheduling": ["lessons", "lesson booking"], "Reports and data": ["grading", "progress reports"]},
}
DEFAULT_BRANCHES = [GENERAL_BRANCH]  # on until you switch it off
BRANCHES_VERSION = 2  # settings files from before version 2 get the general branch switched on
PACK_REDDIT_PHRASE = '"is there" app OR software OR tool'  # added to each `site:reddit.com/r/X` search
PACK_MAX_WEB = 6  # Brave searches per pack and week: 4 communities + 2 web searches
PACK_CACHE_HOURS = 7 * 24  # pack searches run at most once a week


# Noise filters: id -> (label, what it does). Each can be switched off in Settings.
FILTERS = {
    "bug_report": ("Bug reports", "Hide posts that look like bug reports (steps to reproduce, errors, version numbers). "
                                  "Bug reports that mention money or switching tools are kept with a lower score."),
    "personal_help": ("Personal tech help", "Hide one-person tech questions with no business or money sign."),
    "answered": ("Already solved", "Lower the score of questions that already have an accepted answer."),
    "article": ("Tutorials and opinion pieces", "Hide \"10 tools for…\", \"How I…\", guides and opinion articles."),
    "self_promo": ("Self-promotion", "Hide \"I built X, check it out\" posts (revenue stories still go to What earns)."),
    "product_support": ("Single-product support questions", "Lower the score of \"how do I do X in Excel/Notion\" questions "
                                                             "unless they complain the tool can't do it."),
    "too_short": ("Too short", "Hide posts with fewer than 15 words."),
    "hiring": ("Hiring posts", "Move \"looking for a developer to build…\" posts to their own list."),
    "no_wish": ("Rants and chatter (Bluesky, App Store)", "Hide App Store reviews with no wish for a missing feature, "
                                                          "and Bluesky posts that don't ask for a tool."),
    "duplicates": ("Duplicates", "Merge the same post seen in several places."),
}


@dataclass
class Profile:
    skills: list[str] = field(default_factory=lambda: ["python", "automation", "web apps", "apis", "scraping", "ai"])
    interests: list[str] = field(default_factory=lambda: ["marketing", "automation", "small business", "productivity"])
    hours_per_week: int = 10


@dataclass
class Settings:
    subreddits: dict[str, list[str]] = field(default_factory=lambda: {k: list(v) for k, v in DEFAULT_SUBREDDITS.items()})
    proof_subreddits: list[str] = field(default_factory=lambda: list(DEFAULT_PROOF_SUBREDDITS))
    search_phrases: list[str] = field(default_factory=lambda: list(DEFAULT_SEARCH_PHRASES))
    sources: list[str] = field(default_factory=lambda: list(DEFAULT_SOURCES))
    se_sites: list[str] = field(default_factory=lambda: list(DEFAULT_SE_SITES))
    se_phrases: list[str] = field(default_factory=lambda: list(DEFAULT_SE_PHRASES))
    github_queries: list[str] = field(default_factory=lambda: list(DEFAULT_GITHUB_QUERIES))
    github_min_reactions: int = 10
    github_labels: str = 'enhancement,feature,"feature request"'  # only issues with one of these labels ("" = any)
    github_skip_bugs: bool = True
    devto_tags: list[str] = field(default_factory=lambda: list(DEFAULT_DEVTO_TAGS))
    web_queries: list[str] = field(default_factory=lambda: list(DEFAULT_WEB_QUERIES))
    web_presets: list[str] = field(default_factory=lambda: list(DEFAULT_WEB_PRESETS))
    feeds: list[str] = field(default_factory=list)
    feed_presets: list[str] = field(default_factory=lambda: list(DEFAULT_FEED_PRESETS))
    bluesky_queries: list[str] = field(default_factory=lambda: list(DEFAULT_BLUESKY_QUERIES))
    appstore_terms: list[str] = field(default_factory=lambda: list(DEFAULT_APPSTORE_TERMS))
    appstore_apps_per_term: int = 3
    appstore_country: str = "us"
    appstore_days: int = 365  # app reviews stay useful longer than forum posts
    hn_phrases: list[str] = field(default_factory=lambda: list(DEFAULT_HN_PHRASES))
    hn_proof_phrases: list[str] = field(default_factory=lambda: list(DEFAULT_HN_PROOF_PHRASES))
    hn_wish_phrases: list[str] = field(default_factory=lambda: list(HN_WISH_PHRASES))
    days: int = 30
    proof_days: int = 365
    reddit_interval: float = 6.0  # seconds between Reddit requests
    hn_interval: float = 1.0
    cache_hours: float = 6.0
    count_comments_for_top: int = 30  # "me too" counter reads comments of this many posts
    top_n: int = 20
    ai_provider: str = "claude"  # claude | codex | gemini | copy
    theme: str = "dark"  # dark | light
    ai_timeout: int = 240
    ai_commands: dict[str, list[str]] = field(default_factory=dict)  # optional overrides
    port: int = 8765
    filters: dict[str, bool] = field(default_factory=lambda: {k: True for k in FILTERS})
    watch_words: list[str] = field(default_factory=list)
    watch_starred: int = 10  # re-check competitors of up to this many starred ideas once a month (0 = off)
    growing_alerts: bool = True  # desktop alert after a refresh: ideas newly Growing or with new money proof
    daily_refresh: bool = False
    daily_time: str = "08:00"
    ai_check_top: int = 20
    branches: list[str] = field(default_factory=lambda: list(DEFAULT_BRANCHES))  # packs switched on (BRANCH_PACKS ids)
    custom_branches: dict[str, dict] = field(default_factory=dict)  # your own packs (built in Settings, or by hand)
    # Your own feeds and web searches attached to a branch: feed URL or search text -> branch id. Posts from them are
    # tagged "branch:<id>". They are collected whenever their source is ticked, even if that branch is off.
    source_branches: dict[str, str] = field(default_factory=dict)
    # Watch words limited to branches: word -> branch ids. A word not listed here counts everywhere.
    watch_branches: dict[str, list[str]] = field(default_factory=dict)
    profile: Profile = field(default_factory=Profile)

    @property
    def reddit_enabled(self) -> bool:
        return "reddit" in self.sources

    @property
    def hn_enabled(self) -> bool:
        return "hn" in self.sources

    @property
    def feed_list(self) -> list[tuple[str, str | None]]:
        """(url, label) for every feed to read: switched-on suggestions plus your own."""
        out = [(FEED_PRESETS[k][2], FEED_PRESETS[k][1]) for k in self.feed_presets if k in FEED_PRESETS]
        out += [(u, None) for u in self.feeds if u not in {x for x, _ in out}]
        return out

    @property
    def web_query_list(self) -> list[str]:
        """Every web search to run: switched-on ready-made ones plus your own, without repeats."""
        out = [WEB_PRESETS[k][2] for k in self.web_presets if k in WEB_PRESETS]
        return out + [q for q in self.web_queries if q not in out]

    def branch_of(self, source: str) -> str | None:
        """The branch one of your own feeds (URL) or web searches is attached to, or None."""
        return (self.source_branches or {}).get(source) or None

    @property
    def general_on(self) -> bool:
        """The general searches (the per-source settings) run only while the general branch is on."""
        return GENERAL_BRANCH in self.branches

    @property
    def all_packs(self) -> dict[str, dict]:
        """Every business branch pack: the built-in ones plus your own valid custom packs."""
        from .branches import PackError, validate_pack

        out = dict(BRANCH_PACKS)
        for pid, pack in (self.custom_branches or {}).items():
            try:
                out[pid] = validate_pack(pack)
            except PackError:
                continue  # a broken hand-edited pack is skipped, not fatal
        return out

    @property
    def active_packs(self) -> dict[str, dict]:
        """The packs switched on, in the order of `branches`."""
        packs = self.all_packs
        return {pid: packs[pid] for pid in dict.fromkeys(self.branches) if pid in packs}

    @property
    def all_subreddits(self) -> list[str]:
        seen: list[str] = []
        for subs in self.subreddits.values():
            for s in subs:
                if s.lower() not in [x.lower() for x in seen]:
                    seen.append(s)
        return seen


def load(path: Path | None = None) -> Settings:
    path = path or config_path()
    s = Settings()
    if not path.exists():
        return s
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    # Older settings files used on/off switches for Reddit and Hacker News.
    for old, sid in (("reddit_enabled", "reddit"), ("hn_enabled", "hn")):
        if old in raw and "sources" not in raw:
            flag = raw.pop(old)
            if not flag and sid in s.sources:
                s.sources.remove(sid)
        raw.pop(old, None)
    if "web_presets" not in raw and isinstance(raw.get("web_queries"), list):
        # Older files kept the Reddit searches in web_queries; they are ready-made searches now.
        preset_queries = {q for _g, _l, q in WEB_PRESETS.values()}
        raw["web_queries"] = [q for q in raw["web_queries"] if q not in preset_queries]
    version = raw.pop("branches_version", 1)
    if isinstance(raw.get("branches"), list) and version < BRANCHES_VERSION and GENERAL_BRANCH not in raw["branches"]:
        # Saved before the general searches became a branch: keep them on, as they always were.
        raw["branches"] = [GENERAL_BRANCH, *raw["branches"]]
    for key, value in raw.items():
        if key == "filters" and isinstance(value, dict):
            for fk, fv in value.items():
                if fk in s.filters:
                    s.filters[fk] = bool(fv)
        elif key == "profile" and isinstance(value, dict):
            for pk, pv in value.items():
                if hasattr(s.profile, pk):
                    setattr(s.profile, pk, pv)
        elif hasattr(s, key) and not isinstance(getattr(type(s), key, None), property):
            setattr(s, key, value)
    return s


def _toml_list(items: list[str]) -> str:
    return "[" + ", ".join(_q(i) for i in items) + "]"


def _q(v: str) -> str:
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def dump(s: Settings) -> str:
    lines = [
        "# wouldpay settings. Edit freely; delete a line to use the default.",
        f"days = {s.days}  # look at posts from the last N days",
        f"proof_days = {s.proof_days}",
        f"top_n = {s.top_n}",
        f"cache_hours = {s.cache_hours}  # re-use downloaded data for this long",
        f"reddit_interval = {s.reddit_interval}  # seconds between Reddit requests (keep >= 6)",
        f"count_comments_for_top = {s.count_comments_for_top}",
        f"sources = {_toml_list(s.sources)}  # {', '.join(SOURCES)}",
        f"ai_provider = {_q(s.ai_provider)}  # claude | codex | gemini | copy",
        f"theme = {_q(s.theme)}  # dark | light",
        f"ai_timeout = {s.ai_timeout}",
        f"port = {s.port}",
        f"proof_subreddits = {_toml_list(s.proof_subreddits)}",
        f"search_phrases = {_toml_list(s.search_phrases)}",
        f"hn_phrases = {_toml_list(s.hn_phrases)}",
        f"hn_proof_phrases = {_toml_list(s.hn_proof_phrases)}",
        f"hn_wish_phrases = {_toml_list(s.hn_wish_phrases)}  # searched in Ask HN posts and comments",
        f"se_sites = {_toml_list(s.se_sites)}",
        f"se_phrases = {_toml_list(s.se_phrases)}",
        f"github_queries = {_toml_list(s.github_queries)}",
        f"github_min_reactions = {s.github_min_reactions}",
        f"github_labels = {_q(s.github_labels)}  # issues must have one of these labels; empty = any",
        f"github_skip_bugs = {str(s.github_skip_bugs).lower()}",
        f"devto_tags = {_toml_list(s.devto_tags)}",
        f"web_queries = {_toml_list(s.web_queries)}  # your own extra web searches",
        f"web_presets = {_toml_list(s.web_presets)}  # ready-made web searches that are on: {', '.join(WEB_PRESETS)}",
        f"feeds = {_toml_list(s.feeds)}",
        f"feed_presets = {_toml_list(s.feed_presets)}  # suggested feeds that are on: {', '.join(FEED_PRESETS)}",
        f"bluesky_queries = {_toml_list(s.bluesky_queries)}",
        f"appstore_terms = {_toml_list(s.appstore_terms)}",
        f"appstore_apps_per_term = {s.appstore_apps_per_term}",
        f"appstore_country = {_q(s.appstore_country)}",
        f"appstore_days = {s.appstore_days}",
        f"watch_words = {_toml_list(s.watch_words)}  # notify me when a new post mentions one of these",
        f"watch_starred = {s.watch_starred}  # monthly competitor re-check of up to N starred ideas (0 = off)",
        f"growing_alerts = {str(s.growing_alerts).lower()}  # alert when an idea newly turns Growing or gets money proof",
        f"daily_refresh = {str(s.daily_refresh).lower()}",
        f"daily_time = {_q(s.daily_time)}",
        f"ai_check_top = {s.ai_check_top}",
        f"branches = {_toml_list(s.branches)}  # branch packs that are on ({GENERAL_BRANCH} = the general searches): "
        f"{', '.join(BRANCH_PACKS)}",
        f"branches_version = {BRANCHES_VERSION}",
        "",
        "[filters]  # noise filters; false = off",
        *[f"{k} = {str(v).lower()}" for k, v in s.filters.items()],
        "",
        "[subreddits]",
        *[f"{group} = {_toml_list(subs)}" for group, subs in s.subreddits.items()],
        "",
        "[profile]  # used for the 'Fit with you' rating",
        f"skills = {_toml_list(s.profile.skills)}",
        f"interests = {_toml_list(s.profile.interests)}",
        f"hours_per_week = {s.profile.hours_per_week}",
        "",
    ]
    limits = {w: b for w, b in (s.watch_branches or {}).items() if b and w in s.watch_words}
    if limits:
        lines += ["[watch_branches]  # watch word = the branches it counts in (other words count everywhere)",
                  *[f"{_q(w)} = {_toml_list(b)}" for w, b in limits.items()], ""]
    if s.source_branches:
        lines += ["[source_branches]  # your own feed URL or web search = the branch its posts belong to",
                  *[f"{_q(k)} = {_q(v)}" for k, v in s.source_branches.items() if v], ""]
    for pid, pack in (s.custom_branches or {}).items():
        lines += [f"[custom_branches.{_q(pid)}]  # your own business branch pack"]
        for k, v in pack.items():
            if k == "feeds":
                lines.append(f"feeds = [{', '.join(_toml_list([str(x) for x in f]) for f in v)}]")
            elif isinstance(v, list):
                lines.append(f"{k} = {_toml_list([str(x) for x in v])}")
            else:
                lines.append(f"{k} = {_q(str(v))}")
        lines.append("")
    if s.ai_commands:
        lines += ["[ai_commands]", *[f"{k} = {_toml_list(v)}" for k, v in s.ai_commands.items()], ""]
    return "\n".join(lines)


def save_key(name: str, value: str) -> Path:
    """Store an API key in keys.toml with permissions 600 (only you can read it)."""
    path = keys_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = tomllib.loads(path.read_text()) if path.exists() else {}
    if value:
        keys[name] = value
    else:
        keys.pop(name, None)
    path.write_text("".join(f"{k} = {_q(str(v))}\n" for k, v in keys.items()))
    path.chmod(0o600)
    return path


def save(s: Settings, path: Path | None = None) -> Path:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(s), encoding="utf-8")
    return path

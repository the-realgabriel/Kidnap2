# ============================================================
# CONFIGURATION — Nigeria Kidnapping Data Pipeline
# ============================================================

# ── Structured event source ─────────────────────────────────
# Switch between "acled" and "gdelt"
# - "acled" : requires API key/email below, best data quality
# - "gdelt" : fully free, no registration needed
EVENT_SOURCE = "gdelt"   # <-- change to "acled" if you have a key

# ── ACLED settings (only needed if EVENT_SOURCE = "acled") ──
ACLED_API_KEY  = "YOUR_ACLED_API_KEY_HERE"
ACLED_EMAIL    = "YOUR_EMAIL_HERE"
ACLED_BASE_URL = "https://api.acleddata.com/acled/read"

# ── GDELT settings (only needed if EVENT_SOURCE = "gdelt") ──
# No key required. GDELT Doc API keeps a rolling ~3-month window
# for article search. For historical data we pull GDELT Events
# CSV files (daily flat files, no sign-up needed).
GDELT_KEYWORDS = ["kidnap", "abduct", "hostage", "ransom", "abduction"]
GDELT_COUNTRY  = "Nigeria"

# ── Date range for initial backfill ─────────────────────────
START_DATE = "2020-01-01"

# ── Output ───────────────────────────────────────────────────
OUTPUT_DIR  = "output"
OUTPUT_FILE = "nigeria_kidnapping_data.csv"

# ── News sites to crawl ──────────────────────────────────────
NEWS_SITES = {
    "Punch": {
        "search_url":  "https://punchng.com/?s=kidnap",
        "article_sel": "h2.post-title a, h3.post-title a, h2.entry-title a",
        "body_sel":    "div.post-content, div.entry-content",
        "next_sel":    "a.next",
        "max_pages":   100,
    },
    "Vanguard": {
        "search_url":  "https://www.vanguardngr.com/?s=kidnap",
        "article_sel": "h2.entry-title a, h3.entry-title a",
        "body_sel":    "div.entry-content",
        "next_sel":    "a.next",
        "max_pages":   100,
    },
    "ThisDay": {
        "search_url":  "https://www.thisdaylive.com/?s=kidnap",
        "article_sel": "h3.entry-title a, h2.entry-title a",
        "body_sel":    "div.entry-content",
        "next_sel":    "a.next",
        "max_pages":   100,
    },
    "Daily Trust": {
        "search_url":  "https://dailytrust.com/?s=kidnap",
        "article_sel": "h3.entry-title a, h2.post-title a",
        "body_sel":    "div.entry-content, div.post-content",
        "next_sel":    "a.next",
        "max_pages":   100,
    },
    "Premium Times": {
        "search_url":  "https://premiumtimesng.com/?s=kidnap",
        "article_sel": "h3.entry-title a, h2.entry-title a",
        "body_sel":    "div.entry-content",
        "next_sel":    "a.next",
        "max_pages":   100,
    },
}

# Keywords that must appear for an article to be included
KIDNAP_KEYWORDS = [
    "kidnap", "abduct", "hostage", "ransom", "missing persons",
    "bandit", "rescued", "released", "freed", "taken captive",
]

# ── Scheduler ────────────────────────────────────────────────
SCHEDULE_INTERVAL_DAYS = 7

# ── Crawler behaviour ────────────────────────────────────────
CRAWLER_HEADLESS   = True   # Set False to watch the browser (good for debugging)
CRAWLER_TIMEOUT_MS = 20000  # Page load timeout in milliseconds
CRAWLER_DELAY_S    = 2      # Polite delay between requests

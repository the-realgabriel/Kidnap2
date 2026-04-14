"""
news_crawler.py
Playwright-based crawler for Nigerian news outlets.
Searches each site for kidnap-related articles, extracts structured fields.

Install:
    pip install playwright
    playwright install chromium
"""

import csv
import hashlib
import logging
import os
import re
import time

from datetime import datetime
from dateutil import parser as dateutil_parser

from config import (
    NEWS_SITES, KIDNAP_KEYWORDS,
    CRAWLER_HEADLESS, CRAWLER_TIMEOUT_MS, CRAWLER_DELAY_S,
    OUTPUT_DIR, OUTPUT_FILE,
)
from extractors import (
    CSV_COLUMNS, extract_actor, extract_lga, extract_release,
    extract_state, extract_victim_count, url_to_id,
)

logger = logging.getLogger(__name__)


def _is_kidnap(text: str) -> bool:
    tl = text.lower()
    return any(kw in tl for kw in KIDNAP_KEYWORDS)


def _parse_date_from_text(text: str) -> str:
    """Try to find a publication date in page text."""
    patterns = [
        r"\b(\d{4}-\d{2}-\d{2})\b",
        r"\b(\d{1,2}\s+(?:January|February|March|April|May|June|July|"
        r"August|September|October|November|December)\s+\d{4})\b",
        r"\b((?:January|February|March|April|May|June|July|"
        r"August|September|October|November|December)\s+\d{1,2},?\s+\d{4})\b",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            try:
                return dateutil_parser.parse(m.group(1)).strftime("%Y-%m-%d")
            except Exception:
                pass
    return ""


def _make_record(source: str, url: str, title: str, body: str, pub_date: str) -> dict:
    text = f"{title} {body}"
    release_date, release_info = extract_release(text)
    return {
        "source":            source,
        "event_id":          url_to_id("NEWS", url),
        "event_date":        pub_date,
        "event_type":        "Violence against civilians",
        "sub_event_type":    "Abduction/forced disappearance",
        "actor1":            extract_actor(text),
        "actor2":            "",
        "location":          extract_lga(text) or extract_state(text),
        "lga":               extract_lga(text),
        "state":             extract_state(text),
        "latitude":          "",
        "longitude":         "",
        "fatalities":        "",
        "notes":             (title + " — " + body[:300]).strip()[:500],
        "estimated_victims": extract_victim_count(text),
        "release_date":      release_date,
        "release_info":      release_info,
    }


def crawl_site(site_name: str, site_cfg: dict, page) -> list[dict]:
    """
    Crawl one news site using an already-open Playwright page object.
    Returns a list of structured records.
    """
    records = []
    visited_urls: set = set()

    search_url = site_cfg["search_url"]
    article_sel = site_cfg["article_sel"]
    body_sel    = site_cfg["body_sel"]
    next_sel    = site_cfg.get("next_sel", "a.next")
    max_pages   = site_cfg.get("max_pages", 5)

    current_url = search_url
    page_num = 0

    while current_url and page_num < max_pages:
        page_num += 1
        logger.info(f"  [{site_name}] Page {page_num}: {current_url}")

        try:
            page.goto(current_url, timeout=CRAWLER_TIMEOUT_MS, wait_until="domcontentloaded")
            time.sleep(CRAWLER_DELAY_S)
        except Exception as e:
            logger.warning(f"  [{site_name}] Failed to load page: {e}")
            break

        # Collect article links from this search results page
        try:
            link_els = page.query_selector_all(article_sel)
            article_links = []
            for el in link_els:
                href = el.get_attribute("href") or ""
                title_text = el.inner_text().strip()
                if href and href not in visited_urls and _is_kidnap(title_text):
                    article_links.append((href, title_text))
                    visited_urls.add(href)
        except Exception as e:
            logger.warning(f"  [{site_name}] Selector error: {e}")
            break

        logger.info(f"  [{site_name}] Found {len(article_links)} kidnap article links")

        # Visit each article
        for art_url, art_title in article_links:
            try:
                page.goto(art_url, timeout=CRAWLER_TIMEOUT_MS, wait_until="domcontentloaded")
                time.sleep(CRAWLER_DELAY_S)

                # Extract body text
                body = ""
                for sel in body_sel.split(","):
                    el = page.query_selector(sel.strip())
                    if el:
                        body = el.inner_text()
                        break

                # Extract date from page text (meta or visible)
                page_text = page.inner_text("body") if body else art_title
                pub_date = _parse_date_from_text(page_text)

                # Confirm it's a kidnap article
                if not _is_kidnap(art_title + " " + body[:500]):
                    continue

                record = _make_record(site_name, art_url, art_title, body, pub_date)
                records.append(record)
                logger.debug(f"    ✓ {art_title[:70]}")

            except Exception as e:
                logger.debug(f"    ✗ Article error ({art_url[:60]}): {e}")
                continue

        # Find next page link
        try:
            next_el = page.query_selector(next_sel)
            current_url = next_el.get_attribute("href") if next_el else None
        except Exception:
            current_url = None

    logger.info(f"  [{site_name}] Total records: {len(records)}")
    return records


def crawl_all_sites() -> list[dict]:
    """
    Launch Playwright, crawl all configured news sites, return all records.
    Falls back gracefully if Playwright or browser is not installed.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return []

    all_records = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=CRAWLER_HEADLESS,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()

        # Suppress resource-heavy requests (images, fonts, media)
        page.route(
            "**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,mp4,mp3}",
            lambda route: route.abort()
        )

        for site_name, site_cfg in NEWS_SITES.items():
            logger.info(f"Crawling: {site_name}")
            try:
                site_records = crawl_site(site_name, site_cfg, page)
                all_records.extend(site_records)
            except Exception as e:
                logger.error(f"Crawler failed for {site_name}: {e}", exc_info=True)

        browser.close()

    logger.info(f"News crawler total: {len(all_records)} records across all sites")
    return all_records


# ── CSV helpers ───────────────────────────────────────────────────────────────

def get_existing_news_ids(filepath: str) -> set:
    ids = set()
    if not os.path.exists(filepath):
        return ids
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("source") != "ACLED" and row.get("event_id"):
                ids.add(row["event_id"])
    return ids


def save_news_records(records: list[dict], filepath: str):
    if not records:
        logger.info("No news records to save.")
        return
    existing = get_existing_news_ids(filepath)
    new = [r for r in records if r["event_id"] not in existing]
    if not new:
        logger.info("All crawled articles already in CSV.")
        return
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    file_exists = os.path.exists(filepath)
    with open(filepath, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        if not file_exists:
            writer.writeheader()
        writer.writerows(new)
    logger.info(f"Saved {len(new)} new news records → {filepath}")

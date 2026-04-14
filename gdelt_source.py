"""
gdelt_source.py
Pulls Nigeria kidnapping data from two GDELT endpoints:

1. GDELT Doc API (gdeltdoc library) — article-level, rolling ~3 months,
   no key needed. Used for continuous weekly pulls.

2. GDELT Events CSV files (master daily files) — for historical backfill
   beyond 3 months. Downloaded directly from the GDELT S3 mirror as
   daily CSV zips, filtered for Nigeria + kidnapping CAMEO codes.
   No key or registration required.

CAMEO event codes relevant to kidnapping:
   181  = Abduct, hijack, take hostage
   1811 = Abduct, kidnap
   1812 = Hijack
   1813 = Take hostage
"""

import csv
import gzip
import io
import logging
import os
import time
import zipfile
from datetime import date, datetime, timedelta

import requests
from gdeltdoc import Filters, GdeltDoc

from config import GDELT_KEYWORDS, GDELT_COUNTRY, START_DATE, OUTPUT_DIR, OUTPUT_FILE
from extractors import (
    CSV_COLUMNS, extract_actor, extract_lga, extract_release,
    extract_state, extract_victim_count, url_to_id,
)

logger = logging.getLogger(__name__)

# GDELT Events master file URL pattern (daily zips since 2013-04-01)
GDELT_EVENTS_BASE = "http://data.gdeltproject.org/events/{date}.export.CSV.zip"
GDELT_EVENTS_HEADER_URL = "http://data.gdeltproject.org/documentation/GDELT-Event_Codebook-V2.0.pdf"

# CAMEO codes for kidnapping/hostage events
KIDNAP_CAMEO = {"181", "1811", "1812", "1813"}

# Nigeria country codes used in GDELT Events files
NIGERIA_CODES = {"NI", "NIG"}  # FIPS and ISO variants


# ── Doc API (recent, article-level) ───────────────────────────────────────────

def fetch_gdelt_doc(start_date: str, end_date: str) -> list[dict]:
    """
    Use the GDELT Doc API to fetch kidnap-related articles about Nigeria.
    The Doc API supports a rolling window of roughly the last 3 months.
    Returns normalised record dicts.
    """
    gd = GdeltDoc()
    records = []

    for keyword in GDELT_KEYWORDS:
        logger.info(f"GDELT Doc API: keyword='{keyword}' {start_date}→{end_date}")
        try:
            f = Filters(
                keyword=keyword,
                country="Nigeria",   # FIPS 2-letter: NI
                start_date=start_date,
                end_date=end_date,
                num_records=250,
            )
            articles = gd.article_search(f)
        except Exception as e:
            logger.warning(f"GDELT Doc API error for '{keyword}': {e}")
            continue

        if articles is None or articles.empty:
            continue

        logger.info(f"  → {len(articles)} articles for '{keyword}'")

        for _, row in articles.iterrows():
            url   = str(row.get("url", ""))
            title = str(row.get("title", ""))
            seen  = str(row.get("seendate", ""))

            # Parse date: GDELT uses YYYYMMDDTHHmmssZ
            event_date = ""
            try:
                event_date = datetime.strptime(seen[:8], "%Y%m%d").strftime("%Y-%m-%d")
            except Exception:
                pass

            text = title
            release_date, release_info = extract_release(text)

            records.append({
                "source":           f"GDELT-Doc/{row.get('domain', '')}",
                "event_id":         url_to_id("GDELT", url),
                "event_date":       event_date,
                "event_type":       "Violence against civilians",
                "sub_event_type":   "Abduction/forced disappearance",
                "actor1":           extract_actor(text),
                "actor2":           "",
                "location":         extract_lga(text) or extract_state(text),
                "lga":              extract_lga(text),
                "state":            extract_state(text),
                "latitude":         "",
                "longitude":        "",
                "fatalities":       "",
                "notes":            title[:500],
                "estimated_victims": extract_victim_count(text),
                "release_date":     release_date,
                "release_info":     release_info,
            })

    # Deduplicate within this batch by event_id
    seen_ids: set = set()
    unique = []
    for r in records:
        if r["event_id"] not in seen_ids:
            seen_ids.add(r["event_id"])
            unique.append(r)

    logger.info(f"GDELT Doc: {len(unique)} unique records")
    return unique


# ── Events CSV backfill (historical) ──────────────────────────────────────────

def _iter_date_range(start: str, end: str):
    """Yield date strings YYYYMMDD between start and end (inclusive)."""
    cur = datetime.strptime(start, "%Y-%m-%d").date()
    fin = datetime.strptime(end,   "%Y-%m-%d").date()
    while cur <= fin:
        yield cur.strftime("%Y%m%d")
        cur += timedelta(days=1)


def _download_gdelt_day(date_str: str) -> list[list]:
    """Download and parse one day's GDELT Events CSV. Returns list of rows."""
    url = GDELT_EVENTS_BASE.format(date=date_str)
    try:
        resp = requests.get(url, timeout=30)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
            fname = z.namelist()[0]
            with z.open(fname) as f:
                reader = csv.reader(io.TextIOWrapper(f, encoding="utf-8"), delimiter="\t")
                return list(reader)
    except Exception as e:
        logger.debug(f"GDELT Events download failed for {date_str}: {e}")
        return []


def fetch_gdelt_events_backfill(start_date: str, end_date: str) -> list[dict]:
    """
    Download GDELT Events daily CSV files and extract Nigeria kidnapping rows.
    Use this for the historical backfill beyond the Doc API's 3-month window.

    GDELT Events CSV column indices (0-based):
      0  = GlobalEventID
      1  = Day (YYYYMMDD)
      26 = EventCode (CAMEO)
      51 = ActionGeo_CountryCode
      53 = ActionGeo_Lat
      54 = ActionGeo_Long
      57 = SOURCEURL
    """
    records = []
    dates = list(_iter_date_range(start_date, end_date))
    logger.info(f"GDELT Events backfill: {len(dates)} days ({start_date} → {end_date})")

    for i, date_str in enumerate(dates):
        rows = _download_gdelt_day(date_str)
        day_count = 0
        for row in rows:
            if len(row) < 58:
                continue
            cameo   = row[26].strip()
            country = row[51].strip().upper()
            if cameo not in KIDNAP_CAMEO or country not in NIGERIA_CODES:
                continue

            event_id = f"GDELT-EV-{row[0]}"
            url      = row[57].strip()
            lat      = row[53].strip()
            lon      = row[54].strip()
            ev_date  = row[1].strip()
            try:
                ev_date = datetime.strptime(ev_date, "%Y%m%d").strftime("%Y-%m-%d")
            except Exception:
                pass

            records.append({
                "source":            "GDELT-Events",
                "event_id":          event_id,
                "event_date":        ev_date,
                "event_type":        "Violence against civilians",
                "sub_event_type":    "Abduction/forced disappearance",
                "actor1":            "",
                "actor2":            "",
                "location":          "",
                "lga":               "",
                "state":             "",
                "latitude":          lat,
                "longitude":         lon,
                "fatalities":        "",
                "notes":             url[:500],
                "estimated_victims": "",
                "release_date":      "",
                "release_info":      "",
            })
            day_count += 1

        if day_count:
            logger.info(f"  {date_str}: {day_count} kidnap events")

        # Polite delay every 10 days
        if i % 10 == 9:
            time.sleep(1)

    logger.info(f"GDELT Events backfill: {len(records)} total records")
    return records


# ── Unified entry points ───────────────────────────────────────────────────────

def run_gdelt_recent(start_date: str, end_date: str) -> list[dict]:
    """Use Doc API for recent data (last ~3 months)."""
    return fetch_gdelt_doc(start_date, end_date)


def run_gdelt_backfill(start_date: str, end_date: str) -> list[dict]:
    """Use Events CSV files for historical data beyond 3 months."""
    return fetch_gdelt_events_backfill(start_date, end_date)

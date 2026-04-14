"""
main.py
Nigeria Kidnapping Data Pipeline
─────────────────────────────────
Orchestrates:
  1. Structured event source — ACLED or GDELT (set EVENT_SOURCE in config.py)
  2. News crawler — Playwright-based scraper for 5 Nigerian outlets
  3. Scheduler — runs every N days, appends new data, deduplicates

Usage:
    python main.py              # Run immediately, then schedule weekly
    python main.py --once       # Run once and exit (use with system cron)
    python main.py --backfill   # Force full historical backfill
    python main.py --source gdelt   # Override config source for this run
    python main.py --source acled   # Override config source for this run
    python main.py --skip-news      # Skip news crawler (structured source only)
    python main.py --skip-events    # Skip structured source (news only)
"""

import argparse
import csv
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta

import schedule

from config import (
    EVENT_SOURCE, OUTPUT_DIR, OUTPUT_FILE,
    START_DATE, SCHEDULE_INTERVAL_DAYS,
)
from extractors import CSV_COLUMNS
from news_crawler import crawl_all_sites, save_news_records

# ── Logging ───────────────────────────────────────────────────────────────────
os.makedirs(OUTPUT_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            os.path.join(OUTPUT_DIR, "pipeline.log"), encoding="utf-8"
        ),
    ],
)
logger = logging.getLogger("main")

MASTER_CSV = os.path.join(OUTPUT_DIR, OUTPUT_FILE)

THREE_MONTHS_AGO = (date.today() - timedelta(days=90)).strftime("%Y-%m-%d")
TODAY = date.today().strftime("%Y-%m-%d")


# ── CSV helpers ───────────────────────────────────────────────────────────────

def get_existing_ids(source_prefix: str = "") -> set:
    """Load event_ids already in the master CSV."""
    ids = set()
    if not os.path.exists(MASTER_CSV):
        return ids
    with open(MASTER_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            eid = row.get("event_id", "")
            src = row.get("source", "")
            if not source_prefix or src.startswith(source_prefix):
                ids.add(eid)
    return ids


def get_latest_date(source_prefix: str = "") -> str | None:
    """Find the most recent event_date in the CSV for a given source prefix."""
    if not os.path.exists(MASTER_CSV):
        return None
    latest = None
    with open(MASTER_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if source_prefix and not row.get("source", "").startswith(source_prefix):
                continue
            d = row.get("event_date", "")
            if d and (latest is None or d > latest):
                latest = d
    return latest


def has_any_records(source_prefix: str = "") -> bool:
    """Return True if the master CSV contains any rows for a source prefix."""
    if not os.path.exists(MASTER_CSV):
        return False
    with open(MASTER_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not source_prefix or row.get("source", "").startswith(source_prefix):
                return True
    return False


def append_records(records: list[dict], existing_ids: set):
    """Append de-duplicated records to master CSV."""
    new = [r for r in records if r.get("event_id") not in existing_ids]
    if not new:
        logger.info("No new records to append.")
        return 0
    file_exists = os.path.exists(MASTER_CSV)
    with open(MASTER_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        if not file_exists:
            writer.writeheader()
        writer.writerows(new)
    logger.info(f"Appended {len(new)} new records → {MASTER_CSV}")
    return len(new)


# ── Event source runner ───────────────────────────────────────────────────────

def run_event_source(source: str, backfill: bool = False):
    """
    Run either ACLED or GDELT as the structured event source.
    Automatically selects the right date range (incremental or full backfill).
    """
    source = source.lower()

    if source == "acled":
        from acled_source import fetch_acled
        latest = get_latest_date("ACLED") if not backfill else None
        start  = latest or START_DATE
        end    = TODAY
        logger.info(f"[ACLED] Fetching {start} → {end}")
        records = fetch_acled(start_date=start, end_date=end)
        existing = get_existing_ids("ACLED")
        append_records(records, existing)

    elif source == "gdelt":
        from gdelt_source import run_gdelt_recent, run_gdelt_backfill

        # If user explicitly requests backfill, always do it.
        # If user did NOT request backfill but we don't yet have any historical
        # GDELT-Events rows, do an initial backfill automatically starting at
        # START_DATE (e.g. 2020-01-01).
        needs_initial_backfill = (not backfill) and (not has_any_records("GDELT-Events"))

        if backfill or needs_initial_backfill:
            # Historical: use Events CSV files from START_DATE up to 3 months ago
            hist_end = THREE_MONTHS_AGO
            label = "Historical backfill" if backfill else "Initial historical backfill"
            logger.info(f"[GDELT] {label}: {START_DATE} → {hist_end}")
            hist_records = run_gdelt_backfill(START_DATE, hist_end)
            existing = get_existing_ids("GDELT")
            append_records(hist_records, existing)

        # Recent: always use Doc API for last 3 months (covers ongoing updates too)
        latest = get_latest_date("GDELT") if not backfill else None
        start  = max(latest or THREE_MONTHS_AGO, THREE_MONTHS_AGO)
        logger.info(f"[GDELT] Recent pull (Doc API): {start} → {TODAY}")
        recent_records = run_gdelt_recent(start, TODAY)
        existing = get_existing_ids("GDELT")
        append_records(recent_records, existing)

    else:
        logger.error(f"Unknown EVENT_SOURCE: '{source}'. Choose 'acled' or 'gdelt'.")


# ── News crawler runner ───────────────────────────────────────────────────────

def run_news():
    logger.info("[News] Starting Playwright crawler …")
    records = crawl_all_sites()
    save_news_records(records, MASTER_CSV)


# ── Main pipeline ─────────────────────────────────────────────────────────────

def run_pipeline(source: str = None, backfill: bool = False,
                 skip_news: bool = False, skip_events: bool = False):

    source = source or EVENT_SOURCE
    logger.info("=" * 60)
    logger.info(f"Pipeline started — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Event source: {source.upper()} | Backfill: {backfill}")

    if not skip_events:
        try:
            run_event_source(source, backfill=backfill)
        except Exception as e:
            logger.error(f"Event source stage failed: {e}", exc_info=True)

    if not skip_news:
        try:
            run_news()
        except Exception as e:
            logger.error(f"News crawler stage failed: {e}", exc_info=True)

    # Summary
    total = 0
    if os.path.exists(MASTER_CSV):
        with open(MASTER_CSV, "r", encoding="utf-8") as f:
            total = sum(1 for _ in csv.reader(f)) - 1

    logger.info(f"Pipeline complete. Total records in CSV: {total}")
    logger.info(f"Output: {os.path.abspath(MASTER_CSV)}")
    logger.info("=" * 60)


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Nigeria Kidnapping Data Pipeline")
    parser.add_argument("--once",         action="store_true",
                        help="Run once and exit")
    parser.add_argument("--backfill",     action="store_true",
                        help="Force full historical backfill")
    parser.add_argument("--source",       choices=["acled", "gdelt"],
                        help="Override EVENT_SOURCE in config.py for this run")
    parser.add_argument("--skip-news",    action="store_true",
                        help="Skip the news crawler")
    parser.add_argument("--skip-events",  action="store_true",
                        help="Skip the structured event source")
    args = parser.parse_args()

    run_pipeline(
        source=args.source,
        backfill=args.backfill,
        skip_news=args.skip_news,
        skip_events=args.skip_events,
    )

    if args.once:
        logger.info("--once flag: exiting after single run.")
        return

    logger.info(f"Scheduling pipeline every {SCHEDULE_INTERVAL_DAYS} day(s).")
    schedule.every(SCHEDULE_INTERVAL_DAYS).days.do(run_pipeline)

    while True:
        schedule.run_pending()
        time.sleep(3600)


if __name__ == "__main__":
    main()

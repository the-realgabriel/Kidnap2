"""
acled_source.py
Pulls Nigeria kidnapping/abduction events from the ACLED API.
Requires ACLED_API_KEY and ACLED_EMAIL in config.py.
"""

import logging
import requests
from datetime import date

from config import ACLED_API_KEY, ACLED_EMAIL, ACLED_BASE_URL, START_DATE
from extractors import (
    CSV_COLUMNS, extract_actor, extract_lga, extract_release,
    extract_state, extract_victim_count,
)

logger = logging.getLogger(__name__)


def fetch_acled(start_date: str = None, end_date: str = None) -> list[dict]:
    start_date = start_date or START_DATE
    end_date   = end_date   or date.today().strftime("%Y-%m-%d")

    params = {
        "key":               ACLED_API_KEY,
        "email":             ACLED_EMAIL,
        "country":           "Nigeria",
        "event_type":        "Violence against civilians",
        "sub_event_type":    "Abduction/forced disappearance",
        "event_date":        f"{start_date}|{end_date}",
        "event_date_where":  "BETWEEN",
        "fields":            (
            "event_id_cnty|event_date|event_type|sub_event_type|"
            "actor1|actor2|location|admin1|admin2|latitude|longitude|fatalities|notes"
        ),
        "limit":             0,
        "export_type":       "json",
    }

    logger.info(f"ACLED pull: {start_date} → {end_date}")
    try:
        resp = requests.get(ACLED_BASE_URL, params=params, timeout=60)
        resp.raise_for_status()
        raw = resp.json().get("data", [])
    except Exception as e:
        logger.error(f"ACLED request failed: {e}")
        return []

    logger.info(f"ACLED returned {len(raw)} events")
    records = []
    for ev in raw:
        notes = ev.get("notes", "")
        release_date, release_info = extract_release(notes)
        records.append({
            "source":            "ACLED",
            "event_id":          ev.get("event_id_cnty", ""),
            "event_date":        ev.get("event_date", ""),
            "event_type":        ev.get("event_type", ""),
            "sub_event_type":    ev.get("sub_event_type", ""),
            "actor1":            ev.get("actor1", ""),
            "actor2":            ev.get("actor2", ""),
            "location":          ev.get("location", ""),
            "lga":               ev.get("admin2", ""),
            "state":             ev.get("admin1", ""),
            "latitude":          ev.get("latitude", ""),
            "longitude":         ev.get("longitude", ""),
            "fatalities":        ev.get("fatalities", ""),
            "notes":             notes,
            "estimated_victims": extract_victim_count(notes),
            "release_date":      release_date,
            "release_info":      release_info,
        })
    return records

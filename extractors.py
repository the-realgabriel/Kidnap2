"""
extractors.py
Shared text-extraction helpers used by all data source modules.
"""

import re
import hashlib

NIGERIAN_STATES = [
    "Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa",
    "Benue", "Borno", "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti",
    "Enugu", "Gombe", "Imo", "Jigawa", "Kaduna", "Kano", "Katsina",
    "Kebbi", "Kogi", "Kwara", "Lagos", "Nasarawa", "Niger", "Ogun",
    "Ondo", "Osun", "Oyo", "Plateau", "Rivers", "Sokoto", "Taraba",
    "Yobe", "Zamfara", "FCT", "Abuja",
]

ACTOR_PATTERNS = [
    (r"bandits?",                          "Bandits"),
    (r"boko\s*haram",                      "Boko Haram"),
    (r"ISWAP|Islamic State West Africa",   "ISWAP"),
    (r"herdsmen|fulani\s+(?:herdsmen|militia)", "Fulani Herdsmen"),
    (r"unknown\s+gunmen|armed\s+men",      "Unknown Gunmen"),
    (r"pirates?",                          "Pirates"),
    (r"IPOB|ESN|separatist",               "IPOB/ESN"),
    (r"kidnappers?",                       "Kidnappers (unknown)"),
]


def url_to_id(prefix: str, url: str) -> str:
    return f"{prefix}-" + hashlib.md5(url.encode()).hexdigest()[:10]


def extract_victim_count(text: str) -> str:
    patterns = [
        r"(\d+)\s+(?:persons?|people|civilians?|students?|farmers?|workers?|"
        r"women|men|children|victims?|passengers?|travellers?)\s+"
        r"(?:were\s+)?(?:kidnapped|abducted|taken|seized|missing)",
        r"(?:kidnapped?|abducted?|seized)\s+(\d+)\s+(?:persons?|people|civilians?)",
        r"(\d+)\s+(?:persons?|people)\s+(?:were\s+)?(?:taken\s+hostage|held\s+hostage)",
        r"(\d+)\s+hostages?",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1)
    return ""


def extract_state(text: str) -> str:
    for state in NIGERIAN_STATES:
        if re.search(rf"\b{re.escape(state)}\b", text, re.IGNORECASE):
            return state
    return ""


def extract_lga(text: str) -> str:
    m = re.search(
        r"(?:in|at|near)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)"
        r"\s+(?:Local Government Area|Local Government|LGA|council)",
        text
    )
    return m.group(1) if m else ""


def extract_actor(text: str) -> str:
    for pattern, label in ACTOR_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return label
    return ""


def extract_release(text: str) -> tuple[str, str]:
    """Returns (release_date_str, release_sentence)."""
    release_kws = ["releas", "freed", "rescued", "escaped", "ransom paid", "regain"]
    date_pat = (
        r"(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4}|\d{4}-\d{2}-\d{2}|"
        r"(?:January|February|March|April|May|June|July|August|"
        r"September|October|November|December)\s+\d{1,2},?\s+\d{4})"
    )
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if any(kw in sent.lower() for kw in release_kws):
            date_m = re.search(date_pat, sent)
            return (date_m.group(1) if date_m else ""), sent.strip()[:300]
    return "", ""


def extract_pub_date(text: str) -> str:
    """Try to pull a YYYY-MM-DD date from raw text."""
    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else ""


# Canonical CSV columns shared by all sources
CSV_COLUMNS = [
    "source", "event_id", "event_date", "event_type", "sub_event_type",
    "actor1", "actor2", "location", "lga", "state",
    "latitude", "longitude", "fatalities", "notes",
    "estimated_victims", "release_date", "release_info",
]

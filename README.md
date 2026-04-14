# Nigeria Kidnapping Data Pipeline

Collects and continuously updates structured kidnapping incident data for Nigeria from:
- **GDELT** (default) — fully free, no registration, no API key
- **ACLED** (optional) — higher quality structured data, requires free account
- **Nigerian news outlets** — Playwright-based crawlers for Punch, Vanguard, ThisDay, Daily Trust, Premium Times

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt
playwright install chromium

# 2. Run immediately with GDELT (no setup needed)
python main.py --once --backfill

# 3. Or run continuously (weekly schedule)
python main.py
```

---

## Switching Between GDELT and ACLED

Edit `config.py`:

```python
EVENT_SOURCE = "gdelt"   # Free, no key — default
EVENT_SOURCE = "acled"   # Better data, requires key
```

Or override per-run:
```bash
python main.py --source gdelt
python main.py --source acled
```

---

## All Command-Line Options

```bash
python main.py                        # Run now, then schedule weekly
python main.py --once                 # Run once and exit
python main.py --backfill             # Full historical pull from START_DATE
python main.py --source gdelt         # Use GDELT for this run
python main.py --source acled         # Use ACLED for this run
python main.py --skip-news            # Skip crawler, structured source only
python main.py --skip-events          # Skip structured source, crawler only
```

---

## ACLED Setup (optional)

1. Register at: https://acleddata.com/user/register
2. Accept Terms of Use, then click "Add New Key" in your account
3. Add to `config.py`:
```python
ACLED_API_KEY = "your-key"
ACLED_EMAIL   = "your@email.com"
EVENT_SOURCE  = "acled"
```

---

## CSV Output Fields

| Field | Description |
|---|---|
| `source` | ACLED / GDELT-Doc / GDELT-Events / outlet name |
| `event_id` | Unique ID per record |
| `event_date` | Date of incident (YYYY-MM-DD) |
| `actor1` | Perpetrator group (Bandits, Boko Haram, etc.) |
| `state` | Nigerian state |
| `lga` | Local Government Area (where extractable) |
| `latitude` / `longitude` | Coordinates (ACLED + GDELT-Events only) |
| `fatalities` | Deaths (ACLED only) |
| `estimated_victims` | People kidnapped (extracted from text) |
| `release_date` | Release date if mentioned |
| `release_info` | Sentence mentioning release |
| `notes` | Raw article/event summary |

---

## How GDELT Works in This Pipeline

- **Recent data (last ~3 months):** Uses the GDELT Doc API — searches article text by keyword, returns article URLs and metadata. Very fast, no key needed.
- **Historical backfill (beyond 3 months):** Downloads daily GDELT Events CSV files from the GDELT S3 mirror, filtered by CAMEO codes 181/1811/1812/1813 (kidnapping/hostage events) and Nigeria country code. Slower but covers back to 2013.

### GDELT limitation to be aware of
GDELT counts news *reports* not events — one kidnapping covered by 10 outlets = 10 records. The pipeline deduplicates by URL hash, but you may still see near-duplicates from different outlets covering the same incident. Use the `notes` column to identify and merge these manually.

---

## Cron Setup (alternative to built-in scheduler)

```bash
# Run every Monday at 7am
0 7 * * 1 /usr/bin/python3 /path/to/nigeria_kidnap_tracker/main.py --once
```

Logs saved to `output/pipeline.log`.

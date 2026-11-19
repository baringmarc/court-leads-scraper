from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "leads.db"
FB_STATE_PATH = DATA_DIR / "fb_state.json"   # saved Facebook login (never commit this)
CSV_PATH = DATA_DIR / "leads.csv"            # fallback when no Google Sheet configured
GROUPS_FILE = BASE_DIR / "groups.txt"        # one Facebook group URL per line

# Google Sheets
SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
SHEET_TAB = os.getenv("GOOGLE_SHEET_TAB", "Leads")
SERVICE_ACCOUNT_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", str(BASE_DIR / "service_account.json"))

# Scoring / volume (keep modest: daily + polite = fewer blocks)
MIN_SCORE = int(os.getenv("MIN_SCORE", "4"))
CITIES_PER_RUN = int(os.getenv("CITIES_PER_RUN", "6"))          # rotates through PH_PLACES
MAPS_RESULTS_PER_QUERY = int(os.getenv("MAPS_RESULTS_PER_QUERY", "20"))
MAPS_DETAIL_CAP = int(os.getenv("MAPS_DETAIL_CAP", "120"))      # place pages opened per run
FB_PAGE_CAP = int(os.getenv("FB_PAGE_CAP", "40"))               # FB pages opened per run
FB_SEARCH_CAP = int(os.getenv("FB_SEARCH_CAP", "40"))              # FB searches per run
FB_GROUP_SCROLLS = int(os.getenv("FB_GROUP_SCROLLS", "6"))
RESEEN_DAYS = int(os.getenv("RESEEN_DAYS", "30"))               # re-check rejected venues after N days

# Pacing (seconds) - random pause between page loads
PAUSE_MIN = float(os.getenv("PAUSE_MIN", "2.5"))
PAUSE_MAX = float(os.getenv("PAUSE_MAX", "6.0"))

# Auto-scan every group you've joined whose NAME looks sports-related (in addition to groups.txt)
AUTO_JOINED_GROUPS = os.getenv("AUTO_JOINED_GROUPS", "1") == "1"
GROUP_KEYWORDS = re.compile(
    os.getenv("GROUP_KEYWORDS", r"pickle|badminton|basketball|tennis|volley|futsal|padel|squash|court|sports|hoops|ballers"),
    re.I,
)

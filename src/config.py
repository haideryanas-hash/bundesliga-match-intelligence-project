"""Central configuration. Values come from environment variables / the .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://analyst:change_me@localhost:5432/capstone",
)
RAW_DIR = Path(os.getenv("RAW_DIR", PROJECT_ROOT / "data" / "raw"))
SQL_DIR = PROJECT_ROOT / "sql"
DOCS_DIR = PROJECT_ROOT / "docs"

BASE_URL = "https://api.openligadb.de"
API_PAUSE_SECONDS = 1.0          # be polite to the volunteer-run API
API_RETRIES = 3

LEAGUES = {
    "bl1": {"tier": 1, "default_name": "1. Fußball-Bundesliga"},
    "bl2": {"tier": 2, "default_name": "2. Fußball-Bundesliga"},
}
FIRST_SEASON = int(os.getenv("FIRST_SEASON", 2010))
LAST_SEASON = int(os.getenv("LAST_SEASON", 2025))   # 2025 means 2025/26

TEAMS_PER_LEAGUE = 18
MATCHES_PER_TEAM = 34
MATCHES_PER_SEASON = 306         # 18 teams x 17 x 2

# Model settings
TRAIN_END_SEASON = 2018          # fit on 2010..2018, test on 2019..LAST_SEASON
INITIAL_RATING = 1500.0
N_SIMS = 10_000
RANDOM_SEED = 42

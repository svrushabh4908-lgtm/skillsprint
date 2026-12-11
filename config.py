"""Project settings, read from the .env file (see .env.example)."""
import logging
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DB_PATH = BASE_DIR / os.getenv("DB_PATH", "skillsprint.db")
SCHEMA_PATH = BASE_DIR / "schema.sql"
ANALYSIS_SQL_PATH = BASE_DIR / "sql" / "analysis.sql"
RAW_DIR = BASE_DIR / os.getenv("RAW_DATA_DIR", "data/raw")
CLEAN_DIR = BASE_DIR / os.getenv("CLEAN_DATA_DIR", "data/clean")
LOG_DIR = BASE_DIR / os.getenv("LOG_DIR", "logs")
EVIDENCE_DIR = BASE_DIR / "evidence"
COUNTRIES_FALLBACK = BASE_DIR / "data" / "countries_fallback.json"

COUNTRIES_API_URL = os.getenv(
    "COUNTRIES_API_URL",
    "https://restcountries.com/v3.1/all?fields=name,cca2,region,subregion",
)
API_TIMEOUT = int(os.getenv("API_TIMEOUT", "15"))
FAKER_SEED = int(os.getenv("FAKER_SEED", "42"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


def setup_logging(name: str, console: bool = True) -> Path:
    """Log to a new time-stamped file in logs/ (and to the console)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOG_DIR / f"{name}_{stamp}.log"
    handlers = [logging.FileHandler(log_file)]
    if console:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=LOG_LEVEL,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )
    return log_file

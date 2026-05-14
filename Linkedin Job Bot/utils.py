"""
utils.py — Shared Utility Functions
====================================
Contains helpers used across linkedin_scraper.py and gmail_sender.py:
  - Logging setup
  - CSV read/write helpers
  - Human-like random delay
  - Email regex extraction
  - Duplicate detection
  - Telegram notification (optional)
"""

import os
import re
import csv
import time
import random
import logging
import requests
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# ── Load .env ─────────────────────────────────────────────────────────────────
load_dotenv()

# ── File Paths ────────────────────────────────────────────────────────────────
BASE_DIR       = Path(__file__).parent
JOBS_CSV       = BASE_DIR / "jobs.csv"
SENT_LOGS_CSV  = BASE_DIR / "sent_logs.csv"
ERROR_LOG_TXT  = BASE_DIR / "logs" / "error_logs.txt"
SESSION_FILE   = BASE_DIR / "logs" / "linkedin_session.json"

# CSV column schemas
JOBS_COLUMNS = [
    "recruiter_name",
    "recruiter_email",
    "linkedin_profile",
    "post_time",
    "keyword",
    "post_url",
    "message_status",   # "pending" | "sent" | "failed"
]

SENT_LOGS_COLUMNS = [
    "recruiter_email",
    "recruiter_name",
    "sent_time",
    "status",           # "success" | "failed"
    "failure_reason",
]

# ── Logging Setup ─────────────────────────────────────────────────────────────
def setup_logger(name: str = "LinkedInBot") -> logging.Logger:
    """
    Creates a logger that writes to both the terminal and a rotating log file.
    The file lives at logs/bot.log.
    """
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)

    logger = logging.getLogger(name)
    if logger.handlers:
        # Prevent duplicate handlers if called multiple times
        return logger

    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s  [%(levelname)-8s]  %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler (INFO and above)
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)

    # File handler (DEBUG and above)
    fh = logging.FileHandler(log_dir / "bot.log", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    logger.addHandler(ch)
    logger.addHandler(fh)
    return logger


logger = setup_logger()


# ── CSV Helpers ───────────────────────────────────────────────────────────────
def init_csv(filepath: Path, columns: list) -> None:
    """
    Create a CSV file with the given column headers if it doesn't already exist.
    This prevents us from overwriting existing data on restart.
    """
    if not filepath.exists():
        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
        logger.debug(f"Initialized CSV: {filepath.name}")


def append_to_csv(filepath: Path, row: dict, columns: list) -> None:
    """
    Append a single dictionary row to a CSV file.
    Missing keys are written as empty strings.
    """
    with open(filepath, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        # Fill missing keys with empty string
        safe_row = {col: row.get(col, "") for col in columns}
        writer.writerow(safe_row)


def read_csv_as_dicts(filepath: Path) -> list[dict]:
    """
    Read an entire CSV and return a list of row dicts.
    Returns empty list if the file doesn't exist.
    """
    if not filepath.exists():
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def update_job_status(email: str, new_status: str) -> None:
    """
    Update the 'message_status' field in jobs.csv for a given recruiter email.
    Rewrites the whole file — acceptable since CSV is small.
    """
    rows = read_csv_as_dicts(JOBS_CSV)
    for row in rows:
        if row.get("recruiter_email", "").lower() == email.lower():
            row["message_status"] = new_status

    with open(JOBS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=JOBS_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def get_existing_emails() -> set:
    """
    Return a set of all recruiter emails already stored in jobs.csv.
    Used for deduplication during scraping.
    """
    rows = read_csv_as_dicts(JOBS_CSV)
    return {r.get("recruiter_email", "").lower() for r in rows if r.get("recruiter_email")}


def get_pending_jobs() -> list[dict]:
    """
    Return only the rows in jobs.csv where message_status == 'pending'.
    These are the jobs that still need an email sent.
    """
    rows = read_csv_as_dicts(JOBS_CSV)
    return [r for r in rows if r.get("message_status", "pending") == "pending"]


# ── Regex Email Extractor ─────────────────────────────────────────────────────
# Matches standard email addresses, including dots/hyphens in local part
EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)

def extract_emails_from_text(text: str) -> list[str]:
    """
    Pull all email addresses found in a block of text using regex.
    Returns a deduplicated list (preserving order of first occurrence).
    """
    found = EMAIL_REGEX.findall(text)
    # Deduplicate while preserving order
    seen = set()
    unique = []
    for email in found:
        low = email.lower()
        if low not in seen:
            seen.add(low)
            unique.append(email)
    return unique


# ── Human-like Delays ─────────────────────────────────────────────────────────
def random_delay(min_sec: float = 1.5, max_sec: float = 4.0) -> None:
    """
    Sleep for a random duration between min_sec and max_sec.
    Mimics the natural reading/thinking pace of a human user.
    """
    delay = random.uniform(min_sec, max_sec)
    logger.debug(f"Sleeping {delay:.2f}s …")
    time.sleep(delay)


def short_delay() -> None:
    """Very short pause — used between micro-interactions like clicks."""
    random_delay(0.3, 1.2)


def long_delay() -> None:
    """Longer pause — used after page loads or heavy actions."""
    random_delay(3.0, 7.0)


# ── Error Logging ─────────────────────────────────────────────────────────────
def log_error(context: str, error: Exception) -> None:
    """
    Append a timestamped error entry to logs/error_logs.txt.
    """
    ERROR_LOG_TXT.parent.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(ERROR_LOG_TXT, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {context}: {type(error).__name__}: {error}\n")
    logger.error(f"{context}: {error}")


# ── Telegram Notifications (Optional) ────────────────────────────────────────
def send_telegram_notification(message: str) -> bool:
    """
    Send a Telegram message via the Bot API.
    Requires TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env.
    Returns True on success, False if not configured or on failure.
    """
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id   = os.getenv("TELEGRAM_CHAT_ID",   "").strip()

    if not bot_token or not chat_id:
        logger.debug("Telegram not configured — skipping notification.")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message, "parse_mode": "Markdown"}
    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        logger.info("Telegram notification sent.")
        return True
    except Exception as e:
        log_error("Telegram notification", e)
        return False


# ── Misc Helpers ──────────────────────────────────────────────────────────────
def get_env_required(key: str) -> str:
    """
    Fetch an environment variable, raising a clear error if it's missing.
    """
    value = os.getenv(key, "").strip()
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{key}' is not set. "
            f"Please add it to your .env file."
        )
    return value


def parse_keywords() -> list[str]:
    """
    Parse SEARCH_KEYWORDS from .env (comma-separated string)
    and return a cleaned list.
    """
    raw = os.getenv("SEARCH_KEYWORDS", "Java Developer,Contract")
    return [kw.strip() for kw in raw.split(",") if kw.strip()]


def timestamp_now() -> str:
    """Return a human-readable timestamp string for logs and CSV entries."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

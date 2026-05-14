"""
main.py — LinkedIn Job Bot Orchestrator
========================================
Entry point for the automation pipeline.

Run modes:
  python main.py              → Full pipeline (scrape + send)
  python main.py --scrape     → Scrape LinkedIn only
  python main.py --send       → Send emails only (from existing jobs.csv)
  python main.py --dashboard  → Launch Streamlit dashboard
  python main.py --status     → Print stats from CSV files

Pipeline steps:
  1. Validate environment variables
  2. Run LinkedIn scraper  (linkedin_scraper.py)
  3. Run Gmail sender      (gmail_sender.py)
  4. Print final summary
"""

import sys
import asyncio
from pathlib import Path
from dotenv import load_dotenv

from utils import (
    setup_logger,
    JOBS_CSV,
    SENT_LOGS_CSV,
    get_env_required,
    read_csv_as_dicts,
    parse_keywords,
    send_telegram_notification,
)
from linkedin_scraper import run_scraper
from gmail_sender     import run_email_sender

load_dotenv()
logger = setup_logger("Main")

# ── Pre-flight Checks ─────────────────────────────────────────────────────────
REQUIRED_ENV_VARS = [
    "LINKEDIN_EMAIL",
    "LINKEDIN_PASSWORD",
    "GMAIL_EMAIL",
    "GMAIL_APP_PASSWORD",
]

def validate_environment() -> bool:
    """
    Check that all required .env variables are present before starting.
    Exits with a clear error message if anything is missing.
    """
    missing = []
    for var in REQUIRED_ENV_VARS:
        import os
        if not os.getenv(var, "").strip():
            missing.append(var)

    if missing:
        logger.error(
            f"Missing required environment variable(s): {', '.join(missing)}\n"
            f"  → Add them to your .env file and try again."
        )
        return False

    resume = Path(__file__).parent / "resumes" / "resume.pdf"
    if not resume.exists():
        logger.error(
            f"Resume not found at: {resume}\n"
            f"  → Place your PDF at resumes/resume.pdf"
        )
        return False

    logger.info("Environment validation passed ✔")
    return True


# ── Status Printer ─────────────────────────────────────────────────────────────
def print_status() -> None:
    """Print a quick summary of jobs.csv and sent_logs.csv."""
    jobs = read_csv_as_dicts(JOBS_CSV) if JOBS_CSV.exists() else []
    sent = read_csv_as_dicts(SENT_LOGS_CSV) if SENT_LOGS_CSV.exists() else []

    pending  = sum(1 for r in jobs if r.get("message_status") == "pending")
    sent_ok  = sum(1 for r in jobs if r.get("message_status") == "sent")
    failed   = sum(1 for r in jobs if r.get("message_status") == "failed")

    print("\n" + "═" * 50)
    print("  LinkedIn Job Bot — Status Report")
    print("═" * 50)
    print(f"  Total jobs scraped  : {len(jobs)}")
    print(f"  Pending             : {pending}")
    print(f"  Emails sent         : {sent_ok}")
    print(f"  Failed              : {failed}")
    print(f"  Total log entries   : {len(sent)}")
    print("═" * 50 + "\n")


# ── Full Pipeline ─────────────────────────────────────────────────────────────
async def run_full_pipeline() -> None:
    """
    Execute the complete pipeline:
      1. Scrape LinkedIn posts for all configured keywords
      2. Send application emails to all newly discovered recruiters
    """
    logger.info("=" * 60)
    logger.info("  LinkedIn Job Bot — Starting Full Pipeline")
    logger.info(f"  Keywords: {parse_keywords()}")
    logger.info("=" * 60)

    # ── Step 1: Scrape LinkedIn ────────────────────────────────────────────
    logger.info("\n[ STEP 1 ] LinkedIn Scraping …")
    try:
        new_records = await run_scraper()
        logger.info(f"  Scraping done — {new_records} new recruiter(s) found.")
    except Exception as e:
        logger.error(f"Scraping failed: {e}")
        new_records = 0

    if new_records == 0:
        logger.warning(
            "No new recruiter emails found. "
            "Check your keywords or LinkedIn session."
        )

    # ── Step 2: Send Emails ────────────────────────────────────────────────
    logger.info("\n[ STEP 2 ] Sending Application Emails …")
    try:
        stats = run_email_sender()
    except Exception as e:
        logger.error(f"Email sending failed: {e}")
        stats = {"sent": 0, "failed": 0, "skipped": 0}

    # ── Final Summary ──────────────────────────────────────────────────────
    print_status()

    send_telegram_notification(
        f"*LinkedIn Job Bot — Pipeline Complete* 🎉\n"
        f"New leads scraped : {new_records}\n"
        f"Emails sent       : {stats.get('sent', 0)}\n"
        f"Emails failed     : {stats.get('failed', 0)}"
    )


# ── CLI Argument Dispatch ─────────────────────────────────────────────────────
def main() -> None:
    args = sys.argv[1:]

    if "--help" in args or "-h" in args:
        print(__doc__)
        return

    if "--status" in args:
        print_status()
        return

    if "--dashboard" in args:
        import subprocess
        subprocess.run(["streamlit", "run", "dashboard.py"])
        return

    if not validate_environment():
        sys.exit(1)

    if "--scrape" in args:
        logger.info("Running scraper only…")
        asyncio.run(run_scraper())

    elif "--send" in args:
        logger.info("Running email sender only…")
        run_email_sender()

    else:
        # Default: full pipeline
        asyncio.run(run_full_pipeline())


if __name__ == "__main__":
    main()

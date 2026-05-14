"""
gmail_sender.py — Gmail Application Email Sender
==================================================
Reads recruiter records from jobs.csv (status = 'pending'),
composes a professional job application email, attaches resume.pdf,
sends via Gmail SMTP, and updates tracking files.

Features:
  - Gmail App Password authentication (no OAuth needed)
  - Retry logic (up to 3 attempts per email)
  - Rate limiting between sends (configurable via .env)
  - Updates jobs.csv and sent_logs.csv after each send
  - Logs errors to logs/error_logs.txt
  - Optional AI-powered personalised email body (Bonus)

Usage:
    from gmail_sender import run_email_sender
    run_email_sender()

Or:
    python gmail_sender.py
"""

import os
import time
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text      import MIMEText
from email.mime.base      import MIMEBase
from email                import encoders
from pathlib              import Path
from textwrap             import dedent

from dotenv import load_dotenv

from utils import (
    setup_logger,
    JOBS_CSV,
    SENT_LOGS_CSV,
    SENT_LOGS_COLUMNS,
    init_csv,
    append_to_csv,
    get_pending_jobs,
    update_job_status,
    log_error,
    random_delay,
    get_env_required,
    send_telegram_notification,
    timestamp_now,
)

load_dotenv()
logger = setup_logger("GmailSender")

# ── Config ────────────────────────────────────────────────────────────────────
GMAIL_HOST       = "smtp.gmail.com"
GMAIL_PORT       = 587          # TLS
MAX_RETRIES      = 3
RETRY_WAIT_SEC   = 10           # Seconds to wait between retry attempts
EMAIL_SEND_DELAY = int(os.getenv("EMAIL_SEND_DELAY", "30"))
BASE_DIR         = Path(__file__).parent
RESUME_PATH      = BASE_DIR / os.getenv("RESUME_PATH", "resumes/resume.pdf")


# ── Candidate Info ────────────────────────────────────────────────────────────
def get_candidate_info() -> dict:
    """Load candidate details from environment variables."""
    return {
        "name":        os.getenv("CANDIDATE_NAME",       "Your Name"),
        "phone":       os.getenv("PHONE",                "+1-000-000-0000"),
        "email":       get_env_required("GMAIL_EMAIL"),
        "skills":      os.getenv("SKILLS",               "Java, Spring Boot"),
        "experience":  os.getenv("YEARS_OF_EXPERIENCE",  "3"),
    }


# ── Email Template ────────────────────────────────────────────────────────────
def compose_email_body(candidate: dict, recruiter_name: str, keyword: str) -> str:
    """
    Build the plain-text body of the application email.
    Variables are filled from the candidate dict and recruiter data.
    You can customise the template below freely.
    """
    # Use first name only if full name is long, else use full name
    recruiter_first = recruiter_name.split()[0] if recruiter_name != "Unknown" else "Hiring Manager"

    body = dedent(f"""
    Dear {recruiter_first},

    I came across your recent post on LinkedIn regarding a {keyword} opportunity, and I am very interested in being considered for the role.

    Allow me to briefly introduce myself:

    My name is {candidate['name']}, and I am a software professional with {candidate['experience']} years of hands-on experience in {candidate['skills']}. I have a strong background in designing and delivering scalable enterprise solutions, and I am actively looking for {keyword} engagements.

    Here is a quick summary of what I bring to the table:
      • Core Skills      : {candidate['skills']}
      • Years of Experience : {candidate['experience']}+
      • Availability     : Immediate / 2 weeks
      • Preferred Mode   : Contract / Full-time

    I have attached my updated resume for your review. I would welcome the opportunity to connect and discuss how my skills align with your client's requirements.

    Please feel free to reach me at:
      📧 {candidate['email']}
      📞 {candidate['phone']}

    Thank you for your time, and I look forward to hearing from you.

    Warm regards,
    {candidate['name']}
    {candidate['phone']}
    {candidate['email']}
    """).strip()

    return body


def compose_subject(candidate: dict, keyword: str) -> str:
    """Build the email subject line."""
    return (
        f"Application for {keyword} Role — {candidate['name']} "
        f"({candidate['experience']}+ yrs | {candidate['skills'].split(',')[0].strip()})"
    )


# ── Resume Attachment ─────────────────────────────────────────────────────────
def attach_resume(msg: MIMEMultipart) -> bool:
    """
    Attach resume.pdf to the email message.
    Returns True on success, False if the file is missing.
    """
    if not RESUME_PATH.exists():
        logger.error(
            f"Resume not found at '{RESUME_PATH}'. "
            "Place your PDF at resumes/resume.pdf"
        )
        return False

    with open(RESUME_PATH, "rb") as f:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(f.read())

    encoders.encode_base64(part)
    part.add_header(
        "Content-Disposition",
        f'attachment; filename="{RESUME_PATH.name}"',
    )
    msg.attach(part)
    logger.debug(f"Resume attached: {RESUME_PATH.name}")
    return True


# ── SMTP Send Logic ───────────────────────────────────────────────────────────
def send_email(
    smtp: smtplib.SMTP,
    sender_email: str,
    to_email:     str,
    subject:      str,
    body:         str,
) -> None:
    """
    Build a MIMEMultipart email, attach the resume, and send it.
    Raises an exception if sending fails (caller handles retries).
    """
    msg = MIMEMultipart()
    msg["From"]    = sender_email
    msg["To"]      = to_email
    msg["Subject"] = subject

    # Attach plain-text body
    msg.attach(MIMEText(body, "plain"))

    # Attach resume PDF
    attach_resume(msg)

    smtp.sendmail(sender_email, to_email, msg.as_string())


def send_with_retry(
    smtp: smtplib.SMTP,
    sender_email: str,
    to_email:     str,
    subject:      str,
    body:         str,
) -> tuple[bool, str]:
    """
    Attempt to send an email up to MAX_RETRIES times.

    Returns
    -------
    (True, "")          on success
    (False, reason_str) on final failure
    """
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            send_email(smtp, sender_email, to_email, subject, body)
            logger.info(f"  ✔ Sent to {to_email} (attempt {attempt})")
            return True, ""
        except smtplib.SMTPRecipientsRefused as e:
            reason = f"Recipient refused: {e}"
            logger.warning(f"  ✘ {reason} — not retrying.")
            return False, reason
        except Exception as e:
            reason = str(e)
            logger.warning(
                f"  ✘ Attempt {attempt}/{MAX_RETRIES} failed for {to_email}: {reason}"
            )
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_WAIT_SEC)
            else:
                return False, reason

    return False, "Max retries exceeded"


# ── Main Email Sender ─────────────────────────────────────────────────────────
def run_email_sender() -> dict:
    """
    Main function to send application emails to all pending recruiters.

    Returns a summary dict: {"sent": int, "failed": int, "skipped": int}
    """
    # Ensure sent_logs.csv has headers
    init_csv(SENT_LOGS_CSV, SENT_LOGS_COLUMNS)

    # Load credentials
    gmail_email    = get_env_required("GMAIL_EMAIL")
    gmail_password = get_env_required("GMAIL_APP_PASSWORD")
    candidate      = get_candidate_info()

    # Validate resume early
    if not RESUME_PATH.exists():
        logger.error(
            f"❌ Resume file missing: {RESUME_PATH}\n"
            "   Place your PDF at resumes/resume.pdf and re-run."
        )
        return {"sent": 0, "failed": 0, "skipped": 0}

    pending = get_pending_jobs()
    if not pending:
        logger.info("No pending jobs found in jobs.csv. Nothing to send.")
        return {"sent": 0, "failed": 0, "skipped": 0}

    logger.info(f"Found {len(pending)} pending recruiter(s) — connecting to Gmail…")

    stats = {"sent": 0, "failed": 0, "skipped": 0}

    # ── Open a single SMTP connection for all emails ───────────────────────
    try:
        with smtplib.SMTP(GMAIL_HOST, GMAIL_PORT) as smtp:
            smtp.ehlo()
            smtp.starttls()    # Encrypt the connection
            smtp.ehlo()
            smtp.login(gmail_email, gmail_password)
            logger.info("Gmail SMTP connected successfully.")

            for idx, job in enumerate(pending, start=1):
                recruiter_email = job.get("recruiter_email", "").strip()
                recruiter_name  = job.get("recruiter_name",  "Unknown")
                keyword         = job.get("keyword",         "Developer")

                if not recruiter_email:
                    logger.warning(f"Row {idx}: no email — skipping.")
                    stats["skipped"] += 1
                    continue

                logger.info(
                    f"[{idx}/{len(pending)}] Emailing {recruiter_name} <{recruiter_email}>…"
                )

                subject = compose_subject(candidate, keyword)
                body    = compose_email_body(candidate, recruiter_name, keyword)

                success, reason = send_with_retry(
                    smtp, gmail_email, recruiter_email, subject, body
                )

                # ── Update tracking ────────────────────────────────────────
                if success:
                    update_job_status(recruiter_email, "sent")
                    stats["sent"] += 1
                    log_row = {
                        "recruiter_email": recruiter_email,
                        "recruiter_name":  recruiter_name,
                        "sent_time":       timestamp_now(),
                        "status":          "success",
                        "failure_reason":  "",
                    }
                else:
                    update_job_status(recruiter_email, "failed")
                    stats["failed"] += 1
                    log_row = {
                        "recruiter_email": recruiter_email,
                        "recruiter_name":  recruiter_name,
                        "sent_time":       timestamp_now(),
                        "status":          "failed",
                        "failure_reason":  reason,
                    }
                    log_error(f"Email to {recruiter_email}", Exception(reason))

                append_to_csv(SENT_LOGS_CSV, log_row, SENT_LOGS_COLUMNS)

                # ── Rate limiting ──────────────────────────────────────────
                if idx < len(pending):
                    logger.debug(f"Waiting {EMAIL_SEND_DELAY}s before next email…")
                    time.sleep(EMAIL_SEND_DELAY)

    except smtplib.SMTPAuthenticationError:
        logger.error(
            "Gmail authentication failed.\n"
            "  • Make sure GMAIL_APP_PASSWORD is correct.\n"
            "  • Enable 2-Step Verification: https://myaccount.google.com/security\n"
            "  • Generate App Password: https://myaccount.google.com/apppasswords"
        )
        return stats
    except Exception as e:
        log_error("SMTP connection", e)
        return stats

    # ── Summary ────────────────────────────────────────────────────────────
    summary = (
        f"📬 Email Summary\n"
        f"  Sent    : {stats['sent']}\n"
        f"  Failed  : {stats['failed']}\n"
        f"  Skipped : {stats['skipped']}"
    )
    logger.info(summary)

    # Optional Telegram summary
    send_telegram_notification(
        f"*LinkedIn Job Bot — Done*\n"
        f"✅ Sent: {stats['sent']}\n"
        f"❌ Failed: {stats['failed']}\n"
        f"⏭ Skipped: {stats['skipped']}"
    )

    return stats


# ── CLI Entry ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    run_email_sender()

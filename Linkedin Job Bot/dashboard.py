"""
dashboard.py — Streamlit Analytics Dashboard
=============================================
Provides a real-time view of the LinkedIn Job Bot pipeline:
  - Scraping stats (total leads, emails extracted)
  - Email delivery status (sent / failed / pending)
  - Timeline chart of activity
  - One-click pipeline controls (scrape / send / both)
  - Log viewer

Run with:
    streamlit run dashboard.py
  or:
    python main.py --dashboard
"""

import asyncio
import subprocess
import pandas as pd
import streamlit as st
from pathlib import Path
from datetime import datetime

# ── Page Config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="LinkedIn Job Bot Dashboard",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR       = Path(__file__).parent
JOBS_CSV       = BASE_DIR / "jobs.csv"
SENT_LOGS_CSV  = BASE_DIR / "sent_logs.csv"
ERROR_LOG      = BASE_DIR / "logs" / "error_logs.txt"
BOT_LOG        = BASE_DIR / "logs" / "bot.log"


# ── Data Loaders ──────────────────────────────────────────────────────────────
@st.cache_data(ttl=15)   # Re-read files every 15 seconds
def load_jobs() -> pd.DataFrame:
    if JOBS_CSV.exists():
        return pd.read_csv(JOBS_CSV)
    return pd.DataFrame(columns=[
        "recruiter_name","recruiter_email","linkedin_profile",
        "post_time","keyword","post_url","message_status"
    ])

@st.cache_data(ttl=15)
def load_sent_logs() -> pd.DataFrame:
    if SENT_LOGS_CSV.exists():
        return pd.read_csv(SENT_LOGS_CSV)
    return pd.DataFrame(columns=[
        "recruiter_email","recruiter_name","sent_time","status","failure_reason"
    ])

def load_log_text(path: Path, last_n: int = 100) -> str:
    if not path.exists():
        return "(no log file yet)"
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(lines[-last_n:])


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🤖 Job Bot")
    st.markdown("---")

    st.subheader("▶ Controls")
    col1, col2 = st.columns(2)

    if col1.button("🔍 Scrape", use_container_width=True):
        with st.spinner("Running LinkedIn scraper…"):
            result = subprocess.run(
                ["python", str(BASE_DIR / "main.py"), "--scrape"],
                capture_output=True, text=True
            )
        st.success("Scrape finished!")
        st.code(result.stdout[-1000:] or result.stderr[-500:])

    if col2.button("📧 Send", use_container_width=True):
        with st.spinner("Sending emails…"):
            result = subprocess.run(
                ["python", str(BASE_DIR / "main.py"), "--send"],
                capture_output=True, text=True
            )
        st.success("Email run finished!")
        st.code(result.stdout[-1000:] or result.stderr[-500:])

    if st.button("🚀 Full Pipeline", use_container_width=True):
        with st.spinner("Running full pipeline… (this may take a while)"):
            result = subprocess.run(
                ["python", str(BASE_DIR / "main.py")],
                capture_output=True, text=True
            )
        st.success("Pipeline complete!")

    st.markdown("---")
    st.caption(f"Last refresh: {datetime.now().strftime('%H:%M:%S')}")
    if st.button("🔄 Refresh Data"):
        st.cache_data.clear()
        st.rerun()


# ── Main Area ─────────────────────────────────────────────────────────────────
st.title("📊 LinkedIn Job Bot — Dashboard")

jobs     = load_jobs()
sent_log = load_sent_logs()

# ── KPI Cards ─────────────────────────────────────────────────────────────────
k1, k2, k3, k4, k5 = st.columns(5)
total    = len(jobs)
pending  = (jobs["message_status"] == "pending").sum() if total else 0
sent     = (jobs["message_status"] == "sent").sum()    if total else 0
failed   = (jobs["message_status"] == "failed").sum()  if total else 0
keywords = jobs["keyword"].nunique() if total else 0

k1.metric("🗂 Total Leads",   total)
k2.metric("⏳ Pending",        pending)
k3.metric("✅ Emails Sent",    sent)
k4.metric("❌ Failed",         failed)
k5.metric("🔑 Keywords Used",  keywords)

st.markdown("---")

# ── Two column layout ─────────────────────────────────────────────────────────
left, right = st.columns([3, 2])

with left:
    st.subheader("📋 Jobs CSV")
    if jobs.empty:
        st.info("No data yet. Run the scraper first.")
    else:
        # Colour-code message_status column
        def colour_status(val):
            colours = {"sent": "background-color:#d4edda", "failed": "background-color:#f8d7da", "pending": ""}
            return colours.get(val, "")

        styled = jobs.style.applymap(colour_status, subset=["message_status"])
        st.dataframe(styled, use_container_width=True, height=350)

        # Download button
        st.download_button(
            "⬇ Download jobs.csv",
            jobs.to_csv(index=False).encode(),
            "jobs.csv",
            "text/csv",
        )

with right:
    st.subheader("📬 Email Status Breakdown")
    if jobs.empty:
        st.info("No data yet.")
    else:
        status_counts = jobs["message_status"].value_counts().reset_index()
        status_counts.columns = ["Status", "Count"]
        st.bar_chart(status_counts.set_index("Status"))

    st.subheader("🔑 Leads per Keyword")
    if not jobs.empty:
        kw_counts = jobs["keyword"].value_counts().reset_index()
        kw_counts.columns = ["Keyword", "Count"]
        st.bar_chart(kw_counts.set_index("Keyword"))

st.markdown("---")

# ── Sent Logs ─────────────────────────────────────────────────────────────────
st.subheader("📤 Sent Email Logs")
if sent_log.empty:
    st.info("No emails sent yet.")
else:
    st.dataframe(sent_log, use_container_width=True, height=200)
    st.download_button(
        "⬇ Download sent_logs.csv",
        sent_log.to_csv(index=False).encode(),
        "sent_logs.csv",
        "text/csv",
    )

st.markdown("---")

# ── Log Viewer ────────────────────────────────────────────────────────────────
log_tab1, log_tab2 = st.tabs(["🪵 Bot Log (last 100 lines)", "⚠ Error Log"])
with log_tab1:
    st.code(load_log_text(BOT_LOG, 100), language="bash")
with log_tab2:
    err_text = load_log_text(ERROR_LOG, 50)
    if err_text == "(no log file yet)":
        st.success("No errors logged. 🎉")
    else:
        st.code(err_text, language="bash")

# 🤖 LinkedIn Job Bot

An automated LinkedIn job discovery and Gmail application workflow built with Python and Playwright.

> ⚠️ **Disclaimer:** This project was built for educational and internship assignment purposes only. Automating LinkedIn may violate their [User Agreement](https://www.linkedin.com/legal/user-agreement). Use responsibly and only on your own account.

---

## 📸 Demo

**Scraping recruiter emails from LinkedIn posts:**
```
LinkedInScraper — Found 12 post cards…
  ✔ Nitesh Singh — nitesh.singh@mrtechnosoft.com
  ✔ Veeresh Arra — veeresh@interpro-inc.com
  ✔ Rinku Thakkar — rinku@huptechhrsolutions.com
  ...
LinkedInScraper — 'Java Developer Contract' → collected 30 new records.
```

**Automatically sending application emails:**
```
GmailSender — Gmail SMTP connected successfully.
GmailSender — [1/30] Emailing Nitesh Singh
GmailSender —   ✔ Sent to nitesh.singh@mrtechnosoft.com (attempt 1)
GmailSender — [2/30] Emailing Veeresh Arra
GmailSender —   ✔ Sent to veeresh@interpro-inc.com (attempt 1)
```

---

## ✨ What It Does

1. **Logs into LinkedIn** automatically using Playwright
2. **Searches LinkedIn Posts** for recruiter posts matching your keywords
3. **Extracts recruiter emails** from post content using regex
4. **Sends professional application emails** via Gmail SMTP with resume attached
5. **Tracks everything** in CSV files with full logging

---

## 🛠 Tech Stack

| Tool | Purpose |
|---|---|
| Python 3.11+ | Core language |
| Playwright (async) | Browser automation |
| smtplib | Gmail SMTP email sending |
| pandas | CSV data management |
| python-dotenv | Credential management |
| Streamlit | Analytics dashboard |
| asyncio | Async scraping |

---

## 📁 Project Structure

```
linkedin_job_bot/
├── main.py                 ← Entry point — run this
├── linkedin_scraper.py     ← Playwright LinkedIn automation
├── gmail_sender.py         ← Gmail SMTP email sender
├── utils.py                ← Shared helpers
├── dashboard.py            ← Streamlit dashboard (bonus)
├── requirements.txt        ← Python dependencies
├── .env.example            ← Environment variable template
└── README.md
```

---

## 🚀 Setup & Installation

### 1. Clone the repo

```bash
git clone https://github.com/yourusername/linkedin-job-bot.git
cd linkedin-job-bot
```

### 2. Create virtual environment

```bash
python -m venv venv
source venv/bin/activate        # Mac/Linux
venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
# LinkedIn
LINKEDIN_EMAIL=your@email.com
LINKEDIN_PASSWORD=your_password

# Gmail (use App Password, NOT your regular password)
GMAIL_EMAIL=your@gmail.com
GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx

# Your profile
CANDIDATE_NAME=Your Name
PHONE=+91-XXXXXXXXXX
EMAIL=your@gmail.com
SKILLS=Java, Spring Boot, Microservices, Docker
YEARS_OF_EXPERIENCE=3

# Search keywords (comma separated)
SEARCH_KEYWORDS=Java Developer Contract,Spring Boot Contract

# Settings
HEADLESS_MODE=false
EMAIL_SEND_DELAY=30
MAX_POSTS_PER_KEYWORD=50
```

### 5. Add your resume

```
resumes/resume.pdf
```

---

## 📧 Gmail App Password Setup

The bot uses Gmail App Password — NOT your regular Gmail password.

1. Enable **2-Step Verification** at [myaccount.google.com/security](https://myaccount.google.com/security)
2. Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
3. Generate a password for **Mail**
4. Paste the 16-character code as `GMAIL_APP_PASSWORD` in `.env`

---

## ▶️ How to Run

```bash
# Full pipeline (scrape + send emails)
python main.py

# Scrape LinkedIn only
python main.py --scrape

# Send emails only (from existing jobs.csv)
python main.py --send

# Check current stats
python main.py --status

# Launch Streamlit dashboard
streamlit run dashboard.py
```

---

## 📊 Output Files

| File | Contents |
|---|---|
| `jobs.csv` | All scraped recruiter leads |
| `sent_logs.csv` | Email send history |
| `logs/bot.log` | Full activity log |
| `logs/error_logs.txt` | Errors only |

---

## 🌟 Features

- ✅ Session reuse (no repeated LinkedIn logins)
- ✅ Human-like scrolling and random delays
- ✅ Regex email extraction from post text
- ✅ Duplicate prevention
- ✅ Retry logic (3 attempts per email)
- ✅ Rate limiting between emails
- ✅ Streamlit dashboard with charts
- ✅ Optional Telegram notifications

---

## ⚙️ How It Works

```
START
  │
  ├── 1. Validate .env + resume
  ├── 2. Open Chromium → Login to LinkedIn
  ├── 3. Search Posts for each keyword (last 24h)
  ├── 4. Scroll + extract recruiter emails → jobs.csv
  ├── 5. Connect Gmail SMTP
  ├── 6. Send resume to each recruiter → sent_logs.csv
  └── 7. Print summary report
```

---

## 🔧 Troubleshooting

| Problem | Fix |
|---|---|
| LinkedIn shows verification screen | Complete it manually in the browser window, press Enter in terminal |
| Gmail auth fails | Check App Password is correct (16 chars) and 2FA is enabled |
| 0 post cards found | Run `debug_selectors.py` to find updated LinkedIn selectors |
| Resume not found | Place PDF at `resumes/resume.pdf` |
| Session expired | Delete `logs/linkedin_session.json` and re-run |

---

## 📜 License

MIT License — free for educational use.

---

*Built with Python • Playwright • Gmail SMTP*

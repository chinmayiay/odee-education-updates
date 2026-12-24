# 🎓 ODEE Education Updates Automation System

A **100% free, beginner-friendly Python automation system** that monitors official Indian school board websites and sends instant, factual, duplicate-free Telegram alerts (plus optional Gmail alerts) whenever new student-relevant notifications are published.

## Boards & Official Sources Monitored

| Board | Official Websites Monitored |
| --- | --- |
| **Karnataka State Board** | [KSEAB](https://kseab.karnataka.gov.in/en) (Home, SSLC, II PUC), [PUE](https://pue.karnataka.gov.in/en) (Home, Exam Time Tables), [DSERT](https://dsert.karnataka.gov.in/en) (Home, Circulars) |
| **CBSE Board** | [CBSE Examination Circulars](https://www.cbse.gov.in/cbsenew/examination_circular.html), [CBSE Academic Circulars](https://cbseacademic.nic.in/circulars.html) |
| **ICSE / ISC (CISCE)** | [CISCE Circulars](https://cisce.org/circulars/), [CISCE Notifications Archive](https://cisce.org/notifications-archive/), [CISCE Official RSS Feed](https://cisce.org/feed/) |

> **Note on `cisce.ac.in`:** During live testing, `cisce.ac.in` did not resolve via DNS. CISCE's active official domain is **`https://cisce.org/`**, which is monitored directly (HTML + RSS feed).
>
> **Zero third-party news websites:** All alerts link strictly to official government/board portals or PDFs.

---

## Features & Accuracy Guarantees

- **FREE stack only:** Python, `requests`, `BeautifulSoup`, `feedparser`, `PyMuPDF`, `Streamlit`, `Plotly`, GitHub Actions, Telegram Bot API, and optional Gmail SMTP.
- **No paid AI APIs & no hallucinations:** Summaries are extracted rule-based directly from the official PDF text. If a PDF is scanned/image-only or cannot be read, the alert still reports the official title + link and clearly states *"Content not yet verified."*
- **Smart duplicate detection:** Tracks canonical URLs, normalized titles, and **SHA-256 PDF content hashes** in `database/seen_updates.json`. An old notice with a changing label like *"21 hours ago"* is **never** re-sent unless the actual PDF content changes.
- **Strict class classification:** Never tags an update as "Class 10" unless the title or verified PDF text explicitly supports it. Multi-class notices include all relevant classes.
- **Student relevance filter:** Automatically skips administrative noise (tenders, A4 paper quotations, vehicle hiring, staff promotions, legal consultant notices).
- **Publication vs. Detection date:** Always shown separately. If no publication date is published, displays *"Publication date not available."*
- **ODEE-branded Dashboard:** Clean Streamlit app (`#0B3B82` deep blue, `#00C2D1` cyan, white background) with KPIs, charts, search, and filters.

---

## Project Structure

```text
odee_education_updates/
├── app.py                              # Streamlit dashboard
├── main.py                             # Main automation runner (CLI)
├── config.py                           # Official URLs, settings & branding
├── scraper/
│   ├── base.py                         # HTTP retries, SSL handling, URL & date helpers
│   ├── karnataka.py                    # KSEAB, PUE, DSERT scraper
│   ├── cbse.py                         # CBSE Exam & Academic circulars scraper
│   └── cisce.py                        # CISCE HTML + RSS feed scraper
├── notifications/
│   ├── telegram.py                     # Telegram Bot API formatter & sender
│   └── email.py                        # Optional Gmail SMTP digest sender
├── database/
│   ├── db.py                           # JSON DB & duplicate/content-change detector
│   └── seen_updates.json               # Tracked notification history
├── utils/
│   ├── pdf_reader.py                   # PyMuPDF text & hash extractor
│   ├── classifier.py                   # Relevance filter, class & category detector
│   ├── summarizer.py                   # Rule-based factual summarizer
│   └── logger.py                       # IST logging (never prints secrets)
├── logs/                               # Daily log files (local only)
├── .github/workflows/daily_updates.yml # Scheduled runs (9 AM & 4 PM IST)
├── requirements.txt
├── .env.example
└── README.md
```

---

## Step-by-Step Beginner Setup Guide

### Step 1: Run It Locally on Your MacBook

1. Open **Terminal** on your MacBook.
2. Go to the project folder:
   ```bash
   cd /Users/chinmayiay/.gemini/antigravity/scratch/odee_education_updates
   ```
3. Create and activate a Python virtual environment (if `.venv` isn't already created):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
4. Install the free dependencies:
   ```bash
   pip install -r requirements.txt
   ```
5. Test scraping live official websites in preview mode (no alerts sent, database untouched):
   ```bash
   python main.py --dry-run
   ```

---

### Step 2: Create a Telegram Bot (Free, ~2 Minutes)

1. Open Telegram and search for **`@BotFather`** (verified blue checkmark).
2. Send `/newbot`.
3. Give your bot a **display name**, e.g. `ODEE Education Alerts`.
4. Give your bot a **username** ending in `bot`, e.g. `odee_education_alerts_bot`.
5. BotFather will reply with your **Bot Token** (looks like `7123456789:AAH...`). **Keep this secret!**

#### Find Your Telegram Chat ID
1. Open your newly created bot in Telegram and click **Start** (or send `Hello`).
2. Open this URL in your browser (replace `YOUR_BOT_TOKEN` with your real token):
   ```text
   https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates
   ```
3. Look for `"chat":{"id":123456789,...}` — that number is your **`TELEGRAM_CHAT_ID`**.
   - *(Tip: If sending to a Telegram Group/Channel, add your bot to the group/channel, send a message there, and check `getUpdates` — group/channel IDs usually start with `-100`.)*

---

### Step 3: Configure Environment Variables (`.env`)

1. Copy the example file:
   ```bash
   cp .env.example .env
   ```
2. Open `.env` in any text editor and fill in your values:
   ```env
   TELEGRAM_BOT_TOKEN=your_real_bot_token
   TELEGRAM_CHAT_ID=your_real_chat_id

   # Optional Gmail Alerts (leave blank if you don't want emails)
   EMAIL_ADDRESS=
   EMAIL_APP_PASSWORD=
   RECIPIENT_EMAIL=
   ```
   > **Important:** `.env` is listed in `.gitignore`, so your secrets will **never** be uploaded to GitHub.

#### Optional: How to Get a Gmail App Password
1. Go to your Google Account → **Security**.
2. Turn on **2-Step Verification** (required by Google).
3. Search for **App passwords** in Google Account settings.
4. Create a new app password named `ODEE Alerts` and copy the 16-character password into `EMAIL_APP_PASSWORD`. *(Do NOT use your normal Gmail password.)*

---

### Step 4: Test Notifications

Make sure `.venv` is active, then run:

```bash
# Test Telegram connection
python main.py --test-telegram

# Test optional Gmail connection (only if configured)
python main.py --test-email

# Preview live scraped alerts without sending/saving
python main.py --dry-run

# First-time baseline seed (saves current notices WITHOUT spamming old ones)
python main.py --seed

# Normal check (sends alerts ONLY for newly published updates)
python main.py
```

---

### Step 5: Upload the Project to GitHub

1. Create a free account at [github.com](https://github.com) if you don't have one.
2. Click **+** → **New repository**.
   - Name: `odee-education-updates`
   - Visibility: **Private** (recommended, though Public also gets unlimited free GitHub Actions minutes).
   - Do **not** initialize with README (we already have one).
3. Run these commands inside the project folder:
   ```bash
   git init
   git add .
   git status   # Confirm ".env" is NOT listed!
   git commit -m "Initial ODEE Education Updates Automation System"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/odee-education-updates.git
   git push -u origin main
   ```

---

### Step 6: Configure GitHub Secrets

1. On GitHub, open your repository → **Settings** → **Secrets and variables** → **Actions**.
2. Click **New repository secret** and add:
   - `TELEGRAM_BOT_TOKEN` — your BotFather token
   - `TELEGRAM_CHAT_ID` — your chat/channel ID
3. *(Optional, for Email)* also add:
   - `EMAIL_ADDRESS` — sender Gmail address
   - `EMAIL_APP_PASSWORD` — 16-character Gmail App Password
   - `RECIPIENT_EMAIL` — email address that should receive digests

---

### Step 7: Activate Automatic Scheduling (GitHub Actions)

The workflow file [`.github/workflows/daily_updates.yml`](.github/workflows/daily_updates.yml) is already configured for:
- **Morning check:** 9:00 AM IST (`cron: '30 3 * * *'` UTC)
- **Evening check:** 4:00 PM IST (`cron: '30 10 * * *'` UTC)
- **Manual run:** Click the **Actions** tab → **ODEE Daily Education Updates** → **Run workflow**.

1. Go to your repo's **Actions** tab and click **"I understand my workflows, go ahead and enable them"** if prompted.
2. Click **Run workflow** once with `dry_run = true` to verify everything works in the cloud!
3. Afterward, it runs automatically twice every day and commits updated `database/seen_updates.json` back to the repo so duplicates are never re-sent.

> **Important Limitation — GitHub Actions Scheduling Delays:**
> Free GitHub Actions scheduled (`cron`) runs are **not exact to the second**. During busy UTC hours, runs can start **5 to 30+ minutes late** (or occasionally be delayed further). This is normal on GitHub's free tier and will not miss notifications, because every update stays on the official board pages until detected.

---

### Step 8: Access the Streamlit Dashboard

Run locally anytime on your MacBook:

```bash
cd /Users/chinmayiay/.gemini/antigravity/scratch/odee_education_updates
source .venv/bin/activate
streamlit run app.py
```

Your browser will open automatically at **`http://localhost:8501`**.

*(Tip: To get the latest cloud-detected updates from GitHub, run `git pull` before opening the dashboard. You can also host this dashboard for free on [Streamlit Community Cloud](https://share.streamlit.io/) by connecting your GitHub repo!)*

---

## Troubleshooting

- **Karnataka SSL warnings:** Karnataka `.gov.in` portals sometimes omit an intermediate SSL certificate in default Python bundles. The scraper logs a clear warning and safely retries only those specific `.gov.in` domains.
- **"Content not yet verified" badge:** Some government PDFs are scanned images without selectable text. ODEE still sends the official title and link immediately without inventing a summary.
- **No Telegram message received:** Ensure you clicked **Start** in your bot chat first, double-check `TELEGRAM_CHAT_ID`, and run `python main.py --test-telegram`.
- **Logs:** Daily run logs are saved in `logs/odee_YYYY-MM-DD.log` locally and uploaded as 14-day artifacts on GitHub Actions.


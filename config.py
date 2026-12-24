"""Central configuration for the ODEE Education Updates Automation System."""

from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Load .env locally if present (GitHub Actions injects env vars directly)
load_dotenv(BASE_DIR / ".env")

DATABASE_DIR = BASE_DIR / "database"
DB_FILE = DATABASE_DIR / "seen_updates.json"
LOGS_DIR = BASE_DIR / "logs"

# Ensure directories exist
DATABASE_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# HTTP / Scraping settings
# ---------------------------------------------------------------------------
REQUEST_TIMEOUT = 25  # seconds
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2.5
POLITE_DELAY_SECONDS = 1.5  # Delay between requests to avoid overloading gov sites
MAX_PDF_BYTES = 12 * 1024 * 1024  # 12 MB safety cap for PDF downloads
MAX_ITEMS_PER_SOURCE = 25  # Inspect the newest N entries per official listing page

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
}

# ---------------------------------------------------------------------------
# Official Board Sources (Official Government / Board Websites Only)
# ---------------------------------------------------------------------------
OFFICIAL_SOURCES = {
    "karnataka": {
        "board_short": "Karnataka",
        "board_full": "Karnataka State Board (KSEAB / PUE / DSERT)",
        "pages": [
            {
                "name": "KSEAB Home (Latest News & Circulars)",
                "url": "https://kseab.karnataka.gov.in/en",
                "type": "karnataka_news_cards",
                "sub_board": "KSEAB",
                "allow_insecure_ssl_fallback": True,
            },
            {
                "name": "KSEAB SSLC Portal",
                "url": "https://kseab.karnataka.gov.in/34/sslc/en",
                "type": "karnataka_table_links",
                "sub_board": "KSEAB (SSLC)",
                "allow_insecure_ssl_fallback": True,
            },
            {
                "name": "KSEAB II PUC Portal",
                "url": "https://kseab.karnataka.gov.in/35/ii-puc/en",
                "type": "karnataka_table_links",
                "sub_board": "KSEAB (2nd PUC)",
                "allow_insecure_ssl_fallback": True,
            },
            {
                "name": "PUE Exam Time Tables",
                "url": "https://pue.karnataka.gov.in/183/exam-time-table/en",
                "type": "karnataka_table_links",
                "sub_board": "PUE",
                "allow_insecure_ssl_fallback": True,
            },
            {
                "name": "PUE Home (Latest Updates)",
                "url": "https://pue.karnataka.gov.in/en",
                "type": "karnataka_news_cards",
                "sub_board": "PUE",
                "allow_insecure_ssl_fallback": True,
            },
            {
                "name": "DSERT Home (Latest News)",
                "url": "https://dsert.karnataka.gov.in/en",
                "type": "karnataka_news_cards",
                "sub_board": "DSERT",
                "allow_insecure_ssl_fallback": True,
            },
            {
                "name": "DSERT Circulars",
                "url": "https://dsert.karnataka.gov.in/77/circulars/en",
                "type": "karnataka_table_links",
                "sub_board": "DSERT",
                "allow_insecure_ssl_fallback": True,
            },
        ],
    },
    "cbse": {
        "board_short": "CBSE",
        "board_full": "Central Board of Secondary Education (CBSE)",
        "pages": [
            {
                "name": "CBSE Examination Circulars",
                "url": "https://www.cbse.gov.in/cbsenew/examination_circular.html",
                "type": "cbse_exam_table",
                "sub_board": "CBSE Exam",
                "allow_insecure_ssl_fallback": False,
            },
            {
                "name": "CBSE Academic Circulars",
                "url": "https://cbseacademic.nic.in/circulars.html",
                "type": "cbse_academic_table",
                "sub_board": "CBSE Academic",
                "allow_insecure_ssl_fallback": False,
            },
        ],
    },
    "cisce": {
        "board_short": "ICSE / ISC",
        "board_full": "Council for the Indian School Certificate Examinations (CISCE)",
        # Note: cisce.ac.in currently does not resolve via DNS (verified Dec 2026);
        # cisce.org is the active official CISCE portal.
        "pages": [
            {
                "name": "CISCE Circulars",
                "url": "https://cisce.org/circulars/",
                "type": "cisce_html",
                "sub_board": "CISCE",
                "allow_insecure_ssl_fallback": False,
            },
            {
                "name": "CISCE Notifications Archive",
                "url": "https://cisce.org/notifications-archive/",
                "type": "cisce_html",
                "sub_board": "CISCE",
                "allow_insecure_ssl_fallback": False,
            },
            {
                "name": "CISCE Official RSS Feed",
                "url": "https://cisce.org/feed/",
                "type": "cisce_rss",
                "sub_board": "CISCE RSS",
                "allow_insecure_ssl_fallback": False,
            },
        ],
    },
}

# ---------------------------------------------------------------------------
# Notification & Runtime Settings (from environment variables / GitHub Secrets)
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS", "").strip()
EMAIL_APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD", "").strip()
RECIPIENT_EMAIL = os.getenv("RECIPIENT_EMAIL", "").strip()

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))

MAX_ALERTS_PER_RUN = int(os.getenv("MAX_ALERTS_PER_RUN", "15"))
MAX_PDF_EXTRACTIONS_PER_RUN = int(os.getenv("MAX_PDF_EXTRACTIONS_PER_RUN", "15"))
SEND_EMPTY_DAILY_SUMMARY = os.getenv("SEND_EMPTY_DAILY_SUMMARY", "false").lower() == "true"

# ---------------------------------------------------------------------------
# ODEE Branding (used in Streamlit dashboard)
# ---------------------------------------------------------------------------
BRAND_PRIMARY = "#0B3B82"   # Deep Blue
BRAND_ACCENT = "#00C2D1"    # Cyan
BRAND_BG = "#FFFFFF"        # White
BRAND_SURFACE = "#F4F7FB"   # Soft blue-gray card background
BRAND_TEXT = "#14213D"      # Dark slate text


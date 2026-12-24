"""Shared HTTP fetcher, retry logic, URL normalization, and date helpers."""

import re
import time
import warnings
from datetime import datetime
from typing import Optional, Tuple
from urllib.parse import urljoin, urlparse, urlunparse, quote

import certifi
import requests
from urllib3.exceptions import InsecureRequestWarning

from config import (
    DEFAULT_HEADERS,
    POLITE_DELAY_SECONDS,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
    RETRY_BACKOFF_SECONDS,
)
from utils.logger import get_logger

logger = get_logger("scraper.base")


def normalize_url(href: str, base_url: str = "") -> str:
    """Resolve relative URLs, strip fragments like #new_tab, and safely encode spaces."""
    if not href:
        return ""
    raw = href.strip()
    if raw.lower().startswith(("javascript:", "mailto:", "tel:", "#")):
        return ""
    full = urljoin(base_url, raw) if base_url else raw
    parsed = urlparse(full)
    # Strip fragment (e.g., #new_tab on CISCE links)
    path = quote(parsed.path, safe="/%:@!$&'()*+,;=-._~")
    clean = urlunparse((parsed.scheme, parsed.netloc.lower(), path, parsed.params, parsed.query, ""))
    return clean


def clean_text(text: str) -> str:
    """Collapse whitespace and remove stray non-breaking spaces."""
    if not text:
        return ""
    text = text.replace("\xa0", " ").replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_pdf_url(url: str) -> bool:
    """Return True if URL appears to point to a PDF file."""
    return urlparse(url).path.lower().endswith(".pdf")


def parse_explicit_date(text: str) -> Optional[str]:
    """
    Extract an explicit date from text (e.g., '10/12/2026', '02-12-2026',
    'dated 17-12-2026', '17 December 2026', 'Dec 17, 2026') and return YYYY-MM-DD.
    Returns None if no valid date is found. Never invents dates.
    """
    if not text:
        return None

    # 1. DD/MM/YYYY or DD-MM-YYYY or DD.MM.YYYY
    for m in re.finditer(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b", text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            dt = datetime(y, mo, d)
            if 2020 <= dt.year <= 2030:
                return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # 2. YYYY-MM-DD
    for m in re.finditer(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            dt = datetime(y, mo, d)
            if 2020 <= dt.year <= 2030:
                return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # 3. DD Month YYYY (e.g., 17 December 2026, 6th Nov 2026)
    months = (
        "january|february|march|april|may|june|july|august|september|october|november|december|"
        "jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
    )
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({months}),?\s+(20\d{{2}})\b", text, re.I)
    if m:
        d, mo_str, y = m.group(1), m.group(2), m.group(3)
        for fmt in ("%d %B %Y", "%d %b %Y"):
            try:
                norm_mo = "Sep" if mo_str.lower() == "sept" else mo_str
                return datetime.strptime(f"{d} {norm_mo} {y}", fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue

    # 4. Month DD, YYYY
    m = re.search(rf"\b({months})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})\b", text, re.I)
    if m:
        mo_str, d, y = m.group(1), m.group(2), m.group(3)
        for fmt in ("%B %d %Y", "%b %d %Y"):
            try:
                norm_mo = "Sep" if mo_str.lower() == "sept" else mo_str
                return datetime.strptime(f"{norm_mo} {d} {y}", fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue

    # 5. Compact DDMMYYYY in filenames (e.g., _10122026.pdf or _06112026.pdf)
    for m in re.finditer(r"(?:^|[_\-\s])(\d{2})(\d{2})(20\d{2})(?:[_\-\s.]|$)", text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            dt = datetime(y, mo, d)
            if 2020 <= dt.year <= 2030:
                return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    return None


def create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    return session


def fetch_url(
    session: requests.Session,
    url: str,
    allow_insecure_ssl_fallback: bool = False,
    polite_delay: bool = True,
) -> Tuple[Optional[requests.Response], Optional[str]]:
    """
    Fetch a URL with retries, polite delay, and safe SSL handling.
    Returns (response, error_message).
    """
    if polite_delay and POLITE_DELAY_SECONDS > 0:
        time.sleep(POLITE_DELAY_SECONDS)

    last_error = None
    verify_mode = certifi.where()

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = session.get(url, timeout=REQUEST_TIMEOUT, verify=verify_mode)
            resp.raise_for_status()
            return resp, None
        except requests.exceptions.SSLError as exc:
            last_error = f"SSL error: {exc}"
            if allow_insecure_ssl_fallback and verify_mode is not False:
                logger.warning(
                    "SSL chain verification failed for %s (%s). "
                    "Retrying with verify=False fallback for this government domain.",
                    url,
                    type(exc).__name__,
                )
                verify_mode = False
                warnings.simplefilter("ignore", InsecureRequestWarning)
                continue
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, MAX_RETRIES, url, last_error)
        except requests.exceptions.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            last_error = f"HTTP {status}: {exc}"
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, MAX_RETRIES, url, last_error)
            if status in (403, 404, 410):
                break
        except requests.exceptions.RequestException as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, MAX_RETRIES, url, last_error)

        if attempt < MAX_RETRIES:
            sleep_for = RETRY_BACKOFF_SECONDS * attempt
            time.sleep(sleep_for)

    return None, last_error or "Unknown fetch error"


def make_raw_item(
    board: str,
    board_full: str,
    sub_board: str,
    source_name: str,
    source_page_url: str,
    title: str,
    url: str,
    pdf_url: str = "",
    published_date: Optional[str] = None,
    circular_no: str = "",
) -> dict:
    """Create a standardized raw notification dictionary."""
    clean_url = normalize_url(url, source_page_url)
    clean_pdf = normalize_url(pdf_url, source_page_url) if pdf_url else (clean_url if is_pdf_url(clean_url) else "")
    return {
        "board": board,
        "board_full": board_full,
        "sub_board": sub_board,
        "source_name": source_name,
        "source_page_url": source_page_url,
        "title": clean_text(title),
        "url": clean_url,
        "pdf_url": clean_pdf,
        "published_date": published_date if published_date else "",
        "circular_no": clean_text(circular_no),
    }


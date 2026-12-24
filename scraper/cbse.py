"""Scraper for CBSE official portals (cbse.gov.in & cbseacademic.nic.in)."""

from typing import Dict, List, Tuple
from urllib.parse import unquote

from bs4 import BeautifulSoup

from config import OFFICIAL_SOURCES, MAX_ITEMS_PER_SOURCE
from scraper.base import (
    clean_text,
    fetch_url,
    is_pdf_url,
    make_raw_item,
    normalize_url,
    parse_explicit_date,
)
from utils.logger import get_logger

logger = get_logger("scraper.cbse")


def _parse_cbse_exam_table(soup: BeautifulSoup, page_cfg: dict, cfg: dict) -> List[dict]:
    """
    Parse https://www.cbse.gov.in/cbsenew/examination_circular.html
    Columns: DATE | CIRCULAR | ENGLISH | HINDI | FILE TYPE | FILE SIZE
    """
    items: List[dict] = []
    page_url = page_cfg["url"]

    for row in soup.find_all("tr"):
        cols = row.find_all("td")
        if len(cols) < 3:
            continue

        date_text = clean_text(cols[0].get_text(" ", strip=True))
        title_text = clean_text(cols[1].get_text(" ", strip=True))
        if not title_text or title_text.upper() == "CIRCULAR":
            continue

        # Prefer English PDF link (column 2), fall back to any PDF in the row
        pdf_url = ""
        eng_anchor = cols[2].find("a", href=True)
        if eng_anchor:
            pdf_url = normalize_url(eng_anchor["href"], page_url)
        if not pdf_url:
            for a in row.find_all("a", href=True):
                candidate = normalize_url(a["href"], page_url)
                if candidate:
                    pdf_url = candidate
                    break
        if not pdf_url:
            continue

        pub_date = parse_explicit_date(date_text) or parse_explicit_date(unquote(pdf_url))

        items.append(
            make_raw_item(
                board=cfg["board_short"],
                board_full=cfg["board_full"],
                sub_board=page_cfg["sub_board"],
                source_name=page_cfg["name"],
                source_page_url=page_url,
                title=title_text,
                url=pdf_url,
                pdf_url=pdf_url if is_pdf_url(pdf_url) else "",
                published_date=pub_date,
            )
        )
        if len(items) >= MAX_ITEMS_PER_SOURCE:
            break

    return items


def _parse_cbse_academic_table(soup: BeautifulSoup, page_cfg: dict, cfg: dict) -> List[dict]:
    """
    Parse https://cbseacademic.nic.in/circulars.html
    Columns: Circular No. | Month | Subject (with PDF link)
    """
    items: List[dict] = []
    page_url = page_cfg["url"]
    seen = set()

    for row in soup.find_all("tr"):
        link = row.find("a", href=True)
        if not link:
            continue
        href = normalize_url(link["href"], page_url)
        if not href or not is_pdf_url(href) or href in seen:
            continue

        cols = row.find_all("td")
        if len(cols) < 3:
            continue

        # Circular No. column often repeats bilingual text; deduplicate
        circ_no_raw = clean_text(cols[0].get_text(" ", strip=True))
        circ_no_parts = circ_no_raw.split()
        circ_no = circ_no_parts[0] if circ_no_parts else circ_no_raw

        month_raw = clean_text(cols[1].get_text(" ", strip=True))
        month_name = month_raw.split()[0] if month_raw else ""

        title = clean_text(link.get_text(" ", strip=True))
        if len(title) < 6:
            title = clean_text(cols[-1].get_text(" ", strip=True))
        if not title or len(title) < 6:
            continue

        seen.add(href)

        # Look for an explicit full date in the title; don't fabricate day 01 from month alone
        pub_date = parse_explicit_date(title) or parse_explicit_date(unquote(href))
        if not pub_date and month_name:
            # Extract year from circular no (e.g. Acad-87/2026)
            year_match = [p for p in circ_no.replace("/", " ").split() if p.isdigit() and len(p) == 4]
            year_str = year_match[-1] if year_match else ""
            if year_str:
                pub_date = f"{month_name} {year_str}"

        full_title = f"{title} ({circ_no})" if circ_no and circ_no.startswith("Acad-") else title

        items.append(
            make_raw_item(
                board=cfg["board_short"],
                board_full=cfg["board_full"],
                sub_board=page_cfg["sub_board"],
                source_name=page_cfg["name"],
                source_page_url=page_url,
                title=full_title,
                url=href,
                pdf_url=href,
                published_date=pub_date,
                circular_no=circ_no,
            )
        )
        if len(items) >= MAX_ITEMS_PER_SOURCE:
            break

    return items


def scrape_cbse(session) -> Tuple[List[dict], List[Dict]]:
    """Scrape all configured CBSE official portals."""
    cfg = OFFICIAL_SOURCES["cbse"]
    all_items: List[dict] = []
    statuses: List[Dict] = []

    for page_cfg in cfg["pages"]:
        url = page_cfg["url"]
        name = page_cfg["name"]
        logger.info("Checking %s (%s)", name, url)

        resp, err = fetch_url(
            session,
            url,
            allow_insecure_ssl_fallback=page_cfg.get("allow_insecure_ssl_fallback", False),
        )
        if err or resp is None:
            logger.error("FAILED %s: %s", name, err)
            statuses.append({"name": name, "url": url, "board": cfg["board_short"], "ok": False, "items_found": 0, "error": err})
            continue

        try:
            soup = BeautifulSoup(resp.content, "html.parser")
            if page_cfg["type"] == "cbse_exam_table":
                items = _parse_cbse_exam_table(soup, page_cfg, cfg)
            else:
                items = _parse_cbse_academic_table(soup, page_cfg, cfg)

            logger.info("OK %s: extracted %d items", name, len(items))
            all_items.extend(items)
            statuses.append({"name": name, "url": url, "board": cfg["board_short"], "ok": True, "items_found": len(items), "error": ""})
        except Exception as exc:
            err_msg = f"Parse error: {type(exc).__name__}: {exc}"
            logger.error("FAILED parsing %s: %s", name, err_msg)
            statuses.append({"name": name, "url": url, "board": cfg["board_short"], "ok": False, "items_found": 0, "error": err_msg})

    return all_items, statuses


"""Scraper for Karnataka State Board official portals (KSEAB, PUE, DSERT)."""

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

logger = get_logger("scraper.karnataka")


def _extract_title_from_news_item(anchor) -> str:
    """Extract clean title from Karnataka CeG CMS `.news-item` anchor without badges."""
    pcontent = anchor.select_one(".pcontent")
    if pcontent:
        return clean_text(pcontent.get_text(" ", strip=True))
    # Fallback: clone/strip known badge elements
    parts = []
    for child in anchor.children:
        cls = " ".join(getattr(child, "get", lambda *_: [])("class") or [])
        if any(b in cls for b in ("news_count", "new2", "blinking", "dflex")):
            continue
        txt = child.get_text(" ", strip=True) if hasattr(child, "get_text") else str(child)
        if txt.strip():
            parts.append(txt.strip())
    return clean_text(" ".join(parts))


def _parse_news_cards(soup: BeautifulSoup, page_cfg: dict, cfg: dict) -> List[dict]:
    items: List[dict] = []
    seen = set()
    page_url = page_cfg["url"]

    for card in soup.select(".news-item"):
        anchor = card.find("a", href=True)
        if not anchor:
            continue
        href = normalize_url(anchor["href"], page_url)
        if not href or href in seen:
            continue
        title = _extract_title_from_news_item(anchor)
        if len(title) < 6:
            continue
        seen.add(href)

        # Do NOT use relative labels like "21 hours ago" as published_date!
        # Only parse explicit dates present in title or PDF filename.
        pub_date = parse_explicit_date(title) or parse_explicit_date(unquote(href))

        items.append(
            make_raw_item(
                board=cfg["board_short"],
                board_full=cfg["board_full"],
                sub_board=page_cfg["sub_board"],
                source_name=page_cfg["name"],
                source_page_url=page_url,
                title=title,
                url=href,
                pdf_url=href if is_pdf_url(href) else "",
                published_date=pub_date,
            )
        )
        if len(items) >= MAX_ITEMS_PER_SOURCE:
            break
    return items


def _parse_table_links(soup: BeautifulSoup, page_cfg: dict, cfg: dict) -> List[dict]:
    items: List[dict] = []
    seen = set()
    page_url = page_cfg["url"]

    # Prefer structured table rows (e.g., PUE exam-time-table, DSERT circulars)
    for row in soup.find_all("tr"):
        row_links = row.find_all("a", href=True)
        if not row_links:
            continue
        row_text = clean_text(row.get_text(" ", strip=True))
        row_date = parse_explicit_date(row_text)

        for anchor in row_links:
            href = normalize_url(anchor["href"], page_url)
            if not href or href in seen:
                continue
            # Focus on documents/uploads/PDFs/official sub-links
            if not any(k in href.lower() for k in ("uploads/", "storage/", ".pdf", "dpue-", "kseeb.")):
                continue
            # Skip generic RTI/header/footer documents
            if any(skip in href.lower() for skip in ("rule%2026", "organogram", "holidayslist", "rti")):
                continue

            title = clean_text(anchor.get_text(" ", strip=True))
            if title.lower() in ("view", "download", "click here", "pdf") or len(title) < 6:
                # Fall back to row text minus date/button text
                fallback = row_text.replace(title, "").strip(" |-:")
                title = fallback if len(fallback) >= 6 else title
            if len(title) < 6:
                continue

            seen.add(href)
            pub_date = row_date or parse_explicit_date(title) or parse_explicit_date(unquote(href))

            items.append(
                make_raw_item(
                    board=cfg["board_short"],
                    board_full=cfg["board_full"],
                    sub_board=page_cfg["sub_board"],
                    source_name=page_cfg["name"],
                    source_page_url=page_url,
                    title=title,
                    url=href,
                    pdf_url=href if is_pdf_url(href) else "",
                    published_date=pub_date,
                )
            )
            if len(items) >= MAX_ITEMS_PER_SOURCE:
                return items

    # If a page has no table PDF links, fall back to content-area PDF anchors
    if not items:
        main_area = soup.select_one("main, .content, .page-content, #content") or soup
        for anchor in main_area.find_all("a", href=True):
            href = normalize_url(anchor["href"], page_url)
            if not href or href in seen or not is_pdf_url(href):
                continue
            if any(skip in href.lower() for skip in ("rule%2026", "organogram", "holidayslist")):
                continue
            title = clean_text(anchor.get_text(" ", strip=True))
            if len(title) < 8:
                continue
            seen.add(href)
            pub_date = parse_explicit_date(title) or parse_explicit_date(unquote(href))
            items.append(
                make_raw_item(
                    board=cfg["board_short"],
                    board_full=cfg["board_full"],
                    sub_board=page_cfg["sub_board"],
                    source_name=page_cfg["name"],
                    source_page_url=page_url,
                    title=title,
                    url=href,
                    pdf_url=href,
                    published_date=pub_date,
                )
            )
            if len(items) >= MAX_ITEMS_PER_SOURCE:
                break

    return items


def scrape_karnataka(session) -> Tuple[List[dict], List[Dict]]:
    """Scrape all configured Karnataka State Board official websites."""
    cfg = OFFICIAL_SOURCES["karnataka"]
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
            if page_cfg["type"] == "karnataka_news_cards":
                items = _parse_news_cards(soup, page_cfg, cfg)
            else:
                items = _parse_table_links(soup, page_cfg, cfg)

            logger.info("OK %s: extracted %d items", name, len(items))
            all_items.extend(items)
            statuses.append({"name": name, "url": url, "board": cfg["board_short"], "ok": True, "items_found": len(items), "error": ""})
        except Exception as exc:
            err_msg = f"Parse error: {type(exc).__name__}: {exc}"
            logger.error("FAILED parsing %s: %s", name, err_msg)
            statuses.append({"name": name, "url": url, "board": cfg["board_short"], "ok": False, "items_found": 0, "error": err_msg})

    return all_items, statuses


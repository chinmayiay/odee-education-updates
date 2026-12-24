"""Scraper for CISCE (ICSE / ISC) official portal and RSS feed."""

from email.utils import parsedate_to_datetime
from typing import Dict, List, Tuple
from urllib.parse import unquote

import feedparser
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

logger = get_logger("scraper.cisce")


def _parse_cisce_html(soup: BeautifulSoup, page_cfg: dict, cfg: dict) -> List[dict]:
    """Parse CISCE Elementor WordPress circular/notification listing pages."""
    items: List[dict] = []
    seen = set()
    page_url = page_cfg["url"]

    for article in soup.select("article"):
        title_link = article.select_one("h1 a[href], h2 a[href], h3 a[href], h4 a[href], h5 a[href], h6 a[href]")
        if not title_link:
            title_link = article.find("a", href=True)
        if not title_link:
            continue

        href = normalize_url(title_link["href"], page_url)
        if not href or href in seen:
            continue

        title = clean_text(title_link.get_text(" ", strip=True))
        if not title or title.lower() in ("view", "read more", "download") or len(title) < 8:
            continue

        seen.add(href)

        # Look for an explicit date element inside the article card
        pub_date = None
        date_el = article.select_one("time, .elementor-post-date, .entry-date, .post-date")
        if date_el:
            dt_attr = date_el.get("datetime") or date_el.get_text(" ", strip=True)
            pub_date = parse_explicit_date(dt_attr)
        if not pub_date:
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

    # Also collect any direct PDF anchors outside <article> cards (e.g., main Elementor table/list)
    if len(items) < MAX_ITEMS_PER_SOURCE:
        for anchor in soup.find_all("a", href=True):
            href = normalize_url(anchor["href"], page_url)
            if not href or href in seen or not is_pdf_url(href):
                continue
            title = clean_text(anchor.get_text(" ", strip=True))
            if not title or title.lower() in ("view", "download", "read more") or len(title) < 10:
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


def _parse_cisce_rss(xml_content: bytes, page_cfg: dict, cfg: dict) -> List[dict]:
    """Parse CISCE official RSS feed using feedparser."""
    items: List[dict] = []
    page_url = page_cfg["url"]
    feed = feedparser.parse(xml_content)

    for entry in feed.entries[:MAX_ITEMS_PER_SOURCE]:
        title = clean_text(getattr(entry, "title", ""))
        link = normalize_url(getattr(entry, "link", ""), page_url)
        if not title or not link:
            continue

        pub_date = None
        raw_pub = getattr(entry, "published", "") or getattr(entry, "updated", "")
        if raw_pub:
            try:
                pub_date = parsedate_to_datetime(raw_pub).strftime("%Y-%m-%d")
            except Exception:
                pub_date = parse_explicit_date(raw_pub)

        items.append(
            make_raw_item(
                board=cfg["board_short"],
                board_full=cfg["board_full"],
                sub_board=page_cfg["sub_board"],
                source_name=page_cfg["name"],
                source_page_url=page_url,
                title=title,
                url=link,
                pdf_url=link if is_pdf_url(link) else "",
                published_date=pub_date,
            )
        )
    return items


def scrape_cisce(session) -> Tuple[List[dict], List[Dict]]:
    """Scrape all configured CISCE official sources (HTML + RSS)."""
    cfg = OFFICIAL_SOURCES["cisce"]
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
            if page_cfg["type"] == "cisce_rss":
                items = _parse_cisce_rss(resp.content, page_cfg, cfg)
            else:
                soup = BeautifulSoup(resp.content, "html.parser")
                items = _parse_cisce_html(soup, page_cfg, cfg)

            logger.info("OK %s: extracted %d items", name, len(items))
            all_items.extend(items)
            statuses.append({"name": name, "url": url, "board": cfg["board_short"], "ok": True, "items_found": len(items), "error": ""})
        except Exception as exc:
            err_msg = f"Parse error: {type(exc).__name__}: {exc}"
            logger.error("FAILED parsing %s: %s", name, err_msg)
            statuses.append({"name": name, "url": url, "board": cfg["board_short"], "ok": False, "items_found": 0, "error": err_msg})

    return all_items, statuses


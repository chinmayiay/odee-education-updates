"""Telegram Bot API notification sender (FREE, no third-party SDK needed)."""

import html
import time
from typing import Dict, List, Tuple

import certifi
import requests

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, REQUEST_TIMEOUT
from utils.logger import get_logger

logger = get_logger("notifications.telegram")


def is_configured(token: str = TELEGRAM_BOT_TOKEN, chat_id: str = TELEGRAM_CHAT_ID) -> bool:
    return bool(
        token
        and chat_id
        and "your_telegram" not in token.lower()
        and "your_telegram" not in chat_id.lower()
    )


def format_update_message(record: Dict) -> str:
    """Format a notification exactly according to ODEE's Telegram template (HTML-safe)."""
    board = html.escape(record.get("board", "Official Board"))
    classes = html.escape(record.get("classes_display", "Not specified (check official notice)"))
    category = html.escape(record.get("category", "Academic Update"))
    title = html.escape(record.get("title", "Untitled Notification"))
    summary = html.escape(record.get("summary", "Please refer to the official notification."))
    pub_date = html.escape(record.get("published_date") or "Publication date not available")
    source_full = html.escape(record.get("board_full") or record.get("sub_board") or board)
    url = html.escape(record.get("pdf_url") or record.get("url") or "", quote=True)

    header_badge = "🔄 UPDATED DOCUMENT — " if record.get("is_document_update") else ""
    verify_line = "" if record.get("content_verified") else "\n⚠️ Note: PDF text not yet verified automatically."

    lines = [
        f"🎓 <b>{header_badge}ODEE EDUCATION UPDATE</b>",
        "",
        f"<b>Board:</b> {board}",
        f"<b>Class:</b> {classes}",
        f"<b>Category:</b> {category}",
        "",
        "📢 <b>Update:</b>",
        title,
        "",
        "📝 <b>Summary:</b>",
        f"{summary}{verify_line}",
        "",
        "📅 <b>Published Date:</b>",
        pub_date,
        "",
        "🔗 <b>Official Notification:</b>",
        f'<a href="{url}">Open Official Notification</a>',
        url,
        "",
        f"<b>Source:</b> {source_full}",
        "",
        "#ODEE #EducationUpdates #StudentAlerts",
    ]
    return "\n".join(lines)


def format_daily_summary(
    new_records: List[Dict],
    site_statuses: List[Dict],
    duplicates_ignored: int,
    run_timestamp: str,
) -> str:
    """Format a concise daily summary of all newly detected updates."""
    ok_sites = sum(1 for s in site_statuses if s.get("ok"))
    total_sites = len(site_statuses)
    failed_sites = [s.get("name", "Unknown") for s in site_statuses if not s.get("ok")]

    board_counts: Dict[str, int] = {}
    for rec in new_records:
        b = rec.get("board", "Other")
        board_counts[b] = board_counts.get(b, 0) + 1

    lines = [
        "📊 <b>ODEE DAILY EDUCATION SUMMARY</b>",
        f"<i>{html.escape(run_timestamp)}</i>",
        "",
        f"• <b>New updates detected:</b> {len(new_records)}",
        f"• <b>Duplicates ignored:</b> {duplicates_ignored}",
        f"• <b>Official portals checked:</b> {ok_sites}/{total_sites} OK",
    ]

    if board_counts:
        lines.append("")
        lines.append("<b>By Board:</b>")
        for b, cnt in sorted(board_counts.items()):
            lines.append(f"  - {html.escape(b)}: {cnt}")

    if new_records:
        lines.append("")
        lines.append("<b>Highlights:</b>")
        for rec in new_records[:10]:
            t = html.escape(rec.get("title", "")[:100])
            b = html.escape(rec.get("board", ""))
            u = html.escape(rec.get("pdf_url") or rec.get("url") or "", quote=True)
            lines.append(f'  • [{b}] <a href="{u}">{t}</a>')
        if len(new_records) > 10:
            lines.append(f"  <i>...and {len(new_records) - 10} more on the dashboard.</i>")

    if failed_sites:
        lines.append("")
        lines.append(f"⚠️ <b>Portals temporarily unavailable ({len(failed_sites)}):</b>")
        for name in failed_sites[:5]:
            lines.append(f"  - {html.escape(name)}")

    lines.extend(["", "#ODEE #DailySummary #EducationUpdates"])
    return "\n".join(lines)


def send_message(
    text: str,
    token: str = TELEGRAM_BOT_TOKEN,
    chat_id: str = TELEGRAM_CHAT_ID,
    disable_web_page_preview: bool = True,
) -> Tuple[bool, str]:
    """Send an HTML-formatted message via Telegram Bot API. Never logs the bot token."""
    if not is_configured(token, chat_id):
        return False, "Telegram credentials not configured (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID)."

    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text[:4090],  # Telegram 4096-char limit safety margin
        "parse_mode": "HTML",
        "disable_web_page_preview": disable_web_page_preview,
    }

    last_err = ""
    for attempt in range(1, 4):
        try:
            resp = requests.post(api_url, json=payload, timeout=REQUEST_TIMEOUT, verify=certifi.where())
            if resp.status_code == 429:
                # Respect Telegram rate limit retry_after
                retry_after = 5
                try:
                    retry_after = int(resp.json().get("parameters", {}).get("retry_after", 5))
                except Exception:
                    pass
                logger.warning("Telegram rate limit hit; waiting %ds.", retry_after)
                time.sleep(min(retry_after, 30))
                continue
            if resp.status_code != 200:
                # Never include api_url/token in error message
                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                logger.warning("Telegram attempt %d/3 failed: %s", attempt, last_err)
            else:
                data = resp.json()
                if data.get("ok"):
                    return True, ""
                last_err = str(data.get("description", "Unknown Telegram API error"))
        except requests.exceptions.RequestException as exc:
            # Redact token if it somehow appeared in exception text
            last_err = str(exc).replace(token, "[REDACTED]")
            logger.warning("Telegram attempt %d/3 error: %s", attempt, last_err)

        if attempt < 3:
            time.sleep(2 * attempt)

    return False, last_err or "Telegram delivery failed"


def send_test_alert(token: str = TELEGRAM_BOT_TOKEN, chat_id: str = TELEGRAM_CHAT_ID) -> Tuple[bool, str]:
    """Send a clearly marked connectivity test alert (does not touch the database)."""
    msg = (
        "✅ <b>ODEE Education Updates — Telegram Test</b>\n\n"
        "Your Telegram bot is connected and ready to receive official alerts from:\n"
        "• Karnataka State Board (KSEAB / PUE / DSERT)\n"
        "• CBSE Board\n"
        "• ICSE / ISC Board (CISCE)\n\n"
        "<i>This is a setup verification message (not a board notification).</i>\n\n"
        "#ODEE #SetupTest"
    )
    return send_message(msg, token=token, chat_id=chat_id)


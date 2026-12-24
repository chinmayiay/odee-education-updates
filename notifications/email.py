"""Optional Gmail SMTP email notifier (uses App Password from environment variables)."""

import html
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, List, Tuple

from config import (
    EMAIL_ADDRESS,
    EMAIL_APP_PASSWORD,
    RECIPIENT_EMAIL,
    SMTP_HOST,
    SMTP_PORT,
)
from utils.logger import get_logger

logger = get_logger("notifications.email")


def is_configured(
    sender: str = EMAIL_ADDRESS,
    app_password: str = EMAIL_APP_PASSWORD,
    recipient: str = RECIPIENT_EMAIL,
) -> bool:
    return bool(sender and app_password and recipient)


def _send_smtp(subject: str, text_body: str, html_body: str) -> Tuple[bool, str]:
    if not is_configured():
        return False, "Email credentials not configured (EMAIL_ADDRESS / EMAIL_APP_PASSWORD / RECIPIENT_EMAIL)."

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"ODEE Education Alerts <{EMAIL_ADDRESS}>"
    msg["To"] = RECIPIENT_EMAIL
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    context = ssl.create_default_context()
    try:
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context, timeout=25) as server:
                server.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
                server.sendmail(EMAIL_ADDRESS, [RECIPIENT_EMAIL], msg.as_string())
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=25) as server:
                server.ehlo()
                server.starttls(context=context)
                server.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
                server.sendmail(EMAIL_ADDRESS, [RECIPIENT_EMAIL], msg.as_string())
        return True, ""
    except smtplib.SMTPAuthenticationError:
        return False, "Gmail SMTP authentication failed. Check that you are using a Gmail App Password."
    except Exception as exc:
        err = str(exc)
        if EMAIL_APP_PASSWORD:
            err = err.replace(EMAIL_APP_PASSWORD, "[REDACTED]")
        return False, f"SMTP error: {err}"


def send_update_digest_email(new_records: List[Dict], run_timestamp: str) -> Tuple[bool, str]:
    """Send a clean ODEE-branded HTML + plaintext digest email for newly detected updates."""
    if not new_records:
        return True, "No new updates to email."

    subject = f"ODEE Education Updates: {len(new_records)} New Official Announcement(s)"

    plain_lines = [
        f"ODEE EDUCATION UPDATES ({run_timestamp})",
        f"{len(new_records)} new official announcement(s) detected:",
        "",
    ]
    cards_html = []

    for rec in new_records:
        title = rec.get("title", "Untitled")
        board = rec.get("board", "")
        classes = rec.get("classes_display", "Not specified")
        category = rec.get("category", "")
        summary = rec.get("summary", "")
        pub_date = rec.get("published_date") or "Publication date not available"
        url = rec.get("pdf_url") or rec.get("url") or ""

        plain_lines.extend([
            f"[{board}] {title}",
            f"Class: {classes} | Category: {category} | Published: {pub_date}",
            f"Summary: {summary}",
            f"Official Link: {url}",
            "-" * 60,
        ])

        cards_html.append(f"""
        <div style="border:1px solid #d9e2ec;border-left:4px solid #00C2D1;border-radius:6px;padding:14px 16px;margin-bottom:14px;background:#ffffff;">
          <div style="font-size:12px;color:#0B3B82;font-weight:bold;margin-bottom:4px;">
            {html.escape(board)} &bull; {html.escape(category)} &bull; {html.escape(classes)}
          </div>
          <div style="font-size:15px;color:#14213D;font-weight:bold;margin-bottom:6px;">
            {html.escape(title)}
          </div>
          <div style="font-size:13px;color:#334e68;line-height:1.45;margin-bottom:8px;">
            {html.escape(summary)}
          </div>
          <div style="font-size:12px;color:#627d98;">
            <strong>Published Date:</strong> {html.escape(pub_date)} &nbsp;|&nbsp;
            <a href="{html.escape(url, quote=True)}" style="color:#0B3B82;font-weight:bold;">Open Official Notification &rarr;</a>
          </div>
        </div>
        """)

    html_body = f"""
    <html><body style="font-family:Arial,Helvetica,sans-serif;background:#F4F7FB;padding:20px;color:#14213D;">
      <div style="max-width:680px;margin:0 auto;">
        <div style="background:#0B3B82;color:#ffffff;padding:18px 22px;border-radius:8px 8px 0 0;">
          <h2 style="margin:0;font-size:20px;">&#127891; ODEE Education Updates</h2>
          <p style="margin:6px 0 0;font-size:13px;color:#cfe2ff;">{html.escape(run_timestamp)} &bull; {len(new_records)} new official alert(s)</p>
        </div>
        <div style="background:#ffffff;padding:18px 22px;border-radius:0 0 8px 8px;border:1px solid #d9e2ec;border-top:none;">
          {''.join(cards_html)}
          <p style="font-size:11px;color:#829ab1;margin-top:16px;">
            Automated alert from official government and board portals (KSEAB/PUE/DSERT, CBSE, CISCE).
            Always verify important exam dates directly on the official PDF.
          </p>
        </div>
      </div>
    </body></html>
    """
    return _send_smtp(subject, "\n".join(plain_lines), html_body)


def send_test_email() -> Tuple[bool, str]:
    """Send a setup verification email."""
    subject = "ODEE Education Updates — Email Test"
    text = "Your optional Gmail SMTP email alerts for ODEE Education Updates are configured and working."
    html_body = (
        "<div style='font-family:Arial,sans-serif;padding:16px;border-left:4px solid #00C2D1;'>"
        "<h3 style='color:#0B3B82;margin-top:0;'>&#9989; ODEE Email Test Successful</h3>"
        "<p>Your Gmail SMTP configuration is working and ready to send official education update digests.</p>"
        "</div>"
    )
    return _send_smtp(subject, text, html_body)


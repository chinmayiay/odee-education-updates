"""Main automation runner for the ODEE Education Updates Automation System.

Usage examples:
    python main.py                    # Normal run: detect new updates & send alerts
    python main.py --seed             # First-time setup: save current notices WITHOUT sending alerts
    python main.py --dry-run          # Test run: scrape & preview alerts without sending or saving
    python main.py --test-telegram    # Verify Telegram Bot credentials
    python main.py --test-email       # Verify optional Gmail SMTP credentials
"""

import argparse
import sys
import time
from typing import Dict, List

import config
from database.db import (
    UpdatesDatabase,
    make_content_hash,
    make_notification_id,
    make_title_key,
)
from notifications import email as email_notifier
from notifications import telegram as tg_notifier
from scraper.base import create_session
from scraper.cbse import scrape_cbse
from scraper.cisce import scrape_cisce
from scraper.karnataka import scrape_karnataka
from utils.classifier import enrich_classification, is_student_relevant
from utils.logger import get_logger, now_ist_iso, today_ist_str
from utils.pdf_reader import extract_pdf_info
from utils.summarizer import build_summary

logger = get_logger("odee.main")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ODEE Official Education Updates Automation System")
    parser.add_argument("--dry-run", action="store_true", help="Preview detected updates without sending alerts or modifying DB.")
    parser.add_argument("--seed", action="store_true", help="Save current notices as baseline in DB without sending Telegram/email alerts.")
    parser.add_argument("--no-pdf", action="store_true", help="Skip PDF downloading/text extraction (faster checks).")
    parser.add_argument("--send-summary", action="store_true", help="Always send daily summary even if 0 new updates are found.")
    parser.add_argument("--max-alerts", type=int, default=config.MAX_ALERTS_PER_RUN, help="Max individual Telegram alerts per run.")
    parser.add_argument("--max-pdfs", type=int, default=config.MAX_PDF_EXTRACTIONS_PER_RUN, help="Max PDFs to download & extract per run.")
    parser.add_argument("--test-telegram", action="store_true", help="Send a Telegram setup test message and exit.")
    parser.add_argument("--test-email", action="store_true", help="Send an Email setup test message and exit.")
    return parser.parse_args()


def _dedupe_batch(raw_items: List[dict]) -> List[dict]:
    """Deduplicate identical items scraped from multiple subpages in the same run."""
    seen_ids = set()
    seen_tkeys = set()
    unique: List[dict] = []
    for item in raw_items:
        target_url = item.get("pdf_url") or item.get("url") or ""
        nid = make_notification_id(target_url, item["title"], item["board"])
        tkey = make_title_key(item["board"], item["title"])
        if nid in seen_ids or tkey in seen_tkeys:
            continue
        seen_ids.add(nid)
        seen_tkeys.add(tkey)
        unique.append(item)
    return unique


def run_automation(args: argparse.Namespace) -> int:
    run_ts = now_ist_iso()
    run_date = today_ist_str()
    logger.info("=" * 68)
    logger.info("Starting ODEE Education Updates run at %s", run_ts)
    if args.dry_run:
        logger.info("Mode: DRY RUN (no alerts sent, database unchanged)")
    elif args.seed:
        logger.info("Mode: SEED BASELINE (saving current items to DB, no alerts sent)")

    # 1. Scrape all official board websites
    session = create_session()
    all_raw: List[dict] = []
    all_statuses: List[Dict] = []

    for label, scraper_fn in [
        ("Karnataka (KSEAB/PUE/DSERT)", scrape_karnataka),
        ("CBSE", scrape_cbse),
        ("ICSE / ISC (CISCE)", scrape_cisce),
    ]:
        try:
            items, statuses = scraper_fn(session)
            all_raw.extend(items)
            all_statuses.extend(statuses)
        except Exception as exc:
            logger.error("Unexpected error in %s scraper: %s", label, exc)
            all_statuses.append({"name": label, "url": "", "board": label, "ok": False, "items_found": 0, "error": str(exc)})

    unique_raw = _dedupe_batch(all_raw)
    ok_sites = sum(1 for s in all_statuses if s.get("ok"))
    failed_sites = [s for s in all_statuses if not s.get("ok")]
    logger.info(
        "Scraping complete: %d/%d sources OK | %d raw items | %d unique items",
        ok_sites,
        len(all_statuses),
        len(all_raw),
        len(unique_raw),
    )

    # 2. Load database & process each item
    db = UpdatesDatabase()
    new_records: List[Dict] = []
    duplicates_ignored = 0
    filtered_non_student = 0
    pdf_extractions_done = 0

    for item in unique_raw:
        target_url = item.get("pdf_url") or item.get("url") or ""
        nid = make_notification_id(target_url, item["title"], item["board"])

        # Preliminary student relevance check before downloading any PDF (saves bandwidth)
        pre_rel, pre_reason = is_student_relevant(item["title"], source_name=item.get("source_name", ""))
        if not pre_rel:
            filtered_non_student += 1
            continue

        # Fast duplicate check before downloading PDF (avoids re-downloading unchanged circulars)
        status, existing = db.check_status(nid, item["board"], item["title"])
        if status == "duplicate":
            duplicates_ignored += 1
            continue

        # Extract PDF text for newly detected items (up to cap)
        pdf_info: Dict = {"verified": False, "text": "", "pdf_hash": "", "detected_date": "", "page_count": 0, "error": "Skipped (--no-pdf)"}
        if item.get("pdf_url") and not args.no_pdf and pdf_extractions_done < args.max_pdfs:
            allow_ssl_fallback = item["board"] == "Karnataka"
            logger.info("Extracting PDF (%d/%d): %s", pdf_extractions_done + 1, args.max_pdfs, item["title"][:70])
            pdf_info = extract_pdf_info(item["pdf_url"], allow_insecure_ssl_fallback=allow_ssl_fallback)
            pdf_extractions_done += 1

        # Re-check duplicate with PDF SHA-256 if we have an existing record
        is_doc_update = False
        if existing and pdf_info.get("pdf_hash"):
            status, _ = db.check_status(nid, item["board"], item["title"], pdf_sha256=pdf_info["pdf_hash"])
            if status == "duplicate":
                duplicates_ignored += 1
                continue
            if status == "updated_document":
                is_doc_update = True

        # Classify strictly from title + verified PDF text
        pdf_text = pdf_info.get("text", "") if pdf_info.get("verified") else ""
        cls = enrich_classification(item, pdf_text=pdf_text)
        if not cls["is_student_relevant"]:
            filtered_non_student += 1
            continue

        # Determine publication date accurately (distinguish from detection date)
        pub_date = item.get("published_date") or pdf_info.get("detected_date") or ""
        pub_date_display = pub_date if pub_date else "Publication date not available"

        # Generate rule-based factual summary (never invents details)
        summ = build_summary(item, pdf_info, cls["category"])

        record = {
            "id": nid,
            "board": item["board"],
            "board_full": item["board_full"],
            "sub_board": item.get("sub_board", item["board"]),
            "source_name": item.get("source_name", ""),
            "source_page_url": item.get("source_page_url", ""),
            "title": item["title"],
            "circular_no": item.get("circular_no", ""),
            "url": item["url"],
            "pdf_url": item.get("pdf_url", ""),
            "published_date": pub_date_display,
            "detected_at": run_ts,
            "detected_date": run_date,
            "classes": cls["classes"],
            "classes_display": cls["classes_display"],
            "category": cls["category"],
            "summary": summ["summary"],
            "content_verified": summ["content_verified"],
            "verification_note": summ["verification_note"],
            "pdf_sha256": pdf_info.get("pdf_hash", ""),
            "content_hash": make_content_hash(item["title"], item.get("pdf_url", ""), pdf_info.get("pdf_hash", "")),
            "is_document_update": is_doc_update,
            "telegram_sent": False,
            "email_sent": False,
            "seeded": bool(args.seed),
        }
        new_records.append(record)

    logger.info(
        "Analysis complete: %d new student-relevant | %d duplicates ignored | %d non-student filtered | %d PDFs inspected",
        len(new_records),
        duplicates_ignored,
        filtered_non_student,
        pdf_extractions_done,
    )

    # 3. Handle notifications & DB persistence
    tg_sent_count = 0
    tg_failed_count = 0
    email_status = "skipped"

    if args.dry_run:
        logger.info("DRY RUN preview (first 3 alerts):")
        for rec in new_records[:3]:
            print("\n" + "-" * 60)
            print(tg_notifier.format_update_message(rec))
        print("-" * 60)
        return 0

    if args.seed:
        for rec in new_records:
            db.upsert(rec)
        run_summary = {
            "mode": "seed",
            "sites_ok": ok_sites,
            "sites_total": len(all_statuses),
            "sites_failed": [s["name"] for s in failed_sites],
            "new_found": len(new_records),
            "duplicates_ignored": duplicates_ignored,
            "non_student_filtered": filtered_non_student,
            "telegram_sent": 0,
            "email_status": "skipped (seed mode)",
        }
        db.record_run(run_summary)
        db.save()
        logger.info("Seed baseline saved %d items to %s.", len(new_records), db.path)
        return 0

    # Normal alert delivery
    if new_records:
        if tg_notifier.is_configured():
            to_alert = new_records[: args.max_alerts]
            for rec in to_alert:
                msg = tg_notifier.format_update_message(rec)
                ok, err = tg_notifier.send_message(msg)
                if ok:
                    rec["telegram_sent"] = True
                    tg_sent_count += 1
                    logger.info("Telegram SENT: [%s] %s", rec["board"], rec["title"][:65])
                else:
                    tg_failed_count += 1
                    logger.error("Telegram FAILED for [%s] %s: %s", rec["board"], rec["title"][:65], err)
                time.sleep(1.1)  # Stay well within Telegram rate limits

            if len(new_records) > args.max_alerts:
                logger.warning(
                    "Sent %d individual alerts (capped at --max-alerts=%d). Remaining %d saved & included in summary/dashboard.",
                    tg_sent_count,
                    args.max_alerts,
                    len(new_records) - args.max_alerts,
                )
        else:
            logger.warning("Telegram not configured. New updates will be saved to DB/dashboard only.")

        # Optional Email digest
        if email_notifier.is_configured():
            ok, err = email_notifier.send_update_digest_email(new_records, run_ts)
            if ok:
                email_status = f"sent ({len(new_records)} updates)"
                for rec in new_records:
                    rec["email_sent"] = True
                logger.info("Email digest SENT successfully.")
            else:
                email_status = f"failed: {err}"
                logger.error("Email digest FAILED: %s", err)
        else:
            logger.info("Email notifications not configured (optional) — skipped.")

        # Save all newly detected records to DB
        # (Only mark telegram_sent=True for those that actually succeeded.)
        for rec in new_records:
            db.upsert(rec)

    # Send Daily Summary to Telegram if new updates found (or forced)
    should_send_summary = bool(new_records) or args.send_summary or config.SEND_EMPTY_DAILY_SUMMARY
    if should_send_summary and tg_notifier.is_configured():
        summary_msg = tg_notifier.format_daily_summary(
            new_records=new_records,
            site_statuses=all_statuses,
            duplicates_ignored=duplicates_ignored,
            run_timestamp=run_ts,
        )
        ok, err = tg_notifier.send_message(summary_msg)
        if ok:
            logger.info("Daily summary SENT to Telegram.")
        else:
            logger.error("Daily summary FAILED: %s", err)

    run_summary = {
        "mode": "normal",
        "sites_ok": ok_sites,
        "sites_total": len(all_statuses),
        "sites_failed": [s["name"] for s in failed_sites],
        "new_found": len(new_records),
        "duplicates_ignored": duplicates_ignored,
        "non_student_filtered": filtered_non_student,
        "telegram_sent": tg_sent_count,
        "telegram_failed": tg_failed_count,
        "email_status": email_status,
    }
    db.record_run(run_summary)
    db.save()

    logger.info("Run finished cleanly. Summary: %s", run_summary)
    return 0


def main() -> None:
    args = _parse_args()

    if args.test_telegram:
        ok, err = tg_notifier.send_test_alert()
        if ok:
            print("SUCCESS: Telegram test alert sent! Check your Telegram chat.")
            sys.exit(0)
        print(f"FAILED: {err}")
        sys.exit(1)

    if args.test_email:
        ok, err = email_notifier.send_test_email()
        if ok:
            print("SUCCESS: Test email sent! Check your recipient inbox.")
            sys.exit(0)
        print(f"FAILED: {err}")
        sys.exit(1)

    sys.exit(run_automation(args))


if __name__ == "__main__":
    main()


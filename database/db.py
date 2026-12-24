"""Simple JSON database for duplicate detection and dashboard analytics."""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from config import DB_FILE
from utils.logger import get_logger, now_ist_iso, today_ist_str

logger = get_logger("database.db")


def _normalize_for_key(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def make_notification_id(url: str, title: str, board: str) -> str:
    """
    Create a stable canonical ID based on the official URL (normalized).
    Does NOT include relative webpage timestamps so unchanged old items are never re-sent.
    """
    base = (url or "").split("#")[0].strip().lower()
    if not base:
        base = f"{board.lower()}::{_normalize_for_key(title)}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def make_title_key(board: str, title: str) -> str:
    """Secondary fingerprint to catch identical announcements mirrored across two pages."""
    return f"{board.lower()}::{_normalize_for_key(title)}"


def make_content_hash(title: str, pdf_url: str, pdf_sha256: str = "") -> str:
    """Hash announcement identity + actual PDF bytes hash (when available)."""
    payload = f"{_normalize_for_key(title)}|{pdf_url.strip().lower()}|{pdf_sha256}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class UpdatesDatabase:
    """Manages `database/seen_updates.json` with atomic saves."""

    def __init__(self, path: Path = DB_FILE):
        self.path = Path(path)
        self.data = self._load()

    def _empty_schema(self) -> Dict:
        return {
            "meta": {
                "schema_version": 1,
                "last_run_ist": "",
                "total_runs": 0,
                "last_run_summary": {},
            },
            "notifications": {},  # id -> record dict
        }

    def _load(self) -> Dict:
        if not self.path.exists():
            return self._empty_schema()
        try:
            with self.path.open("r", encoding="utf-8") as f:
                loaded = json.load(f)
            if "notifications" not in loaded or not isinstance(loaded["notifications"], dict):
                return self._empty_schema()
            if "meta" not in loaded:
                loaded["meta"] = self._empty_schema()["meta"]
            return loaded
        except Exception as exc:
            logger.error("Could not load database %s (%s). Starting fresh schema.", self.path, exc)
            return self._empty_schema()

    def save(self) -> None:
        """Atomically persist database JSON so partial writes never corrupt history."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".seen_updates_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def check_status(
        self,
        notif_id: str,
        board: str,
        title: str,
        pdf_sha256: str = "",
    ) -> Tuple[str, Optional[Dict]]:
        """
        Check whether a notification is:
          - ("new", None): never seen before
          - ("duplicate", existing_record): already tracked and unchanged
          - ("updated_document", existing_record): same URL/entry, but actual PDF content changed
        """
        records = self.data["notifications"]
        existing = records.get(notif_id)

        if existing:
            prev_pdf_hash = existing.get("pdf_sha256", "")
            # Only flag updated if we previously had a real PDF hash and the new bytes differ
            if pdf_sha256 and prev_pdf_hash and pdf_sha256 != prev_pdf_hash:
                return "updated_document", existing
            return "duplicate", existing

        # Catch identical title+board appearing under a duplicate mirror link (e.g., ticker vs archive)
        target_tkey = make_title_key(board, title)
        for rec in records.values():
            if make_title_key(rec.get("board", ""), rec.get("title", "")) == target_tkey:
                prev_pdf_hash = rec.get("pdf_sha256", "")
                if pdf_sha256 and prev_pdf_hash and pdf_sha256 != prev_pdf_hash:
                    return "updated_document", rec
                return "duplicate", rec

        return "new", None

    def upsert(self, record: Dict) -> None:
        self.data["notifications"][record["id"]] = record

    def record_run(self, summary: Dict) -> None:
        meta = self.data.setdefault("meta", {})
        meta["last_run_ist"] = now_ist_iso()
        meta["total_runs"] = int(meta.get("total_runs", 0)) + 1
        meta["last_run_summary"] = summary

    def all_records(self) -> List[Dict]:
        """Return all stored notifications sorted newest-detected first."""
        items = list(self.data.get("notifications", {}).values())
        items.sort(key=lambda r: r.get("detected_at", ""), reverse=True)
        return items

    def stats(self) -> Dict:
        records = self.all_records()
        today = today_ist_str()
        today_count = sum(1 for r in records if r.get("detected_date") == today)
        verified_count = sum(1 for r in records if r.get("content_verified"))
        return {
            "total": len(records),
            "new_today": today_count,
            "verified_pdfs": verified_count,
            "last_run_ist": self.data.get("meta", {}).get("last_run_ist", "Never"),
        }


"""Logging setup for ODEE Education Updates (never logs secrets)."""

import logging
from datetime import datetime, timezone, timedelta
from config import LOGS_DIR

IST = timezone(timedelta(hours=5, minutes=30))


class ISTFormatter(logging.Formatter):
    """Format log timestamps in Indian Standard Time (IST)."""

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=IST)
        if datefmt:
            return dt.strftime(datefmt)
        return dt.strftime("%Y-%m-%d %H:%M:%S IST")


def get_logger(name: str = "odee") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = ISTFormatter("[%(asctime)s] %(levelname)-7s | %(name)s | %(message)s")

    # Console handler
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)
    logger.addHandler(console)

    # Daily rotating log file
    log_date = datetime.now(IST).strftime("%Y-%m-%d")
    log_file = LOGS_DIR / f"odee_{log_date}.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


def now_ist_iso() -> str:
    """Return current timestamp in IST formatted cleanly."""
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def today_ist_str() -> str:
    """Return today's date in IST (YYYY-MM-DD)."""
    return datetime.now(IST).strftime("%Y-%m-%d")


"""PDF text extraction using PyMuPDF (fitz) with optional pypdf fallback."""

import hashlib
import io
import warnings
from typing import Dict

import certifi
import requests
from urllib3.exceptions import InsecureRequestWarning

try:
    import pymupdf as fitz  # PyMuPDF (primary extractor)
except ImportError:
    try:
        import fitz  # Older PyMuPDF alias
    except ImportError:
        fitz = None

try:
    from pypdf import PdfReader  # Pure-Python fallback (e.g., if PyMuPDF wheel unavailable on host)
except ImportError:
    PdfReader = None

from config import DEFAULT_HEADERS, MAX_PDF_BYTES, REQUEST_TIMEOUT
from scraper.base import clean_text, parse_explicit_date
from utils.logger import get_logger

logger = get_logger("utils.pdf_reader")


def extract_pdf_info(
    pdf_url: str,
    allow_insecure_ssl_fallback: bool = False,
    max_pages: int = 2,
    max_chars: int = 2500,
) -> Dict:
    """
    Download a PDF (up to MAX_PDF_BYTES) and extract text from the first `max_pages` pages.
    Returns:
      {
        "verified": bool,
        "text": str,
        "pdf_hash": str,          # SHA-256 of raw PDF bytes (for content-change detection)
        "detected_date": str,     # Explicit date extracted from PDF header/body (or "")
        "page_count": int,
        "extractor": str,         # "PyMuPDF" | "pypdf" | ""
        "error": str,
      }
    """
    result = {
        "verified": False,
        "text": "",
        "pdf_hash": "",
        "detected_date": "",
        "page_count": 0,
        "extractor": "",
        "error": "",
    }
    if not pdf_url:
        result["error"] = "No PDF URL provided"
        return result

    verify_mode = certifi.where()
    raw_bytes = None
    last_err = ""

    for attempt in range(2):
        try:
            with requests.get(
                pdf_url,
                headers=DEFAULT_HEADERS,
                timeout=REQUEST_TIMEOUT,
                stream=True,
                verify=verify_mode,
            ) as resp:
                resp.raise_for_status()
                chunks = []
                total = 0
                for chunk in resp.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > MAX_PDF_BYTES:
                        result["error"] = f"PDF exceeds {MAX_PDF_BYTES // (1024 * 1024)} MB safety limit"
                        return result
                    chunks.append(chunk)
                raw_bytes = b"".join(chunks)
                break
        except requests.exceptions.SSLError as exc:
            last_err = f"SSL error: {exc}"
            if allow_insecure_ssl_fallback and attempt == 0:
                warnings.simplefilter("ignore", InsecureRequestWarning)
                verify_mode = False
                continue
            break
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            break

    if not raw_bytes:
        result["error"] = last_err or "Empty response"
        logger.warning("PDF download failed for %s: %s", pdf_url, result["error"])
        return result

    # Validate PDF magic bytes
    if not raw_bytes.lstrip()[:5].startswith(b"%PDF"):
        result["error"] = "Downloaded file is not a valid PDF"
        return result

    result["pdf_hash"] = hashlib.sha256(raw_bytes).hexdigest()

    combined = ""
    try:
        if fitz is not None:
            result["extractor"] = "PyMuPDF"
            with fitz.open(stream=raw_bytes, filetype="pdf") as doc:
                result["page_count"] = len(doc)
                pages_to_read = min(len(doc), max_pages)
                combined = clean_text("\n".join(doc[i].get_text("text") for i in range(pages_to_read)))
        elif PdfReader is not None:
            result["extractor"] = "pypdf"
            reader = PdfReader(io.BytesIO(raw_bytes))
            result["page_count"] = len(reader.pages)
            pages_to_read = min(len(reader.pages), max_pages)
            combined = clean_text("\n".join((reader.pages[i].extract_text() or "") for i in range(pages_to_read)))
        else:
            result["error"] = "No PDF extractor library installed (install PyMuPDF or pypdf)"
            return result
    except Exception as exc:
        result["error"] = f"PDF extraction error ({result['extractor']}): {type(exc).__name__}: {exc}"
        logger.warning("PDF extraction error for %s: %s", pdf_url, result["error"])
        return result

    if len(combined) < 40:
        # Likely a scanned/image-only PDF (common on Karnataka gov portals)
        result["error"] = "Scanned or image-only PDF (no selectable text)"
        return result

    result["text"] = combined[:max_chars]
    # Try to locate an explicit issue date near the top of page 1
    found_date = parse_explicit_date(combined[:600])
    if found_date:
        result["detected_date"] = found_date
    result["verified"] = True
    return result

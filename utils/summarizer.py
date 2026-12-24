"""Rule-based factual summary generator (zero hallucinations, no paid AI APIs)."""

import re
from typing import Dict

NOISE_LINE_PATTERNS = [
    r"^\s*government\s+of\s+karnataka\s*$",
    r"^\s*central\s+board\s+of\s+secondary\s+education\s*$",
    r"^\s*council\s+for\s+the\s+indian\s+school\s+certificate\s*$",
    r"^\s*page\s+\d+\s+of\s+\d+\s*$",
    r"^\s*[-_=*]{3,}\s*$",
    r"^\s*no\.\s*[:/]",
    r"^\s*phone\s*:|^\s*email\s*:|^\s*website\s*:",
]


def _extract_factual_excerpt(pdf_text: str, max_chars: int = 320) -> str:
    """Extract the first 1-2 clean factual sentences from verified PDF text."""
    if not pdf_text:
        return ""

    # Clean repeated spaces, bullets, and long dashed/underscore dividers
    text = re.sub(r"[•●■□▪]+", " ", pdf_text)
    text = re.sub(r"[-_=*]{4,}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Split into sentence-like chunks
    sentences = re.split(r"(?<=[.!?])\s+", text)
    good = []
    total_len = 0

    for s in sentences:
        s_clean = s.strip()
        if len(s_clean) < 35:
            continue
        if any(re.search(pat, s_clean, re.I) for pat in NOISE_LINE_PATTERNS):
            continue
        # Skip government file-number / reference headers (e.g. KSEAB/DPIE/KSQ2(MISC)/3/2026...)
        if s_clean.count("/") >= 4 and len(s_clean) < 120:
            continue
        # Skip strings with too few real alphabetic words (codes/addresses)
        words = re.findall(r"[A-Za-z]{3,}", s_clean)
        if len(words) < 6:
            continue
        # Skip chunks dominated by non-ASCII/garbled font glyphs
        ascii_letters = sum(1 for ch in s_clean if "a" <= ch.lower() <= "z")
        if ascii_letters < max(15, int(len(s_clean) * 0.45)):
            continue
        good.append(s_clean)
        total_len += len(s_clean)
        if total_len >= max_chars or len(good) >= 2:
            break

    excerpt = " ".join(good).strip()
    if len(excerpt) > max_chars:
        excerpt = excerpt[: max_chars - 3].rsplit(" ", 1)[0] + "..."
    return excerpt


def build_summary(item: dict, pdf_info: Dict, category: str) -> Dict:
    """
    Create a strictly factual description without inventing details.
    Returns {"summary": str, "content_verified": bool, "verification_note": str}.
    """
    title = item["title"]
    sub_board = item.get("sub_board") or item["board"]
    has_pdf = bool(item.get("pdf_url"))

    if pdf_info and pdf_info.get("verified") and pdf_info.get("text"):
        excerpt = _extract_factual_excerpt(pdf_info["text"])
        ext_name = pdf_info.get("extractor") or "PDF"
        if excerpt:
            return {
                "summary": excerpt,
                "content_verified": True,
                "verification_note": f"Verified from official PDF via {ext_name} ({pdf_info.get('page_count', 1)} page(s))",
            }
        return {
            "summary": f"Official {category.lower()} notice published by {sub_board}: {title}. Open the official PDF for full details.",
            "content_verified": True,
            "verification_note": f"PDF text extracted via {ext_name} (non-prose/table format; see official PDF)",
        }

    if has_pdf:
        err = (pdf_info or {}).get("error", "PDF text extraction unavailable")
        return {
            "summary": (
                f"Official {category.lower()} notification published by {sub_board}: {title}. "
                f"Content not yet verified automatically ({err}). Please open the official PDF."
            ),
            "content_verified": False,
            "verification_note": f"Content not yet verified ({err})",
        }

    return {
        "summary": (
            f"Official {category.lower()} update listed by {sub_board}: {title}. "
            f"Refer to the official notification link for complete details."
        ),
        "content_verified": False,
        "verification_note": "Listed on official portal (no downloadable PDF text verified)",
    }


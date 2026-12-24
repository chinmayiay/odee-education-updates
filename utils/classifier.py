"""Rule-based student relevance filter, class detector, and category classifier.

Strict accuracy rules:
- Never classify an update as Class 10 unless the official title or verified PDF text supports it.
- Include ALL applicable classes when an announcement mentions multiple classes.
- Filter out administrative noise (tenders, quotations, staff recruitment, office memos).
"""

import re
from typing import Dict, List, Tuple

# Clearly non-student administrative/procurement terms to exclude
EXCLUDE_PATTERNS = [
    r"\be-?tender\b",
    r"\binviting\s+quotation",
    r"\bquotation\s+for\b",
    r"\bhiring\s+of\s+vehicles\b",
    r"\bworking\s+lunch\b",
    r"\bcoffee\s*/?\s*tea\b",
    r"\bair\s*conditioner",
    r"\b80\s*gsm\s*a4\b",
    r"\bpaper(?:s)?\s+supply\b",
    r"\blegal\s+consultant",
    r"\bcontract\s+basis\b",
    r"\bpromotion\s+to\s+lecturer\b",
    r"\btransfer\s+of\s+(?:teachers|staff|lecturers)",
    r"\brecruitment\s+of\b",
    r"\bfund\s+release\b",
    r"\bsethubandha\s+visit\s+format\b",
    r"\bcc\s*tv\s+surveillance\s+systems?\b",
    r"\bnot\s+seeded\s*&?\s*rejected\b",
    r"\bcamp\s+custodian\b",
    r"\bevaluators?\s+registration\b",
    r"\bsupply\s+of\s+(?:stationery|furniture|computers|toner)\b",
    r"\bnew\s+school\s+code\b",
    r"\bbidding\b",
    r"\bprocurement\b",
]

# Student-relevant keywords (at least one should match if not already from a purely student circular page)
STUDENT_INCLUDE_PATTERNS = [
    r"\bexam(?:ination)?\b",
    r"\btime\s*-?\s*table\b",
    r"\bdate\s*-?\s*sheet\b",
    r"\bschedule\b",
    r"\bsyllabus\b",
    r"\bcurriculum\b",
    r"\bblue\s*print\b",
    r"\bmodel\s+question\b",
    r"\bspecimen\s+question\b",
    r"\bsample\s+paper\b",
    r"\bprevious\s+year\b",
    r"\bquestion\s+paper\b",
    r"\banswer\s+key\b",
    r"\bhall\s*ticket\b",
    r"\badmit\s*card\b",
    r"\badmission\s*ticket\b",
    r"\bregistration\b",
    r"\bloc\b",
    r"\bresult(?:s)?\b",
    r"\bre-?evaluation\b",
    r"\bre-?totalling\b",
    r"\bsupplementary\b",
    r"\bimprovement\b",
    r"\bpractical\b",
    r"\binternal\s+assessment\b",
    r"\bproject\s+work\b",
    r"\battendance\b",
    r"\bfee(?:s)?\b",
    r"\bchallan\b",
    r"\bscholarship\b",
    r"\bnmms\b",
    r"\bntse\b",
    r"\bolympiad\b",
    r"\bquiz\b",
    r"\bcompetition\b",
    r"\bexhibition\b",
    r"\bchallenge\b",
    r"\bexpression\s+series\b",
    r"\bscience\s+challenge\b",
    r"\bcalendar\b",
    r"\bsummative\s+assessment\b",
    r"\bsa-?[12]\b",
    r"\bpreparatory\b",
    r"\bcwsn\b",
    r"\bstudent(?:s)?\b",
    r"\bcandidate(?:s)?\b",
    r"\bsslc\b",
    r"\bpuc\b",
    r"\bicse\b",
    r"\bisc\b",
    r"\bbagless\s+day\b",
    r"\bsambhrama\s+shanivara\b",
    r"\bvalue\s+education\b",
    r"\blearning\s+outcome",
    r"\bscheme\s+of\s+studies\b",
    r"\bthree[\s-]language\b",
    r"\bdrawing\s+grade\b",
    r"\bmarks\s+bifurcation\b",
    r"\bveer\s+baal\s+diwas\b",
    r"\bconstitution\s+day\b",
    r"\bsports\b",
    r"\bassessment\b",
    r"\bsubject\b",
    r"\bboard\b",
]

# Category rules ordered by specificity (14 categories from requirements)
CATEGORY_RULES: List[Tuple[str, List[str]]] = [
    ("Timetable & Date Sheet", [r"\btime\s*-?\s*table\b", r"\bdate\s*-?\s*sheet\b", r"\bexam(?:ination)?\s+schedule\b"]),
    ("Hall Tickets & Registration", [r"\bhall\s*tickets?\b", r"\badmit\s*cards?\b", r"\badmission\s*tickets?\b", r"\bregistration\b", r"\bloc\b", r"\bchallan\b", r"\bexam\s+fee\b", r"\bfee\s+(?:payment|enhancement|hike|revision)\b"]),
    ("Results & Supplementary", [r"\bresult(?:s)?\b", r"\bre-?evaluation\b", r"\bre-?totalling\b", r"\bsupplementary\b", r"\bimprovement\s+exam\b", r"\bkey\s+answer\s+objection\b"]),
    ("Syllabus Changes", [r"\bsyllabus\b", r"\bcurriculum\b", r"\bscheme\s+of\s+studies\b", r"\bthree[\s-]language\b", r"\bthird\s+language\b"]),
    ("Blueprint & Model Papers", [r"\bblue\s*print\b", r"\bmodel\s+question\b", r"\bspecimen\s+question\b", r"\bmarks\s+bifurcation\b", r"\bformat\s+of\s+the\s+question\s+paper\b"]),
    ("Sample & Previous Year Papers", [r"\bsample\s+paper\b", r"\bprevious\s+year\b", r"\bquestion\s+bank\b"]),
    ("Practical Examination Guidelines", [r"\bpractical\s+exam", r"\bproject\s+work\b", r"\binternal\s+assessment\b", r"\bsop\s+for\s+conduct\s+of\s+practical\b"]),
    ("Scholarship Notifications", [r"\bscholarship\b", r"\bnmms\b", r"\bntse\b", r"\bstipend\b", r"\be-?kyc\b.*\bdbt\b"]),
    ("Student Competitions & Programmes", [r"\bolympiad\b", r"\bquiz\b", r"\bcompetition\b", r"\bexhibition\b", r"\bchallenge\b", r"\bexpression\s+series\b", r"\bworkshop\b", r"\bsports\s+events?\b", r"\bveer\s+baal\s+diwas\b", r"\bconstitution\s+day\b", r"\bsundays\s+on\s+cycle\b", r"\bbagless\s+day\b", r"\bsambhrama\s+shanivara\b"]),
    ("School Academic Calendar", [r"\bacademic\s+calendar\b", r"\bholiday(?:s)?\s+list\b", r"\bannual\s+calendar\b", r"\bschool\s+calendar\b"]),
    ("Government Education Announcements", [r"\bgovernment\s+order\b", r"\bministry\s+of\s+education\b", r"\bdraft\s+policy\b", r"\bne(?:p|cf)\b", r"\bstate\s+government\b"]),
    ("Examination Instructions & Circulars", [r"\battendance\s+requirements?\b", r"\bcwsn\b", r"\binstructions?\s+(?:to|for)\s+candidates\b", r"\bexamination\s+bye-?laws?\b", r"\bexemptions?\b", r"\bpreparatory\s+exam\b", r"\bsummative\s+assessment\b", r"\bassessment\s+circular\b"]),
    ("Examination Notifications", [r"\bexam(?:ination)?\s+notification\b", r"\bexam(?:ination)?\b", r"\bdrawing\s+grade\b", r"\barabic\s+exam\b", r"\bcommerce\s+exam\b", r"\bcomputer\s+education\s+exam\b"]),
]


def is_student_relevant(title: str, pdf_text: str = "", source_name: str = "") -> Tuple[bool, str]:
    """
    Determine whether an official update is relevant to students/parents/academic tracking.
    Returns (is_relevant, reason).
    """
    title_l = title.lower()
    for pat in EXCLUDE_PATTERNS:
        if re.search(pat, title_l):
            return False, f"Excluded admin/non-student pattern: {pat}"

    # Check title first (strongest signal), then short snippet of PDF text
    combined = f"{title_l} {pdf_text[:600].lower()}"
    for pat in STUDENT_INCLUDE_PATTERNS:
        if re.search(pat, combined):
            return True, "Matched student/academic keyword"

    # Official exam/circular pages are generally relevant unless excluded above
    if any(k in source_name.lower() for k in ("examination circular", "exam time table", "cisce circulars")):
        return True, "From official examination/circular listing"

    return False, "No student-related keywords detected"


def detect_classes(board: str, title: str, pdf_text: str = "") -> List[str]:
    """
    Conservatively detect ALL explicitly referenced classes.
    NEVER assumes Class 10 unless the official title or verified PDF text supports it.
    """
    # Use title primarily; supplement with PDF opening slice if title is vague
    primary = title
    secondary = pdf_text[:800] if pdf_text else ""
    found: List[str] = []

    def _add(label: str):
        if label not in found:
            found.append(label)

    def _scan_text(txt: str):
        t = txt.lower()

        # Check explicit numeric ranges like "Class 4-10", "Classes 6 to 10", "6, 7, 8 and 9th"
        if re.search(r"\b(?:classes?|class|std\.?|standard)\s*4\s*[-–to]+\s*10\b", t):
            for c in ("Class 6", "Class 7", "Class 8", "Class 9", "Class 10"):
                _add(c)
        if re.search(r"\b6\s*,\s*7\s*,\s*8\s*(?:and|&)\s*9(?:th)?\b", t):
            for c in ("Class 6", "Class 7", "Class 8", "Class 9"):
                _add(c)
        range_m = re.search(r"\b(?:classes?|std\.?)\s*(?:vi|6)(?:th)?\s*(?:-|–|to)\s*(?:xii|12)(?:th)?\b", t)
        if range_m:
            _add("Classes 6–12")
        range_m2 = re.search(r"\b(?:classes?|std\.?)\s*(?:vi|6)(?:th)?\s*(?:-|–|to)\s*(?:x|10)(?:th)?\b", t)
        if range_m2:
            _add("Classes 6–10")
        range_m3 = re.search(r"\b(?:classes?|std\.?)\s*(?:ix|9)(?:th)?\s*(?:-|–|to)\s*(?:xii|12)(?:th)?\b", t)
        if range_m3:
            _add("Classes 9–12")

        # Individual class checks (both Arabic & Roman numerals)
        # Careful word boundaries so "IX" doesn't match inside words, "X" inside "exam", etc.
        if re.search(r"\bclass(?:es)?\s*(?:vi|6)(?:th)?\b|\b6th\s+(?:std|standard|class)\b", t):
            _add("Class 6")
        if re.search(r"\bclass(?:es)?\s*(?:vii|7)(?:th)?\b|\b7th\s+(?:std|standard|class)\b", t):
            _add("Class 7")
        if re.search(r"\bclass(?:es)?\s*(?:viii|8)(?:th)?\b|\b8th\s+(?:std|standard|class)\b|\bnmms\b", t):
            _add("Class 8")
        if re.search(r"\bclass(?:es)?\s*(?:ix|9)(?:th)?\b|\b9th\s+(?:std|standard|class)\b|\bclasses?\s+ix\s+and\s+xi\b", t):
            _add("Class 9")

        # Class 10 / SSLC / ICSE (STRICT evidence required)
        if (
            re.search(r"\bclass(?:es)?\s*(?:x|10)(?:th)?\b(?!\s*i)", t)
            or re.search(r"\b10th\s+(?:std|standard|class)\b", t)
            or re.search(r"\bsslc\b", t)
            or (board == "ICSE / ISC" and re.search(r"\bicse\b", t))
        ):
            _add("SSLC (Class 10)" if board == "Karnataka" else ("ICSE (Class 10)" if board == "ICSE / ISC" else "Class 10"))

        # Class 11 / 1st PUC
        if (
            re.search(r"\bclass(?:es)?\s*(?:xi|11)(?:th)?\b(?!\s*i)", t)
            or re.search(r"\b11th\s+(?:std|standard|class)\b", t)
            or re.search(r"\bclasses?\s+ix\s+and\s+xi\b", t)
            or re.search(r"\b(?:1st|i|first)\s*pu(?:c)?\b", t)
        ):
            _add("1st PUC (Class 11)" if board == "Karnataka" else "Class 11")

        # Class 12 / 2nd PUC / ISC
        if (
            re.search(r"\bclass(?:es)?\s*(?:xii|12)(?:th)?\b", t)
            or re.search(r"\b12th\s+(?:std|standard|class)\b", t)
            or re.search(r"\b(?:x|10)\s*(?:and|&|/|,)\s*(?:xii|12)\b", t)
            or re.search(r"\b(?:2nd|ii|second)\s*pu(?:c)?\b", t)
            or (board == "ICSE / ISC" and re.search(r"\bisc\b", t))
        ):
            _add("2nd PUC (Class 12)" if board == "Karnataka" else ("ISC (Class 12)" if board == "ICSE / ISC" else "Class 12"))

    _scan_text(primary)
    # If the title didn't state a class, check verified PDF text header
    if not found and secondary:
        _scan_text(secondary)

    # Secondary check: "ICSE and ISC" in title
    if board == "ICSE / ISC":
        tl = primary.lower()
        if "icse" in tl and "ICSE (Class 10)" not in found:
            _add("ICSE (Class 10)")
        if re.search(r"\bisc\b", tl) and "ISC (Class 12)" not in found:
            _add("ISC (Class 12)")

    if not found:
        return ["Not specified (check official notice)"]

    return found


def classify_category(title: str, pdf_text: str = "") -> str:
    """Assign the best matching category from the 14 ODEE categories."""
    title_l = title.lower()
    # First pass: match title (highest precision)
    for category, patterns in CATEGORY_RULES:
        for pat in patterns:
            if re.search(pat, title_l):
                return category

    # Second pass: check verified PDF excerpt if title is generic
    if pdf_text:
        pdf_l = pdf_text[:800].lower()
        for category, patterns in CATEGORY_RULES:
            for pat in patterns:
                if re.search(pat, pdf_l):
                    return category

    return "Important Academic Announcements"


def enrich_classification(item: dict, pdf_text: str = "") -> Dict:
    """Return classification metadata dict for a notification item."""
    relevant, relevance_reason = is_student_relevant(
        item["title"],
        pdf_text=pdf_text,
        source_name=item.get("source_name", ""),
    )
    classes = detect_classes(item["board"], item["title"], pdf_text=pdf_text)
    category = classify_category(item["title"], pdf_text=pdf_text)
    return {
        "is_student_relevant": relevant,
        "relevance_reason": relevance_reason,
        "classes": classes,
        "classes_display": ", ".join(classes),
        "category": category,
    }


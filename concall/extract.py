"""Stage 2: PDF to clean, readable text."""
import logging
import re
from collections import Counter
from datetime import datetime

import pdfplumber

log = logging.getLogger("extract")

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
SPEAKER = re.compile(r"^([A-Z][A-Za-z.'\- ]{1,40}):(\s|$)")


def column_split(page, words):
    """x position of a two-column gutter, or None for a normal page."""
    if len(words) < 80:
        return None
    for offset in range(0, 61, 5):
        for x in (page.width / 2 - offset, page.width / 2 + offset):
            crossing = sum(w["x0"] < x < w["x1"] for w in words)
            left = sum(w["x1"] <= x for w in words) / len(words)
            if crossing <= len(words) * 0.005 and 0.35 < left < 0.65:
                return x
    return None


def page_lines(page):
    words = page.extract_words()
    split = column_split(page, words)
    if split is None:
        text = page.extract_text() or ""
    else:
        halves = ((0, 0, split, page.height), (split, 0, page.width, page.height))
        text = "\n".join(page.crop(box).extract_text() or "" for box in halves)
    return [line.strip() for line in text.splitlines() if line.strip()]


def ocr_lines(page):
    try:
        import pytesseract
        text = pytesseract.image_to_string(page.to_image(resolution=200).original)
    except Exception as exc:  # tesseract not installed
        log.warning("OCR unavailable: %s", exc)
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def strip_furniture(pages):
    """Drop page numbers and headers/footers that repeat on most pages."""
    def key(line):
        return re.sub(r"\d+", "#", line.lower())

    edges = Counter()
    for lines in pages:
        edges.update({key(l) for l in lines[:3] + lines[-3:]})
    repeated = {k for k, n in edges.items() if len(pages) >= 3 and n >= len(pages) * 0.6}

    cleaned = []
    for lines in pages:
        keep = []
        for i, line in enumerate(lines):
            at_edge = i < 3 or i >= len(lines) - 3
            if at_edge and ((key(line) in repeated and len(line) <= 100)
                            or re.fullmatch(r"(page\s*)?\d+(\s*(of|/)\s*\d+)?", line, re.I)):
                continue
            keep.append(line)
        cleaned.append(keep)
    return cleaned


def join_lines(lines):
    """Re-flow wrapped lines; each speaker turn starts a new paragraph."""
    paragraphs, current = [], ""
    for line in lines:
        if SPEAKER.match(line) or len(current) > 1200 and current.rstrip().endswith((".", "?")):
            if current:
                paragraphs.append(current)
            current = line
        else:
            current = f"{current} {line}".strip()
    if current:
        paragraphs.append(current)
    return "\n\n".join(paragraphs)


def extract_text(pdf_path) -> str:
    with pdfplumber.open(pdf_path) as pdf:
        pages = []
        for page in pdf.pages:
            lines = page_lines(page)
            if len(" ".join(lines)) < 100:  # scanned / image-only page
                lines = ocr_lines(page) or lines
            pages.append(lines)
    return join_lines([line for page in strip_furniture(pages) for line in page])


def looks_like_transcript(text: str) -> bool:
    """Reject cover letters, schedules and presentations that slipped past stage 1."""
    turns = sum(bool(SPEAKER.match(p)) for p in text.split("\n\n"))
    return len(text.split()) >= 1500 and (turns >= 6 or "moderator" in text.lower())


def metadata(text: str) -> dict:
    """Quarter and call date as stated in the document; None when not stated."""
    head = text[:12000]
    quarter = None
    match = re.search(r"\bQ([1-4])\s*(?:and\s+\w+\s+|&\s*\w+\s+)?(?:of\s+)?FY\s*[’' ]?(\d{4}|\d{2})(?:\s*-\s*(\d{2}))?",
                      head, re.I)
    if match:
        year = match.group(3) or match.group(2)[-2:]
        quarter = f"Q{match.group(1)} FY{year}"

    call_date = None
    # the cover letter has its own date, so prefer the date next to the call wording
    anchor = re.search(r"(?:conference call|earnings call|transcript)", head, re.I)
    for source in (head[anchor.start():] if anchor else head, head):
        found = re.search(rf"({MONTHS})\s+(\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s+(20\d\d)", source)
        if found:
            call_date = datetime.strptime(" ".join(found.groups()), "%B %d %Y").date().isoformat()
            break
        found = re.search(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTHS})\s*,?\s+(20\d\d)", source)
        if found:
            call_date = datetime.strptime(" ".join(found.groups()), "%d %B %Y").date().isoformat()
            break
    return {"quarter": quarter, "call_date": call_date}

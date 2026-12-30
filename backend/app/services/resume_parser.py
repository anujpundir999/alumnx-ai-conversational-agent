"""In-memory PDF/DOCX resume parser with deterministic regex PII redaction."""

import io
import re
from dataclasses import dataclass

from docx import Document
from pypdf import PdfReader

from app.core.config import get_settings

# Regex patterns for PII redaction (zero raw resume persistence)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

# Matches +91 98765 43210, (555) 123-4567, 9876543210, +1-202-555-0192, etc.
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{2,5}\)?[\s.\-])?\d{3,5}[\s.\-]?\d{4,6}(?!\w)"
)

# Matches explicit "Address: ..." labels or street/flat/sector lines + 6-digit Indian/5-digit US zip
ADDRESS_LABEL_RE = re.compile(
    r"(?im)^(?:permanent\s+|current\s+|residential\s+|home\s+)?address\s*[:\-]\s*.+$"
)
STREET_LINE_RE = re.compile(
    r"(?i)\b(?:\d{1,4}[A-Za-z]?(?:/\d+)?[\s,]+(?:[A-Za-z0-9.]+\s+){0,4}"
    r"(?:street|st\.?|road|rd\.?|avenue|ave\.?|boulevard|blvd\.?|lane|ln\.?|drive|dr\.?|"
    r"nagar|colony|enclave|sector|block|apartment|apt\.?|flat|floor|cross|main))\b[^\n,]*"
)
PINCODE_RE = re.compile(r"(?i)(?:pin(?:\s*code)?|zip(?:\s*code)?)\s*[:\-]?\s*\d{5,6}\b")


@dataclass(frozen=True)
class ParsedResume:
    """Sanitized resume extraction result (holds NO unredacted contact info)."""

    filename: str
    file_type: str
    redacted_text: str
    redaction_counts: dict[str, int]
    page_count: int
    char_count: int


def _looks_like_phone_number(match_text: str) -> bool:
    digits = re.sub(r"\D", "", match_text)
    # Guard against redacting years ("2023-2026"), GPA, or short IDs
    if len(digits) < 10 or len(digits) > 15:
        return False
    # Ignore pure year ranges like "2020-2024" (only 8 digits, already filtered above)
    return True


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    """Strip emails, phone numbers, and street addresses deterministically."""
    counts = {"emails": 0, "phones": 0, "addresses": 0}

    def email_repl(_: re.Match[str]) -> str:
        counts["emails"] += 1
        return "[REDACTED_EMAIL]"

    redacted = EMAIL_RE.sub(email_repl, text)

    def phone_repl(match: re.Match[str]) -> str:
        raw = match.group(0)
        if not _looks_like_phone_number(raw):
            return raw
        counts["phones"] += 1
        return "[REDACTED_PHONE]"

    redacted = PHONE_RE.sub(phone_repl, redacted)

    def addr_repl(_: re.Match[str]) -> str:
        counts["addresses"] += 1
        return "[REDACTED_ADDRESS]"

    redacted = ADDRESS_LABEL_RE.sub(addr_repl, redacted)
    redacted = STREET_LINE_RE.sub(addr_repl, redacted)
    redacted = PINCODE_RE.sub(addr_repl, redacted)

    # Collapse excessive blank lines after redaction
    redacted = re.sub(r"\n{3,}", "\n\n", redacted).strip()
    return redacted, counts


def _extract_pdf_bytes(file_bytes: bytes) -> tuple[str, int]:
    buffer = io.BytesIO(file_bytes)
    reader = PdfReader(buffer)
    pages_text: list[str] = []
    for page in reader.pages:
        content = page.extract_text() or ""
        if content.strip():
            pages_text.append(content.strip())
    return "\n\n".join(pages_text), len(reader.pages)


def _extract_docx_bytes(file_bytes: bytes) -> tuple[str, int]:
    buffer = io.BytesIO(file_bytes)
    doc = Document(buffer)
    parts: list[str] = []

    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text.strip())

    for table in doc.tables:
        for row in table.rows:
            row_cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    # DOCX has no fixed pagination without rendering; approximate as 1 page per ~3000 chars
    joined = "\n".join(parts)
    est_pages = max(1, (len(joined) + 2999) // 3000)
    return joined, est_pages


def parse_and_redact_resume(
    file_bytes: bytes,
    filename: str,
    max_size_bytes: int | None = None,
) -> ParsedResume:
    """Parse PDF/DOCX strictly in-memory and strip PII before LLM processing.

    Raises:
        ValueError: On unsupported file format, empty content, or oversized upload.
    """
    settings = get_settings()
    limit = settings.max_resume_size_bytes if max_size_bytes is None else max_size_bytes

    if not file_bytes:
        raise ValueError("Uploaded resume file is empty.")
    if len(file_bytes) > limit:
        raise ValueError(
            f"Resume exceeds maximum allowed size of {limit // (1024 * 1024)} MB."
        )

    lower_name = (filename or "").lower().strip()
    if lower_name.endswith(".pdf"):
        file_type = "pdf"
        raw_text, page_count = _extract_pdf_bytes(file_bytes)
    elif lower_name.endswith(".docx"):
        file_type = "docx"
        raw_text, page_count = _extract_docx_bytes(file_bytes)
    else:
        raise ValueError("Unsupported file format. Please upload a PDF or DOCX resume.")

    if not raw_text or len(raw_text.strip()) < 30:
        raise ValueError(
            "Could not extract readable text from this resume. "
            "Please upload a text-based PDF or DOCX (not a scanned image)."
        )

    redacted_text, redaction_counts = redact_pii(raw_text)
    # Truncate extremely long CVs safely so token usage stays bounded
    if len(redacted_text) > 12000:
        redacted_text = redacted_text[:12000]

    return ParsedResume(
        filename=filename,
        file_type=file_type,
        redacted_text=redacted_text,
        redaction_counts=redaction_counts,
        page_count=page_count,
        char_count=len(redacted_text),
    )

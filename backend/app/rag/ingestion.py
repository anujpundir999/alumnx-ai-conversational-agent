"""Header-aware recursive chunking and ChromaDB ingestion for Alumnx KB PDF."""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from pypdf import PdfReader

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Top-level numbered section headers observed in KNOWLDEGE_BASE_ALUMNX.pdf
TOP_LEVEL_SECTION_RE = re.compile(
    r"^(1|2|3|4|5|6)\.\s+"
    r"(About Alumnx AI Labs|"
    r"About Vijender Pochampally|"
    r"Our programs and curriculum|"
    r"AI and ML career advice|"
    r"Projects and success stories|"
    r"FDE Talent Hunt)\s*$",
    re.IGNORECASE,
)

# Repeating PDF running headers/footers to strip before chunking
NOISE_LINE_PATTERNS = [
    re.compile(r"^ALUMNX\s+AI\s+LABS\s+Company\s+and\s+Program\s+Overview$", re.IGNORECASE),
    re.compile(r"^alumnx\.com\s*[·•]\s*support@alumnx\.com.*$", re.IGNORECASE),
    re.compile(r"^Page\s+\d+$", re.IGNORECASE),
]

TARGET_TOKENS = 420  # Midpoint of approved 350-500 token window
MAX_TOKENS = 500
OVERLAP_TOKENS = 65  # ~15% overlap (50-75 tokens)
# Approximate token count for English technical text: 1 token ~= 0.75 words
WORDS_PER_TOKEN = 0.75


@dataclass(frozen=True)
class KBChunk:
    """Single section-tagged Knowledge Base chunk."""

    chunk_id: str
    section: str
    text: str
    page_start: int
    page_end: int
    token_estimate: int

    def to_metadata(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "token_estimate": self.token_estimate,
        }


def _estimate_tokens(text: str) -> int:
    words = len(text.split())
    return max(1, int(round(words / WORDS_PER_TOKEN)))


def _clean_pdf_page_text(raw_text: str) -> str:
    """Normalize pypdf whitespace/word-wrap quirks and drop running headers/footers."""
    if not raw_text:
        return ""

    # Normalize non-breaking spaces and collapse repeated intra-line spaces
    text = raw_text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")

    raw_lines: list[str] = []
    for line in text.split("\n"):
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if not cleaned:
            raw_lines.append("")
            continue
        if any(pat.match(cleaned) for pat in NOISE_LINE_PATTERNS):
            continue
        # Fix hyphenated line-break artifacts like "Hyderabad- based" -> "Hyderabad-based"
        cleaned = re.sub(r"([A-Za-z0-9])-\s+([A-Za-z])", r"\1-\2", cleaned)
        raw_lines.append(cleaned)

    # Rejoin pypdf single-word/fragment broken lines into proper paragraphs
    merged: list[str] = []
    buffer: list[str] = []

    def flush_buffer() -> None:
        if buffer:
            merged.append(" ".join(buffer))
            buffer.clear()

    for line in raw_lines:
        if not line:
            flush_buffer()
            continue
        if TOP_LEVEL_SECTION_RE.match(line):
            flush_buffer()
            merged.append(line)
            continue
        if line.startswith("•") or re.match(r"^\d+\.\s+[A-Z]", line):
            flush_buffer()
            buffer.append(line)
            continue
        if not buffer:
            buffer.append(line)
            continue

        prev = buffer[-1]
        # Start a new line if previous ended with sentence punctuation and next looks like a header/new item
        if len(prev) > 80 and prev.endswith((".", "!", "?", ":")) and line[0].isupper():
            flush_buffer()
            buffer.append(line)
        else:
            buffer.append(line)

    flush_buffer()
    return "\n\n".join(merged)


def parse_pdf_into_sections(pdf_path: str | Path) -> list[tuple[str, int, int, str]]:
    """Parse the Alumnx KB PDF into (section_title, page_start, page_end, text) tuples."""
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"Knowledge Base PDF not found at: {path}")

    reader = PdfReader(str(path))
    sections: list[tuple[str, int, int, str]] = []

    current_section = "About Alumnx AI Labs"
    current_start = 1
    current_end = 1
    current_blocks: list[str] = []

    # Skip page 1 (cover + table of contents) when content begins on page 2
    start_page_idx = 2 if len(reader.pages) > 1 else 1
    for page_num in range(start_page_idx, len(reader.pages) + 1):
        raw = reader.pages[page_num - 1].extract_text() or ""
        cleaned = _clean_pdf_page_text(raw)
        if not cleaned:
            continue

        blocks = [b.strip() for b in cleaned.split("\n\n") if b.strip()]
        for block in blocks:
            match = TOP_LEVEL_SECTION_RE.match(block)
            if match:
                if current_blocks:
                    sections.append(
                        (
                            current_section,
                            current_start,
                            current_end,
                            "\n\n".join(current_blocks),
                        )
                    )
                    current_blocks = []
                # Clean canonical title (strip leading "1. ")
                current_section = match.group(2).strip()
                current_start = page_num
                current_end = page_num
            else:
                if not current_blocks:
                    current_start = page_num
                current_blocks.append(block)
                current_end = page_num

    if current_blocks:
        sections.append(
            (current_section, current_start, current_end, "\n\n".join(current_blocks))
        )

    return sections


def _split_long_paragraph(paragraph: str, max_words: int) -> list[str]:
    """Split an oversized paragraph along sentence boundaries."""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph.strip())
    units: list[str] = []
    current: list[str] = []
    current_words = 0

    for sentence in sentences:
        s_words = len(sentence.split())
        if current and current_words + s_words > max_words:
            units.append(" ".join(current))
            current = [sentence]
            current_words = s_words
        else:
            current.append(sentence)
            current_words += s_words
    if current:
        units.append(" ".join(current))
    return units


def chunk_sections(
    sections: list[tuple[str, int, int, str]],
    target_tokens: int = TARGET_TOKENS,
    max_tokens: int = MAX_TOKENS,
    overlap_tokens: int = OVERLAP_TOKENS,
) -> list[KBChunk]:
    """Apply header-aware recursive chunking with ~15% token overlap."""
    target_words = max(80, int(target_tokens * WORDS_PER_TOKEN))
    max_words = max(target_words, int(max_tokens * WORDS_PER_TOKEN))
    overlap_words = max(20, int(overlap_tokens * WORDS_PER_TOKEN))

    chunks: list[KBChunk] = []

    for section_idx, (section_title, page_start, page_end, body) in enumerate(sections, 1):
        paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
        units: list[str] = []
        for para in paragraphs:
            if len(para.split()) > max_words:
                units.extend(_split_long_paragraph(para, max_words))
            else:
                units.append(para)

        current_words_buf: list[str] = []
        chunk_idx = 0

        def emit_chunk(words_list: list[str]) -> None:
            nonlocal chunk_idx
            text = " ".join(words_list).strip()
            if not text:
                return
            chunk_idx += 1
            slug = re.sub(r"[^a-z0-9]+", "_", section_title.lower()).strip("_")
            chunk_id = f"sec{section_idx}_{slug}_{chunk_idx}"
            # Prefix section header softly so embeddings and BM25 strongly bind facts to section
            tagged_text = f"[Section: {section_title}]\n{text}"
            chunks.append(
                KBChunk(
                    chunk_id=chunk_id,
                    section=section_title,
                    text=tagged_text,
                    page_start=page_start,
                    page_end=page_end,
                    token_estimate=_estimate_tokens(tagged_text),
                )
            )

        for unit in units:
            u_words = unit.split()
            if current_words_buf and len(current_words_buf) + len(u_words) > target_words:
                emit_chunk(current_words_buf)
                # Keep trailing ~15% overlap
                current_words_buf = current_words_buf[-overlap_words:]
            current_words_buf.extend(u_words)

        if current_words_buf:
            emit_chunk(current_words_buf)

    return chunks


def get_chroma_collection(persist_dir: str | None = None, collection_name: str | None = None):
    """Open (or create) the embedded persistent ChromaDB collection."""
    settings = get_settings()
    target_dir = Path(persist_dir or settings.chroma_persist_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(
        path=str(target_dir),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    return client.get_or_create_collection(
        name=collection_name or settings.chroma_collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def build_kb_chunks(pdf_path: str | Path | None = None) -> list[KBChunk]:
    """Parse and chunk the Alumnx KB PDF without touching ChromaDB."""
    settings = get_settings()
    sections = parse_pdf_into_sections(pdf_path or settings.kb_pdf_path)
    return chunk_sections(sections)


def ingest_kb_to_chroma(
    pdf_path: str | Path | None = None,
    persist_dir: str | None = None,
    collection_name: str | None = None,
    force_reindex: bool = False,
) -> list[KBChunk]:
    """Index Alumnx KB chunks into embedded ChromaDB (idempotent by default)."""
    chunks = build_kb_chunks(pdf_path)
    collection = get_chroma_collection(persist_dir, collection_name)

    existing_count = collection.count()
    if existing_count > 0 and not force_reindex:
        logger.info("ChromaDB collection already has %d chunks; skipping reindex.", existing_count)
        return chunks

    if existing_count > 0 and force_reindex:
        existing_ids = collection.get(include=[])["ids"]
        if existing_ids:
            collection.delete(ids=existing_ids)

    collection.upsert(
        ids=[c.chunk_id for c in chunks],
        documents=[c.text for c in chunks],
        metadatas=[c.to_metadata() for c in chunks],
    )
    logger.info("Indexed %d header-aware KB chunks into ChromaDB.", len(chunks))
    return chunks


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    indexed = ingest_kb_to_chroma(force_reindex=True)
    print(f"Successfully ingested {len(indexed)} chunks across sections:")
    seen: dict[str, int] = {}
    for ch in indexed:
        seen[ch.section] = seen.get(ch.section, 0) + 1
    for sec, count in seen.items():
        print(f"  - {sec}: {count} chunk(s)")

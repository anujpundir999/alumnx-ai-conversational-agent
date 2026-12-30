"""Unit tests for Phase 3 resume parsing, PII redaction, and MCP allowlist."""

import io

import pytest
from docx import Document

from app.mcp.client import (
    ToolNotAllowedError,
    assert_tool_allowed,
    deduplicate_jobs,
)
from app.services.resume_parser import parse_and_redact_resume, redact_pii


def test_pii_redaction_strips_email_phone_address_and_preserves_years():
    sample = (
        "Jane Doe\n"
        "Email: jane.doe@example.com | Phone: +91 98765 43210\n"
        "Address: 42 MG Road, Koramangala, Bangalore, Pin: 560034\n"
        "Experience: Software Engineer (2022 - 2026)\n"
        "Skills: Python, FastAPI, LangGraph, PostgreSQL"
    )
    redacted, counts = redact_pii(sample)
    assert "jane.doe@example.com" not in redacted
    assert "98765" not in redacted
    assert "42 MG Road" not in redacted
    assert "560034" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_ADDRESS]" in redacted
    # Years and technical skills MUST stay intact
    assert "2022 - 2026" in redacted
    assert "FastAPI" in redacted
    assert counts["emails"] == 1
    assert counts["phones"] >= 1
    assert counts["addresses"] >= 1


def test_docx_in_memory_parse_and_redact():
    doc = Document()
    doc.add_paragraph("Synthetic Test Candidate")
    doc.add_paragraph("Contact: candidate@test.dev, +91 9123456789")
    doc.add_paragraph("Skills: Python, RAG, ChromaDB, Docker, Next.js")
    buf = io.BytesIO()
    doc.save(buf)

    parsed = parse_and_redact_resume(buf.getvalue(), "synthetic.docx")
    assert parsed.file_type == "docx"
    assert "candidate@test.dev" not in parsed.redacted_text
    assert "9123456789" not in parsed.redacted_text
    assert "ChromaDB" in parsed.redacted_text


def test_rejects_unsupported_extension_and_oversized_file():
    with pytest.raises(ValueError, match="Unsupported file format"):
        parse_and_redact_resume(b"hello world", "resume.txt")

    with pytest.raises(ValueError, match="maximum allowed size"):
        parse_and_redact_resume(b"x" * 200, "resume.pdf", max_size_bytes=100)


def test_mcp_allowlist_blocks_post_job_and_unknown_tools():
    assert_tool_allowed("search_jobs_by_resume")
    assert_tool_allowed("search_jobs_by_keyword")

    with pytest.raises(ToolNotAllowedError, match="explicitly blocked"):
        assert_tool_allowed("post_job")

    with pytest.raises(ToolNotAllowedError, match="not in the allowlist"):
        assert_tool_allowed("match_jobs")

    with pytest.raises(ToolNotAllowedError, match="not in the allowlist"):
        assert_tool_allowed("delete_all_jobs")


def test_deduplicate_jobs_by_link_and_title_company():
    list_a = [
        {"title": "AI Engineer", "company": "Acme", "applyLink": "https://alumnx.com/jobs/1"},
        {"title": "Backend Dev", "company": "Beta", "applyLink": "https://alumnx.com/jobs/2"},
    ]
    list_b = [
        {"title": "AI Engineer", "company": "Acme", "applyLink": "https://alumnx.com/jobs/1"},
        {"title": "ML Intern", "company": "Gamma", "applyLink": "https://alumnx.com/jobs/3"},
    ]
    deduped = deduplicate_jobs([list_a, list_b])
    assert len(deduped) == 3

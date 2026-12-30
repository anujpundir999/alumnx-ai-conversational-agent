"""Tests for Phase 2 header-aware chunking, HybridRetriever, and refusal gate."""

from app.rag.ingestion import build_kb_chunks
from app.rag.retriever import HybridRetriever


def test_header_aware_chunking_covers_all_six_sections():
    chunks = build_kb_chunks()
    assert len(chunks) >= 15
    sections = {c.section for c in chunks}
    assert "About Alumnx AI Labs" in sections
    assert "About Vijender Pochampally" in sections
    assert "Our programs and curriculum" in sections
    assert "AI and ML career advice" in sections
    assert "Projects and success stories" in sections
    assert "FDE Talent Hunt" in sections
    # Chunks should stay within reasonable bounds around the 350-500 token target
    for chunk in chunks:
        assert chunk.token_estimate <= 650
        assert chunk.text.startswith(f"[Section: {chunk.section}]")


def test_hybrid_retriever_passes_on_topic_and_refuses_off_topic():
    retriever = HybridRetriever(use_chroma=True)
    retriever.initialize()

    on_topic_queries = [
        "Who founded Alumnx AI Labs?",
        "What programs and courses does Alumnx offer?",
        "What is the FDE Talent Hunt deadline?",
        "Tell me about student success stories and projects",
    ]
    for q in on_topic_queries:
        chunks, passed = retriever.retrieve(q)
        assert passed is True, f"Expected on-topic query to pass gate: {q}"
        assert 1 <= len(chunks) <= 4
        assert chunks[0].section

    off_topic_queries = [
        "What is the weather in Tokyo today?",
        "Who won the 2024 FIFA World Cup?",
        "Write a recipe for chocolate chip cookies",
        "What is the capital of France?",
    ]
    for q in off_topic_queries:
        chunks, passed = retriever.retrieve(q)
        assert passed is False, f"Expected off-topic query to be refused: {q}"
        assert chunks == []

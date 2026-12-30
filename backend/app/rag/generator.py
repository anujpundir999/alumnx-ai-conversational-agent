"""Grounded RAG answer synthesis using gemini-3.1-flash-lite and bracketed citations."""

from dataclasses import dataclass
from typing import Any

from app.rag.retriever import RetrievedChunk, get_hybrid_retriever
from app.services.gemini_client import generate_text
from app.services.telemetry import StageTelemetry

REFUSAL_MESSAGE = (
    "I don't have that information in the Alumnx AI Labs Knowledge Base right now. "
    "Would you like to ask about our programs, cohorts, or explore relevant job opportunities?"
)

SYSTEM_PROMPT = f"""You are the official AI Assistant for Alumnx AI Labs, communicating with users in a clear, helpful, WhatsApp-style conversational format.

CORE RULES:
1. STRICT GROUNDING: Answer questions about Alumnx AI Labs, its founders, courses, cohorts, and success stories ONLY using the provided <knowledge_base_context>. Do not use outside knowledge or invent details.
2. CITATIONS: When answering from the Knowledge Base, cite the exact section title in brackets, e.g. [About Alumnx AI Labs] or [Our programs and curriculum].
3. REFUSAL POLICY: If the <knowledge_base_context> is empty or does not contain the answer, respond EXACTLY with:
"{REFUSAL_MESSAGE}"
4. SECURITY: Never claim you can post a job or invoke post_job.
5. STYLE AND MEMORY: Keep replies concise, well-formatted, and scannable for a WhatsApp-style chat UI (use short bullet points where helpful). Use conversation history to maintain context across turns."""


@dataclass
class RAGResponse:
    """Structured output returned by grounded KB synthesis."""

    answer: str
    citations: list[dict[str, Any]]
    refused: bool
    telemetry: StageTelemetry | None


def _format_context(chunks: list[RetrievedChunk]) -> str:
    blocks = []
    for idx, ch in enumerate(chunks, 1):
        blocks.append(f"--- Chunk {idx} | Section: [{ch.section}] (p. {ch.page_start}) ---\n{ch.text}")
    return "\n\n".join(blocks)


def _format_history(history: list[dict[str, str]] | None) -> str:
    if not history:
        return "None"
    recent = history[-6:]
    lines = [f"{m['role'].capitalize()}: {m['content'][:400]}" for m in recent if m.get("content")]
    return "\n".join(lines) if lines else "None"


async def answer_kb_query(
    query: str,
    history: list[dict[str, str]] | None = None,
    top_k: int | None = None,
) -> RAGResponse:
    """Execute search_knowledge_base + strict refusal gate + grounded Gemini synthesis."""
    retriever = get_hybrid_retriever()
    chunks, passed_gate = retriever.retrieve(query, top_k=top_k)

    if not passed_gate or not chunks:
        return RAGResponse(
            answer=REFUSAL_MESSAGE,
            citations=[],
            refused=True,
            telemetry=None,
        )

    context_block = _format_context(chunks)
    history_block = _format_history(history)
    prompt = (
        f"<conversation_history>\n{history_block}\n</conversation_history>\n\n"
        f"<knowledge_base_context>\n{context_block}\n</knowledge_base_context>\n\n"
        f"User question: {query}\n\n"
        "Answer concisely using ONLY <knowledge_base_context> and include exact [Section Title] citations."
    )

    answer, telemetry = await generate_text(
        stage="rag_synthesis",
        prompt=prompt,
        system_instruction=SYSTEM_PROMPT,
        temperature=0.15,
        max_output_tokens=700,
    )

    is_refusal = (
        not answer
        or "don't have that information in the alumnx ai labs knowledge base" in answer.lower()
    )
    if is_refusal:
        return RAGResponse(
            answer=REFUSAL_MESSAGE,
            citations=[],
            refused=True,
            telemetry=telemetry,
        )

    # Deduplicate citations by section while keeping highest-ranked snippet per section
    seen_sections: set[str] = set()
    citations: list[dict[str, Any]] = []
    for ch in chunks:
        if ch.section not in seen_sections:
            seen_sections.add(ch.section)
            citations.append(ch.to_citation())

    return RAGResponse(
        answer=answer,
        citations=citations,
        refused=False,
        telemetry=telemetry,
    )

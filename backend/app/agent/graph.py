"""LangGraph state machine: Intent Router -> KB RAG | Resume/Jobs | Keyword Jobs | Follow-up."""

import logging
from typing import Any, Literal, TypedDict

from langgraph.graph import END, StateGraph

from app.mcp.client import deduplicate_jobs, get_mcp_client
from app.rag.generator import answer_kb_query
from app.services.gemini_client import generate_json, generate_text
from app.services.job_reranker import rerank_jobs
from app.services.skill_extractor import extract_resume_profile
from app.services.telemetry import StageTelemetry

logger = logging.getLogger(__name__)

IntentType = Literal["kb_rag", "job_keyword", "resume_jobs", "followup"]


class AgentState(TypedDict, total=False):
    user_query: str
    history: list[dict[str, str]]
    redacted_resume_text: str | None
    resume_filename: str | None
    redaction_counts: dict[str, int] | None

    intent: IntentType
    search_keyword: str | None

    answer: str
    citations: list[dict[str, Any]]
    job_recommendations: list[dict[str, Any]]
    resume_profile: dict[str, Any] | None
    refused: bool
    warnings: list[str]
    telemetry: list[StageTelemetry]


ROUTER_SYSTEM = (
    "You are an intent classifier for the Alumnx AI Labs WhatsApp assistant. "
    "Output valid JSON only."
)

FOLLOWUP_SYSTEM = (
    "You are the official AI Assistant for Alumnx AI Labs, replying in a friendly, "
    "concise WhatsApp-style format. Answer greetings, thanks, or follow-up questions "
    "using ONLY the provided <conversation_history>. Do NOT invent Alumnx program facts, "
    "pricing, dates, founder details, or job links—if the user asks a new factual question "
    "not answered in history, invite them to ask specifically or offer to search our Knowledge Base or jobs."
)


def _format_history_compact(history: list[dict[str, str]] | None) -> str:
    if not history:
        return "None"
    lines = [
        f"{m.get('role', 'user').capitalize()}: {str(m.get('content', ''))[:400]}"
        for m in history[-6:]
    ]
    return "\n".join(lines)


async def intent_router_node(state: AgentState) -> dict[str, Any]:
    """Classify the user's request into kb_rag, job_keyword, resume_jobs, or followup."""
    telemetry = list(state.get("telemetry") or [])
    if state.get("redacted_resume_text"):
        return {"intent": "resume_jobs", "telemetry": telemetry}

    query = (state.get("user_query") or "").strip()
    history_text = _format_history_compact(state.get("history"))

    prompt = f"""Classify the latest user message into ONE intent:
- "job_keyword": user wants to find/search/browse job openings or roles (e.g., "Find AI Engineer jobs", "Any remote Python internships?", "Show backend roles").
- "followup": pure greeting ("hi", "hello"), thanks ("thank you"), goodbye, or a meta follow-up that only asks to rephrase/summarize/clarify the previous assistant reply without asking for new external/KB facts.
- "kb_rag": ANY question about Alumnx AI Labs, Vijender Pochampally, courses, programs, cohorts, fees, workshops, career advice, success stories, projects, FDE Talent Hunt, OR any factual/general-knowledge question (so our strict Knowledge Base refusal gate can handle out-of-scope questions safely).

<conversation_history>
{history_text}
</conversation_history>

Latest user message: {query}

Return JSON:
{{
  "intent": "kb_rag" | "job_keyword" | "followup",
  "search_keyword": "concise role/skill keyword ONLY if intent is job_keyword, else null"
}}"""

    try:
        raw, stage_tel = await generate_json(
            stage="intent_router",
            prompt=prompt,
            system_instruction=ROUTER_SYSTEM,
            temperature=0.0,
            max_output_tokens=160,
        )
        telemetry.append(stage_tel)
        intent_raw = str((raw or {}).get("intent") or "kb_rag").strip().lower()
        keyword = (raw or {}).get("search_keyword")
        intent: IntentType = (
            intent_raw if intent_raw in ("kb_rag", "job_keyword", "followup") else "kb_rag"
        )
        return {
            "intent": intent,
            "search_keyword": str(keyword).strip() if keyword else None,
            "telemetry": telemetry,
        }
    except Exception as exc:
        logger.warning("Intent router failed (%s); defaulting to kb_rag.", exc)
        return {"intent": "kb_rag", "search_keyword": None, "telemetry": telemetry}


def _route_by_intent(state: AgentState) -> str:
    intent = state.get("intent", "kb_rag")
    if intent == "resume_jobs":
        return "resume_jobs_node"
    if intent == "job_keyword":
        return "job_keyword_node"
    if intent == "followup":
        return "followup_node"
    return "rag_node"


async def rag_node(state: AgentState) -> dict[str, Any]:
    """Path A: Hybrid RAG + strict refusal gate + bracketed section citations."""
    telemetry = list(state.get("telemetry") or [])
    rag_res = await answer_kb_query(
        query=state.get("user_query") or "",
        history=state.get("history"),
    )
    if rag_res.telemetry is not None:
        telemetry.append(rag_res.telemetry)

    return {
        "answer": rag_res.answer,
        "citations": rag_res.citations,
        "job_recommendations": [],
        "refused": rag_res.refused,
        "telemetry": telemetry,
    }


async def job_keyword_node(state: AgentState) -> dict[str, Any]:
    """Path B1: Direct keyword job search via allowlisted MCP + LLM reranker."""
    telemetry = list(state.get("telemetry") or [])
    warnings = list(state.get("warnings") or [])
    query = (state.get("user_query") or "").strip()
    keyword = (state.get("search_keyword") or query).strip()

    mcp = get_mcp_client()
    jobs, err = await mcp.search_jobs_by_keyword(keyword, top_n=10)
    if err:
        warnings.append(err)

    deduped = deduplicate_jobs([jobs])
    recs, intro, rerank_tel = await rerank_jobs(jobs=deduped, query=query, top_n=5)
    if rerank_tel is not None:
        telemetry.append(rerank_tel)

    return {
        "answer": intro,
        "citations": [],
        "job_recommendations": [r.model_dump() for r in recs],
        "refused": False,
        "warnings": warnings,
        "telemetry": telemetry,
    }


async def resume_jobs_node(state: AgentState) -> dict[str, Any]:
    """Path B2: PII-redacted resume -> skill extractor -> allowlisted MCP -> reranker."""
    telemetry = list(state.get("telemetry") or [])
    warnings = list(state.get("warnings") or [])
    redacted_text = state.get("redacted_resume_text") or ""

    # 1. Structured profile extraction (non-PII)
    profile, ext_tel = await extract_resume_profile(redacted_text)
    telemetry.append(ext_tel)

    # 2. Two-stage allowlisted MCP job search
    mcp = get_mcp_client()
    resume_jobs, resume_err = await mcp.search_jobs_by_resume(redacted_text, top_n=10)
    if resume_err:
        warnings.append(resume_err)

    keyword_jobs: list[dict[str, Any]] = []
    if profile.target_roles:
        primary_role = profile.target_roles[0]
        kw_res, kw_err = await mcp.search_jobs_by_keyword(primary_role, top_n=6)
        if kw_err:
            warnings.append(kw_err)
        keyword_jobs = kw_res

    deduped = deduplicate_jobs([resume_jobs, keyword_jobs])

    # 3. LLM reranking & skill-gap analysis with Alumnx course upsells
    recs, intro, rerank_tel = await rerank_jobs(
        jobs=deduped,
        profile=profile,
        query=state.get("user_query"),
        top_n=5,
    )
    if rerank_tel is not None:
        telemetry.append(rerank_tel)

    return {
        "answer": intro,
        "citations": [],
        "job_recommendations": [r.model_dump() for r in recs],
        "resume_profile": profile.model_dump(),
        "refused": False,
        "warnings": warnings,
        "telemetry": telemetry,
    }


async def followup_node(state: AgentState) -> dict[str, Any]:
    """Path C: Concise conversational greetings and history-backed follow-ups."""
    telemetry = list(state.get("telemetry") or [])
    history_text = _format_history_compact(state.get("history"))
    query = state.get("user_query") or ""

    prompt = (
        f"<conversation_history>\n{history_text}\n</conversation_history>\n\n"
        f"User message: {query}\n\n"
        "Respond concisely in a friendly WhatsApp-style tone."
    )
    answer, stage_tel = await generate_text(
        stage="followup_context",
        prompt=prompt,
        system_instruction=FOLLOWUP_SYSTEM,
        temperature=0.3,
        max_output_tokens=300,
    )
    telemetry.append(stage_tel)

    return {
        "answer": answer or "Hi! How can I help you explore Alumnx AI Labs programs or jobs today?",
        "citations": [],
        "job_recommendations": [],
        "refused": False,
        "telemetry": telemetry,
    }


def build_agent_graph():
    """Compile the LangGraph state machine."""
    graph = StateGraph(AgentState)
    graph.add_node("intent_router", intent_router_node)
    graph.add_node("rag_node", rag_node)
    graph.add_node("job_keyword_node", job_keyword_node)
    graph.add_node("resume_jobs_node", resume_jobs_node)
    graph.add_node("followup_node", followup_node)

    graph.set_entry_point("intent_router")
    graph.add_conditional_edges(
        "intent_router",
        _route_by_intent,
        {
            "rag_node": "rag_node",
            "job_keyword_node": "job_keyword_node",
            "resume_jobs_node": "resume_jobs_node",
            "followup_node": "followup_node",
        },
    )
    graph.add_edge("rag_node", END)
    graph.add_edge("job_keyword_node", END)
    graph.add_edge("resume_jobs_node", END)
    graph.add_edge("followup_node", END)

    return graph.compile()


_compiled_graph = None


def get_agent_graph():
    """Return singleton compiled LangGraph agent."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_agent_graph()
    return _compiled_graph

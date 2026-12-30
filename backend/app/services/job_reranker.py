"""Two-stage LLM Job Reranker & Skill-Gap Analyzer with Alumnx course upsell."""

from typing import Any

from pydantic import BaseModel, Field

from app.rag.retriever import get_hybrid_retriever
from app.services.gemini_client import generate_json
from app.services.skill_extractor import ResumeProfile
from app.services.telemetry import StageTelemetry


class JobRecommendation(BaseModel):
    """Structured job recommendation card rendered in the WhatsApp chat UI."""

    title: str
    company: str = "Company on Alumnx"
    location: str = "India / Remote"
    work_mode: str = ""
    match_score: int = Field(ge=0, le=100, default=70)
    why_it_matches: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommended_alumnx_program: str | None = None
    apply_link: str = "https://alumnx.com/jobs"


SYSTEM_INSTRUCTION = """You are an AI Career Advisor for Alumnx AI Labs.
Rank the provided job openings for the candidate (or keyword query) and return strictly valid JSON.
CRITICAL RULES:
- Use ONLY jobs present in <candidate_jobs>. Never invent job postings or fabricate URLs.
- Copy `apply_link` verbatim from the matching job entry (default to "https://alumnx.com/jobs" only if missing).
- Recommend an Alumnx program ONLY from <alumnx_programs_context> when a genuine skill gap exists.
- Keep reasons crisp and scannable for WhatsApp-style cards."""


def _compact_jobs_for_prompt(jobs: list[dict[str, Any]], max_items: int = 12) -> list[dict[str, Any]]:
    compacted: list[dict[str, Any]] = []
    for job in jobs[:max_items]:
        if "raw_text" in job:
            compacted.append({"raw_text": str(job["raw_text"])[:5000]})
            continue
        desc = str(job.get("jobContent") or job.get("description") or job.get("snippet") or "")
        link = (
            job.get("applyLink")
            or job.get("apply_link")
            or job.get("jobUrl")
            or job.get("url")
            or job.get("link")
            or ""
        )
        compacted.append(
            {
                "title": job.get("jobTitle") or job.get("title") or "",
                "company": job.get("companyName") or job.get("company") or "",
                "location": job.get("location") or job.get("locations") or "",
                "work_mode": job.get("workMode") or job.get("work_mode") or "",
                "required_skills": job.get("requiredSkills") or job.get("skills") or [],
                "experience": job.get("experience") or job.get("minExperience") or "",
                "apply_link": link,
                "description": desc[:600],
            }
        )
    return compacted


def _get_programs_context() -> str:
    """Fetch brief grounded Alumnx program context for skill-gap course upsells."""
    try:
        retriever = get_hybrid_retriever()
        chunks, passed = retriever.retrieve("Alumnx AI programs curriculum courses cohorts", top_k=2)
        if passed and chunks:
            return "\n\n".join(c.text[:900] for c in chunks)
    except Exception:
        pass
    return "Alumnx AI Labs offers practitioner-led GenAI, RAG, Agentic AI, and Applied AI programs (alumnx.com)."


async def rerank_jobs(
    *,
    jobs: list[dict[str, Any]],
    profile: ResumeProfile | None = None,
    query: str | None = None,
    top_n: int = 5,
) -> tuple[list[JobRecommendation], str, StageTelemetry | None]:
    """Rerank deduplicated MCP jobs and attach skill-gap insights + Alumnx course links."""
    if not jobs:
        return (
            [],
            "I couldn't find active matching openings on the Alumnx jobs board right now. "
            "Try broadening your target role or check back on https://alumnx.com/jobs.",
            None,
        )

    compact = _compact_jobs_for_prompt(jobs)
    programs_ctx = _get_programs_context()

    if profile is not None:
        candidate_ctx = (
            f"Candidate Skills: {', '.join(profile.skills) or 'Not specified'}\n"
            f"Years of Experience: {profile.years_of_experience}\n"
            f"Target Roles: {', '.join(profile.target_roles) or 'Not specified'}\n"
            f"Projects: {'; '.join(profile.projects[:4]) or 'Not specified'}\n"
            f"Summary: {profile.summary}"
        )
    else:
        candidate_ctx = f"Direct Job Search Query: {query or 'AI / Software jobs'}"

    prompt = f"""Select and rank the top {min(top_n, 5)} best matching jobs (minimum 3 if available).

<candidate_context>
{candidate_ctx}
</candidate_context>

<alumnx_programs_context>
{programs_ctx}
</alumnx_programs_context>

<candidate_jobs>
{compact}
</candidate_jobs>

Return JSON with:
{{
  "intro": "1-2 concise WhatsApp-style sentences summarizing the matches",
  "recommendations": [
    {{
      "title": "...",
      "company": "...",
      "location": "...",
      "work_mode": "remote | hybrid | office | ''",
      "match_score": 88,
      "why_it_matches": ["overlapping skill or fit reason 1", "reason 2"],
      "missing_skills": ["1-2 concrete missing skills"],
      "recommended_alumnx_program": "Exact Alumnx program name + brief reason (or null if no gap)",
      "apply_link": "exact URL copied from candidate_jobs"
    }}
  ]
}}"""

    raw, telemetry = await generate_json(
        stage="job_reranker",
        prompt=prompt,
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.15,
        max_output_tokens=1536,
    )

    if not isinstance(raw, dict):
        return [], "Here are the top matching roles I found on Alumnx:", telemetry

    intro = str(raw.get("intro") or "Here are the top matching roles from Alumnx Jobs:").strip()
    recs: list[JobRecommendation] = []
    for item in (raw.get("recommendations") or [])[:top_n]:
        if not isinstance(item, dict):
            continue
        link = str(item.get("apply_link") or "https://alumnx.com/jobs").strip()
        if not link.startswith(("http://", "https://")):
            link = "https://alumnx.com/jobs"
        score_raw = item.get("match_score", 70)
        try:
            score = max(0, min(100, int(round(float(score_raw)))))
        except (TypeError, ValueError):
            score = 70
        recs.append(
            JobRecommendation(
                title=str(item.get("title") or "AI / Software Role").strip(),
                company=str(item.get("company") or "Alumnx Partner").strip(),
                location=str(item.get("location") or "India / Remote").strip(),
                work_mode=str(item.get("work_mode") or "").strip(),
                match_score=score,
                why_it_matches=[str(x).strip() for x in (item.get("why_it_matches") or []) if str(x).strip()][:3],
                missing_skills=[str(x).strip() for x in (item.get("missing_skills") or []) if str(x).strip()][:2],
                recommended_alumnx_program=(
                    str(item["recommended_alumnx_program"]).strip()
                    if item.get("recommended_alumnx_program")
                    else None
                ),
                apply_link=link,
            )
        )

    return recs, intro, telemetry

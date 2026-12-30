"""Structured resume profile extraction using gemini-3.1-flash-lite."""

from pydantic import BaseModel, Field

from app.services.gemini_client import generate_json
from app.services.telemetry import StageTelemetry


class ResumeProfile(BaseModel):
    """Structured non-PII candidate profile extracted from a redacted resume."""

    skills: list[str] = Field(default_factory=list)
    years_of_experience: float = 0.0
    target_roles: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    summary: str = ""


SYSTEM_INSTRUCTION = (
    "You are an expert technical recruiter AI. Extract structured professional details "
    "from a PII-redacted resume into valid JSON. Do NOT attempt to guess or recover any "
    "redacted contact information (emails, phones, addresses)."
)


async def extract_resume_profile(redacted_text: str) -> tuple[ResumeProfile, StageTelemetry]:
    """Extract skills, experience, roles, education, and projects via gemini-3.1-flash-lite."""
    prompt = f"""Analyze the following PII-redacted resume text and return a JSON object with:
- "skills": list of technical and domain skills (strings, concise, deduplicated, max 25)
- "years_of_experience": numeric estimate (float, e.g. 0, 1.5, 4; count internships reasonably if student)
- "target_roles": 2 to 4 best-fit role titles (e.g. "AI Engineer", "Backend Developer")
- "education": list of degree/institution entries (strings, concise)
- "projects": list of up to 5 notable project summaries (one short line each)
- "summary": concise 2-sentence candidate strength summary (no PII)

<redacted_resume>
{redacted_text}
</redacted_resume>"""

    raw, telemetry = await generate_json(
        stage="skill_extractor",
        prompt=prompt,
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.1,
        max_output_tokens=1024,
    )

    if not isinstance(raw, dict):
        return ResumeProfile(), telemetry

    profile = ResumeProfile(
        skills=[str(s).strip() for s in (raw.get("skills") or []) if str(s).strip()][:25],
        years_of_experience=float(raw.get("years_of_experience") or 0.0),
        target_roles=[str(r).strip() for r in (raw.get("target_roles") or []) if str(r).strip()][:5],
        education=[str(e).strip() for e in (raw.get("education") or []) if str(e).strip()][:5],
        projects=[str(p).strip() for p in (raw.get("projects") or []) if str(p).strip()][:5],
        summary=str(raw.get("summary") or "").strip(),
    )
    return profile, telemetry

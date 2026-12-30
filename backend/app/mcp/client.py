"""Allowlisted Alumnx Jobs MCP client wrapper.

SECURITY INVARIANT:
Only `search_jobs_by_resume` and `search_jobs_by_keyword` may ever be invoked.
`post_job` (and any other tool) is hard-blocked at the client layer before any
network call occurs.
"""

import asyncio
import json
import logging
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.core.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_MCP_TOOLS: frozenset[str] = frozenset(
    {
        "search_jobs_by_resume",
        "search_jobs_by_keyword",
    }
)

EXPLICITLY_BLOCKED_TOOLS: frozenset[str] = frozenset({"post_job"})


class ToolNotAllowedError(PermissionError):
    """Raised whenever code attempts to invoke a blocked or non-allowlisted MCP tool."""


def assert_tool_allowed(tool_name: str) -> None:
    """Enforce hard-coded MCP tool allowlist."""
    normalized = (tool_name or "").strip()
    if normalized in EXPLICITLY_BLOCKED_TOOLS:
        logger.error("Blocked prohibited MCP tool invocation attempt: %s", normalized)
        raise ToolNotAllowedError(
            f"Tool '{normalized}' is explicitly blocked for security and safety."
        )
    if normalized not in ALLOWED_MCP_TOOLS:
        logger.error("Blocked non-allowlisted MCP tool invocation attempt: %s", normalized)
        raise ToolNotAllowedError(
            f"Tool '{normalized}' is not in the allowlist: {sorted(ALLOWED_MCP_TOOLS)}"
        )


def _extract_payload_from_mcp_result(result: Any) -> Any:
    """Extract JSON or plain-text content from an MCP CallToolResult."""
    # Prefer structuredContent when provided by the MCP server
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        return structured

    content_items = getattr(result, "content", None) or []
    texts: list[str] = []
    for item in content_items:
        text = getattr(item, "text", None)
        if text:
            texts.append(text)
    if not texts:
        return []

    combined = "\n".join(texts).strip()
    try:
        return json.loads(combined)
    except json.JSONDecodeError:
        return combined


def _normalize_job_list(payload: Any) -> list[dict[str, Any]]:
    """Normalize heterogeneous MCP responses into a list of job dicts."""
    if not payload:
        return []
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("jobs", "results", "matches", "data", "items"):
            val = payload.get(key)
            if isinstance(val, list):
                return [item for item in val if isinstance(item, dict)]
        # Single job dict fallback
        if any(k in payload for k in ("title", "jobTitle", "company", "companyName")):
            return [payload]
        return []
    if isinstance(payload, str):
        # Plain-text formatted job listing fallback (keep raw text block for LLM reranker)
        if len(payload.strip()) < 20 or "no matching" in payload.lower():
            return []
        return [{"raw_text": payload}]
    return []


class AlumnxMCPClient:
    """Safe async client wrapper around the Alumnx Jobs Streamable HTTP MCP server."""

    def __init__(self, mcp_url: str | None = None, timeout_seconds: float | None = None) -> None:
        settings = get_settings()
        self.mcp_url = (mcp_url or settings.alumnx_mcp_url).strip()
        self.timeout_seconds = (
            settings.mcp_timeout_seconds if timeout_seconds is None else timeout_seconds
        )

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        """Execute an allowlisted MCP tool call with timeout protection."""
        assert_tool_allowed(tool_name)

        if not self.mcp_url:
            raise RuntimeError("ALUMNX_MCP_URL is not configured.")

        async def _run() -> Any:
            async with streamablehttp_client(self.mcp_url) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments=arguments)
                    return _extract_payload_from_mcp_result(result)

        return await asyncio.wait_for(_run(), timeout=self.timeout_seconds)

    async def search_jobs_by_resume(
        self, resume_text: str, top_n: int = 10
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Search Alumnx jobs matching a PII-redacted resume."""
        try:
            payload = await self.call_tool(
                "search_jobs_by_resume",
                {"resumeText": resume_text, "topN": top_n},
            )
            return _normalize_job_list(payload), None
        except Exception as exc:
            logger.warning("search_jobs_by_resume failed: %s", exc)
            return [], f"Job search by resume temporarily unavailable ({type(exc).__name__})."

    async def search_jobs_by_keyword(
        self, keyword: str, top_n: int = 10
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Search Alumnx jobs matching a specific role or skill keyword."""
        try:
            payload = await self.call_tool(
                "search_jobs_by_keyword",
                {"keyword": keyword, "topN": top_n},
            )
            return _normalize_job_list(payload), None
        except Exception as exc:
            logger.warning("search_jobs_by_keyword(%s) failed: %s", keyword, exc)
            return [], f"Keyword job search temporarily unavailable ({type(exc).__name__})."


def deduplicate_jobs(job_lists: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Deduplicate jobs from multiple MCP calls by apply link or (title, company)."""
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []

    for jobs in job_lists:
        for job in jobs:
            if "raw_text" in job:
                unique.append(job)
                continue
            link = str(job.get("applyLink") or job.get("apply_link") or job.get("url") or "").strip().lower()
            title = str(job.get("jobTitle") or job.get("title") or "").strip().lower()
            company = str(job.get("companyName") or job.get("company") or "").strip().lower()
            dedup_key = link if link else f"{title}|{company}"
            if not dedup_key or dedup_key == "|":
                unique.append(job)
                continue
            if dedup_key not in seen:
                seen.add(dedup_key)
                unique.append(job)
    return unique


_mcp_client: AlumnxMCPClient | None = None


def get_mcp_client() -> AlumnxMCPClient:
    """Return singleton AlumnxMCPClient."""
    global _mcp_client
    if _mcp_client is None:
        _mcp_client = AlumnxMCPClient()
    return _mcp_client

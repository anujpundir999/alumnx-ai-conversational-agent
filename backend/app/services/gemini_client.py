"""Shared Gemini async client helper using google-genai SDK."""

import asyncio
import json
import logging
import re
import time
from typing import Any

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.services.telemetry import (
    StageTelemetry,
    build_stage_telemetry,
    extract_gemini_usage,
)

logger = logging.getLogger(__name__)

_client: genai.Client | None = None


def get_gemini_client() -> genai.Client:
    """Return singleton google-genai Client configured with GEMINI_API_KEY."""
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return cleaned


async def generate_text(
    *,
    stage: str,
    prompt: str,
    system_instruction: str | None = None,
    temperature: float = 0.2,
    max_output_tokens: int = 1024,
    model: str | None = None,
) -> tuple[str, StageTelemetry]:
    """Run a single text generation call and capture exact stage telemetry."""
    settings = get_settings()
    target_model = model or settings.gemini_model
    client = get_gemini_client()

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )

    started = time.perf_counter()
    # Run synchronous call in threadpool if aio client has event-loop quirks,
    # keeping FastAPI's event loop strictly non-blocking.
    response = await asyncio.to_thread(
        client.models.generate_content,
        model=target_model,
        contents=prompt,
        config=config,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    text = (getattr(response, "text", None) or "").strip()
    in_tokens, out_tokens = extract_gemini_usage(response)
    telemetry = build_stage_telemetry(
        stage=stage,
        model=target_model,
        input_tokens=in_tokens,
        output_tokens=out_tokens,
        latency_ms=latency_ms,
    )
    return text, telemetry


async def generate_json(
    *,
    stage: str,
    prompt: str,
    system_instruction: str | None = None,
    temperature: float = 0.1,
    max_output_tokens: int = 1536,
    response_schema: Any | None = None,
    model: str | None = None,
) -> tuple[dict[str, Any] | list[Any], StageTelemetry]:
    """Run a structured JSON generation call and capture exact stage telemetry."""
    settings = get_settings()
    target_model = model or settings.gemini_model
    client = get_gemini_client()

    config_kwargs: dict[str, Any] = {
        "system_instruction": system_instruction,
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
        "response_mime_type": "application/json",
    }
    if response_schema is not None:
        config_kwargs["response_schema"] = response_schema

    config = types.GenerateContentConfig(**config_kwargs)

    started = time.perf_counter()
    response = await asyncio.to_thread(
        client.models.generate_content,
        model=target_model,
        contents=prompt,
        config=config,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    raw_text = (getattr(response, "text", None) or "").strip()
    in_tokens, out_tokens = extract_gemini_usage(response)
    telemetry = build_stage_telemetry(
        stage=stage,
        model=target_model,
        input_tokens=in_tokens,
        output_tokens=out_tokens,
        latency_ms=latency_ms,
    )

    cleaned = _strip_code_fences(raw_text)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning("Gemini JSON decode failed in stage=%s: %s", stage, exc)
        # Try extracting first JSON object or array as fallback
        obj_match = re.search(r"(\{.*\}|\[.*\])", cleaned, flags=re.DOTALL)
        if obj_match:
            parsed = json.loads(obj_match.group(1))
        else:
            raise ValueError(f"Invalid JSON returned from {stage}: {raw_text[:200]}") from exc

    return parsed, telemetry

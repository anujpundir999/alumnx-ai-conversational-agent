"""Stage-wise token, latency, and USD/INR cost telemetry service."""

from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import TelemetryLog

# Pricing table in USD per 1M tokens.
# Standardized on gemini-3.1-flash-lite per approved FDE architecture.
MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.1-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite-preview": (0.10, 0.40),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
}


def calculate_cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """Compute exact estimated USD cost for a single LLM stage."""
    settings = get_settings()
    in_rate, out_rate = MODEL_PRICING_USD_PER_1M.get(
        model,
        (settings.gemini_input_cost_per_1m_usd, settings.gemini_output_cost_per_1m_usd),
    )
    safe_in = max(0, int(input_tokens or 0))
    safe_out = max(0, int(output_tokens or 0))
    cost = (safe_in / 1_000_000.0) * in_rate + (safe_out / 1_000_000.0) * out_rate
    return round(cost, 8)


def usd_to_inr(cost_usd: float) -> float:
    """Convert USD cost to INR using the configured exchange rate (default 86)."""
    rate = get_settings().usd_to_inr_rate
    return round(float(cost_usd or 0.0) * rate, 6)


@dataclass
class StageTelemetry:
    """In-memory telemetry record for a single pipeline stage."""

    stage: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def cost_inr(self) -> float:
        return usd_to_inr(self.cost_usd)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["total_tokens"] = self.total_tokens
        payload["cost_inr"] = self.cost_inr
        return payload


def build_stage_telemetry(
    stage: str,
    model: str | None,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
) -> StageTelemetry:
    """Create a StageTelemetry snapshot with computed USD cost."""
    resolved_model = model or get_settings().gemini_model
    safe_in = max(0, int(input_tokens or 0))
    safe_out = max(0, int(output_tokens or 0))
    safe_latency = max(0, int(latency_ms or 0))
    cost = calculate_cost_usd(resolved_model, safe_in, safe_out)
    return StageTelemetry(
        stage=stage,
        model=resolved_model,
        input_tokens=safe_in,
        output_tokens=safe_out,
        cost_usd=cost,
        latency_ms=safe_latency,
    )


def summarize_telemetry(stages: list[StageTelemetry]) -> dict[str, Any]:
    """Aggregate per-stage telemetry into a query-level summary payload."""
    total_input = sum(s.input_tokens for s in stages)
    total_output = sum(s.output_tokens for s in stages)
    total_cost_usd = round(sum(s.cost_usd for s in stages), 8)
    total_latency = sum(s.latency_ms for s in stages)
    return {
        "input_tokens": total_input,
        "output_tokens": total_output,
        "total_tokens": total_input + total_output,
        "cost_usd": total_cost_usd,
        "cost_inr": usd_to_inr(total_cost_usd),
        "latency_ms": total_latency,
        "stages": [s.to_dict() for s in stages],
    }


def extract_gemini_usage(response: Any) -> tuple[int, int]:
    """Safely extract (input_tokens, output_tokens) from a google-genai response."""
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return 0, 0
    input_tokens = getattr(usage, "prompt_token_count", 0) or 0
    output_tokens = getattr(usage, "candidates_token_count", 0) or 0
    return int(input_tokens), int(output_tokens)


async def persist_telemetry_logs(
    db: AsyncSession,
    conversation_id: UUID,
    message_id: UUID | None,
    stages: list[StageTelemetry],
) -> list[TelemetryLog]:
    """Persist one or more StageTelemetry entries into PostgreSQL."""
    rows: list[TelemetryLog] = []
    for item in stages:
        row = TelemetryLog(
            conversation_id=conversation_id,
            message_id=message_id,
            stage=item.stage,
            model=item.model,
            input_tokens=item.input_tokens,
            output_tokens=item.output_tokens,
            cost_usd=item.cost_usd,
            latency_ms=item.latency_ms,
        )
        db.add(row)
        rows.append(row)
    await db.flush()
    return rows

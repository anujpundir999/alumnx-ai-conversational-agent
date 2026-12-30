"""Unit tests for Phase 1 core config, telemetry, and DB schema."""

import pytest
from app.core.config import Settings
from app.services.telemetry import (
    build_stage_telemetry,
    calculate_cost_usd,
    summarize_telemetry,
    usd_to_inr,
)


def test_neon_database_url_normalization():
    settings = Settings(
        database_url="postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require",
        _env_file=None,
    )
    url, connect_args = settings.get_async_database_url_and_args()
    assert url == "postgresql+asyncpg://user:pass@ep-cool.neon.tech/neondb"
    assert connect_args == {"ssl": True}


def test_postgres_scheme_normalization_preserves_other_params():
    settings = Settings(
        database_url="postgres://user:pass@localhost:5432/mydb?application_name=alumnx&sslmode=disable",
        _env_file=None,
    )
    url, connect_args = settings.get_async_database_url_and_args()
    assert url == "postgresql+asyncpg://user:pass@localhost:5432/mydb?application_name=alumnx"
    assert connect_args == {"ssl": False}


def test_telemetry_matches_architecture_estimates():
    # Standard KB query: ~1,500 input / ~300 output -> ~$0.00027 (~Rs 0.023)
    kb_cost_usd = calculate_cost_usd("gemini-3.1-flash-lite", 1500, 300)
    assert kb_cost_usd == pytest.approx(0.00027, rel=1e-6)
    assert usd_to_inr(kb_cost_usd) == pytest.approx(0.02322, rel=1e-4)

    # Resume + Job reranking: ~3,000 input / ~550 output -> ~$0.00052 (~Rs 0.045)
    resume_cost_usd = calculate_cost_usd("gemini-3.1-flash-lite", 3000, 550)
    assert resume_cost_usd == pytest.approx(0.00052, rel=1e-6)
    assert usd_to_inr(resume_cost_usd) == pytest.approx(0.04472, rel=1e-4)


def test_summarize_telemetry_aggregates_stages():
    stages = [
        build_stage_telemetry("intent_router", "gemini-3.1-flash-lite", 300, 40, 120),
        build_stage_telemetry("rag_synthesis", "gemini-3.1-flash-lite", 1200, 260, 450),
    ]
    summary = summarize_telemetry(stages)
    assert summary["input_tokens"] == 1500
    assert summary["output_tokens"] == 300
    assert summary["total_tokens"] == 1800
    assert summary["cost_usd"] == pytest.approx(0.00027, rel=1e-6)
    assert summary["latency_ms"] == 570
    assert len(summary["stages"]) == 2

"""Application configuration powered by pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Centralized, validated environment settings for the backend."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "Alumnx AI Labs FDE Conversational Agent"
    app_env: str = "development"
    log_level: str = "INFO"

    # Required secrets
    gemini_api_key: str = ""
    alumnx_mcp_url: str = ""
    database_url: str = ""

    # LLM & Pricing (standardized on gemini-3.1-flash-lite)
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_input_cost_per_1m_usd: float = 0.10
    gemini_output_cost_per_1m_usd: float = 0.40
    usd_to_inr_rate: float = 86.0

    # Auth & Security
    auth_secret_key: str = "dev-only-change-me-in-production"
    auth_token_expire_hours: int = 168  # 7 days
    cors_origins: str = "http://localhost:3000"
    rate_limit_chat: str = "30/minute"
    rate_limit_resume: str = "10/minute"
    max_resume_size_mb: int = 5

    # Knowledge Base & Hybrid RAG
    kb_pdf_path: str = str(ROOT_DIR / "KNOWLDEGE_BASE_ALUMNX.pdf")
    chroma_persist_dir: str = str(BACKEND_DIR / "chroma_data")
    chroma_collection_name: str = "alumnx_kb"
    rag_top_k: int = 4
    rag_relevance_threshold: float = 0.25

    # MCP
    mcp_timeout_seconds: float = 20.0

    # DB Pool (sized for 200-300 active/concurrent users)
    db_pool_size: int = 10
    db_max_overflow: int = 20

    @field_validator("cors_origins")
    @classmethod
    def strip_cors(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["http://localhost:3000"]

    def get_async_database_url_and_args(self) -> tuple[str, dict[str, Any]]:
        """Normalize DATABASE_URL for SQLAlchemy + asyncpg (Neon/Supabase compatible).

        Strips libpq-only query params like `sslmode` and `channel_binding` that
        asyncpg rejects, converting `sslmode` into asyncpg's `ssl` connect arg.
        """
        raw = self.database_url.strip()
        if not raw:
            return "", {}

        parts = urlsplit(raw)
        scheme = parts.scheme.lower()
        if scheme in ("postgres", "postgresql"):
            scheme = "postgresql+asyncpg"

        query_items = parse_qsl(parts.query, keep_blank_values=True)
        filtered_items: list[tuple[str, str]] = []
        connect_args: dict[str, Any] = {}

        for key, val in query_items:
            lower_key = key.lower()
            if lower_key == "sslmode":
                if val.lower() in ("require", "verify-ca", "verify-full", "prefer"):
                    connect_args["ssl"] = True
                elif val.lower() == "disable":
                    connect_args["ssl"] = False
            elif lower_key == "channel_binding":
                # asyncpg does not accept channel_binding as a keyword argument.
                continue
            else:
                filtered_items.append((key, val))

        normalized = urlunsplit(
            (scheme, parts.netloc, parts.path, urlencode(filtered_items), parts.fragment)
        )
        return normalized, connect_args

    @property
    def max_resume_size_bytes(self) -> int:
        return self.max_resume_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()

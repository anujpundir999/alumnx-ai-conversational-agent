"""SQLAlchemy ORM models for users, chats, telemetry, and dual sentiment."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

JSON_VARIANT = JSON().with_variant(JSONB(), "postgresql")


class FeedbackSource(str, enum.Enum):
    HUMAN = "HUMAN"
    AI = "AI"


class SentimentValue(str, enum.Enum):
    HAPPY = "HAPPY"
    NEUTRAL = "NEUTRAL"
    NOT_HAPPY = "NOT_HAPPY"


class TelemetryStage(str, enum.Enum):
    INTENT_ROUTER = "intent_router"
    RAG_SYNTHESIS = "rag_synthesis"
    SKILL_EXTRACTOR = "skill_extractor"
    JOB_RERANKER = "job_reranker"
    FOLLOWUP_CONTEXT = "followup_context"
    ASYNC_SENTIMENT = "async_sentiment"


class QueryCategory(str, enum.Enum):
    PROGRAMS_COURSES = "Programs/Courses"
    COHORTS = "Cohorts"
    FOUNDERS_ABOUT = "Founders/About"
    JOB_SEARCH = "Job Search"
    OUT_OF_SCOPE = "Out of Scope"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="New Chat")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        index=True,
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )
    telemetry_logs: Mapped[list["TelemetryLog"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )
    feedback_entries: Mapped[list["FeedbackSentiment"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    telemetry_logs: Mapped[list["TelemetryLog"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )
    feedback_entries: Mapped[list["FeedbackSentiment"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class TelemetryLog(Base):
    __tablename__ = "telemetry_logs"
    __table_args__ = (
        Index("ix_telemetry_conv_created", "conversation_id", "created_at"),
        Index("ix_telemetry_stage", "stage"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("messages.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="telemetry_logs")
    message: Mapped["Message | None"] = relationship(back_populates="telemetry_logs")


class FeedbackSentiment(Base):
    __tablename__ = "feedback_sentiment"
    __table_args__ = (
        UniqueConstraint("message_id", "source", name="uq_feedback_message_source"),
        Index("ix_feedback_source_sentiment", "source", "sentiment"),
        Index("ix_feedback_category", "category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("messages.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source: Mapped[FeedbackSource] = mapped_column(
        Enum(FeedbackSource, name="feedback_source_enum", native_enum=False, length=16),
        nullable=False,
    )
    sentiment: Mapped[SentimentValue] = mapped_column(
        Enum(SentimentValue, name="sentiment_value_enum", native_enum=False, length=16),
        nullable=False,
    )
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="feedback_entries")
    message: Mapped["Message"] = relationship(back_populates="feedback_entries")

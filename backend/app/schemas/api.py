"""Pydantic request and response schemas for the REST API."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    name: str = Field(min_length=1, max_length=120)


class UserOut(BaseModel):
    id: UUID
    email: str
    name: str
    created_at: datetime


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=120)


class ConversationSummary(BaseModel):
    id: UUID
    title: str
    last_message_preview: str = ""
    message_count: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    total_cost_inr: float = 0.0
    created_at: datetime
    updated_at: datetime


class StageTelemetryOut(BaseModel):
    stage: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_usd: float
    cost_inr: float
    latency_ms: int


class TelemetrySummaryOut(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    cost_inr: float = 0.0
    latency_ms: int = 0
    stages: list[StageTelemetryOut] = Field(default_factory=list)


class MessageOut(BaseModel):
    id: UUID
    conversation_id: UUID
    role: Literal["user", "assistant"]
    content: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    human_sentiment: str | None = None
    ai_sentiment: str | None = None
    category: str | None = None
    telemetry: TelemetrySummaryOut | None = None
    created_at: datetime


class ConversationMessagesResponse(BaseModel):
    conversation: ConversationSummary
    messages: list[MessageOut]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None


class ChatResponse(BaseModel):
    conversation_id: UUID
    conversation_title: str
    user_message: MessageOut
    assistant_message: MessageOut
    warnings: list[str] = Field(default_factory=list)


class FeedbackRequest(BaseModel):
    message_id: UUID
    sentiment: Literal["HAPPY", "NEUTRAL", "NOT_HAPPY"]


class FeedbackResponse(BaseModel):
    message_id: UUID
    conversation_id: UUID
    source: str = "HUMAN"
    sentiment: str


class SentimentCounts(BaseModel):
    HAPPY: int = 0
    NEUTRAL: int = 0
    NOT_HAPPY: int = 0


class CategoryCount(BaseModel):
    category: str
    count: int


class StageCostItem(BaseModel):
    stage: str
    calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_usd: float
    cost_inr: float
    avg_latency_ms: int


class AnalyticsSummaryResponse(BaseModel):
    total_conversations: int
    total_messages: int
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    total_cost_usd: float
    total_cost_inr: float
    usd_to_inr_rate: float
    avg_latency_ms: int
    silent_dissatisfaction_count: int
    question_categories: list[CategoryCount]
    human_sentiment: SentimentCounts
    ai_sentiment: SentimentCounts
    stage_breakdown: list[StageCostItem]


class AnalyticsConversationRow(BaseModel):
    id: UUID
    title: str
    user_email: str
    user_name: str
    message_count: int
    total_tokens: int
    total_cost_usd: float
    total_cost_inr: float
    avg_latency_ms: int
    primary_category: str | None = None
    human_sentiment: str | None = None
    ai_sentiment: str | None = None
    silent_dissatisfaction: bool = False
    updated_at: datetime


class AnalyticsConversationsResponse(BaseModel):
    items: list[AnalyticsConversationRow]
    total: int
    page: int
    page_size: int

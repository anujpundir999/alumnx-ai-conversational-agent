"""Non-blocking background AI sentiment and query category evaluator."""

import logging
from uuid import UUID

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.entities import (
    FeedbackSentiment,
    FeedbackSource,
    QueryCategory,
    SentimentValue,
)
from app.services.gemini_client import generate_json
from app.services.telemetry import persist_telemetry_logs

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {c.value for c in QueryCategory}
VALID_SENTIMENTS = {s.value for s in SentimentValue}

SYSTEM_INSTRUCTION = (
    "You evaluate user sentiment and categorize queries for Alumnx AI Labs analytics. "
    "Return strictly valid JSON only."
)


async def evaluate_turn_sentiment_and_category(
    *,
    conversation_id: UUID,
    assistant_message_id: UUID,
    user_query: str,
    assistant_reply: str,
    refused: bool = False,
) -> None:
    """FastAPI BackgroundTask: classify category + infer AI Evaluated sentiment.

    Opens its own async DB session so it never touches the closed request session.
    """
    prompt = f"""Classify the user's intent and infer the user's likely satisfaction/sentiment with this exchange.

User message: {user_query[:600]}
Assistant reply: {assistant_reply[:800]}
Was Knowledge Base refusal triggered: {refused}

Return JSON:
{{
  "category": "Programs/Courses" | "Cohorts" | "Founders/About" | "Job Search" | "Out of Scope",
  "sentiment": "HAPPY" | "NEUTRAL" | "NOT_HAPPY"
}}

Guidelines:
- Choose "Out of Scope" if the question is unrelated to Alumnx AI Labs or jobs.
- Choose "NOT_HAPPY" if the user sounds frustrated, dissatisfied, confused, or if the assistant could not answer an in-scope question / returned a refusal that likely leaves the user unmet.
- Choose "HAPPY" if the user is clearly satisfied, thankful, or received a directly helpful answer/job match.
- Choose "NEUTRAL" for straightforward informational queries."""

    try:
        raw, telemetry = await generate_json(
            stage="async_sentiment",
            prompt=prompt,
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.0,
            max_output_tokens=120,
        )
        cat_raw = str((raw or {}).get("category") or QueryCategory.OUT_OF_SCOPE.value).strip()
        sent_raw = str((raw or {}).get("sentiment") or SentimentValue.NEUTRAL.value).strip().upper()

        category = cat_raw if cat_raw in VALID_CATEGORIES else QueryCategory.OUT_OF_SCOPE.value
        sentiment_enum = (
            SentimentValue(sent_raw)
            if sent_raw in VALID_SENTIMENTS
            else SentimentValue.NEUTRAL
        )

        session_factory = get_session_factory()
        async with session_factory() as db:
            # Upsert AI evaluation row (unique on message_id + source)
            existing_res = await db.execute(
                select(FeedbackSentiment).where(
                    FeedbackSentiment.message_id == assistant_message_id,
                    FeedbackSentiment.source == FeedbackSource.AI,
                )
            )
            existing = existing_res.scalar_one_or_none()
            if existing is None:
                db.add(
                    FeedbackSentiment(
                        conversation_id=conversation_id,
                        message_id=assistant_message_id,
                        source=FeedbackSource.AI,
                        sentiment=sentiment_enum,
                        category=category,
                    )
                )
            else:
                existing.sentiment = sentiment_enum
                existing.category = category

            await persist_telemetry_logs(
                db=db,
                conversation_id=conversation_id,
                message_id=assistant_message_id,
                stages=[telemetry],
            )
            await db.commit()
    except Exception as exc:
        logger.warning(
            "Async sentiment task failed for message %s: %s",
            assistant_message_id,
            exc,
        )

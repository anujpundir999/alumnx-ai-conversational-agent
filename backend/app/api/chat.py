"""Chat, in-memory resume upload, and human feedback endpoints."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import get_agent_graph
from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.entities import (
    Conversation,
    FeedbackSentiment,
    FeedbackSource,
    Message,
    SentimentValue,
    User,
)
from app.schemas.api import (
    ChatRequest,
    ChatResponse,
    FeedbackRequest,
    FeedbackResponse,
    MessageOut,
    StageTelemetryOut,
    TelemetrySummaryOut,
)
from app.services.resume_parser import parse_and_redact_resume
from app.services.sentiment import evaluate_turn_sentiment_and_category
from app.services.telemetry import (
    StageTelemetry,
    persist_telemetry_logs,
    usd_to_inr,
)

router = APIRouter(tags=["chat"])
limiter = Limiter(key_func=get_remote_address)
settings = get_settings()


def _make_title_from_text(text: str, fallback: str = "New Chat") -> str:
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return fallback
    return cleaned[:48] + ("..." if len(cleaned) > 48 else "")


def _stage_list_to_summary(stages: list[StageTelemetry]) -> TelemetrySummaryOut:
    in_tok = sum(s.input_tokens for s in stages)
    out_tok = sum(s.output_tokens for s in stages)
    cost_usd = round(sum(s.cost_usd for s in stages), 8)
    latency_ms = sum(s.latency_ms for s in stages)
    return TelemetrySummaryOut(
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=in_tok + out_tok,
        cost_usd=cost_usd,
        cost_inr=usd_to_inr(cost_usd),
        latency_ms=latency_ms,
        stages=[
            StageTelemetryOut(
                stage=s.stage,
                model=s.model,
                input_tokens=s.input_tokens,
                output_tokens=s.output_tokens,
                total_tokens=s.total_tokens,
                cost_usd=s.cost_usd,
                cost_inr=s.cost_inr,
                latency_ms=s.latency_ms,
            )
            for s in stages
        ],
    )


async def _get_or_create_conversation(
    db: AsyncSession,
    user: User,
    conversation_id: UUID | None,
    initial_title: str,
) -> Conversation:
    if conversation_id is not None:
        res = await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user.id,
            )
        )
        conv = res.scalar_one_or_none()
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        return conv

    conv = Conversation(user_id=user.id, title=initial_title)
    db.add(conv)
    await db.flush()
    return conv


async def _load_recent_history(db: AsyncSession, conversation_id: UUID, limit: int = 8) -> list[dict[str, str]]:
    res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    rows = list(reversed(res.scalars().all()))
    return [{"role": r.role, "content": r.content} for r in rows]


@router.post("/chat", response_model=ChatResponse)
@limiter.limit(settings.rate_limit_chat)
async def chat_endpoint(
    request: Request,
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatResponse:
    """Send a text message -> LangGraph router -> grounded response + telemetry + async sentiment."""
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Message cannot be empty.")

    conv = await _get_or_create_conversation(
        db=db,
        user=current_user,
        conversation_id=payload.conversation_id,
        initial_title=_make_title_from_text(text),
    )
    history = await _load_recent_history(db, conv.id)

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=text,
        metadata_json={},
    )
    db.add(user_msg)
    await db.flush()

    graph = get_agent_graph()
    result = await graph.ainvoke(
        {
            "user_query": text,
            "history": history,
            "telemetry": [],
            "warnings": [],
        }
    )

    answer = str(result.get("answer") or "").strip()
    citations = result.get("citations") or []
    job_recs = result.get("job_recommendations") or []
    refused = bool(result.get("refused", False))
    warnings = list(result.get("warnings") or [])
    stages: list[StageTelemetry] = list(result.get("telemetry") or [])
    intent = str(result.get("intent") or "kb_rag")

    metadata = {
        "intent": intent,
        "citations": citations,
        "job_recommendations": job_recs,
        "refused": refused,
        "warnings": warnings,
    }
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=answer,
        metadata_json=metadata,
    )
    db.add(assistant_msg)
    await db.flush()

    if stages:
        await persist_telemetry_logs(db, conv.id, assistant_msg.id, stages)

    conv.updated_at = datetime.now(timezone.utc)
    if conv.title == "New Chat":
        conv.title = _make_title_from_text(text)

    await db.commit()
    await db.refresh(user_msg)
    await db.refresh(assistant_msg)
    await db.refresh(conv)

    # Non-blocking AI Evaluated sentiment & query category task
    background_tasks.add_task(
        evaluate_turn_sentiment_and_category,
        conversation_id=conv.id,
        assistant_message_id=assistant_msg.id,
        user_query=text,
        assistant_reply=answer,
        refused=refused,
    )

    return ChatResponse(
        conversation_id=conv.id,
        conversation_title=conv.title,
        user_message=MessageOut(
            id=user_msg.id,
            conversation_id=conv.id,
            role="user",
            content=user_msg.content,
            metadata_json={},
            created_at=user_msg.created_at,
        ),
        assistant_message=MessageOut(
            id=assistant_msg.id,
            conversation_id=conv.id,
            role="assistant",
            content=assistant_msg.content,
            metadata_json=metadata,
            telemetry=_stage_list_to_summary(stages),
            created_at=assistant_msg.created_at,
        ),
        warnings=warnings,
    )


@router.post("/chat/resume", response_model=ChatResponse)
@limiter.limit(settings.rate_limit_resume)
async def chat_resume_endpoint(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    message: str = Form(default=""),
    conversation_id: UUID | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatResponse:
    """In-memory PDF/DOCX upload -> PII redaction -> allowlisted MCP -> reranked job cards."""
    file_bytes = await file.read()
    try:
        parsed = parse_and_redact_resume(file_bytes, file.filename or "resume.pdf")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    finally:
        # Explicitly drop raw bytes reference immediately after in-memory extraction
        del file_bytes

    user_prompt = (message or "").strip() or (
        f"Analyze my uploaded resume ({parsed.filename}) and recommend matching jobs."
    )
    conv = await _get_or_create_conversation(
        db=db,
        user=current_user,
        conversation_id=conversation_id,
        initial_title=f"Resume Match: {parsed.filename[:32]}",
    )
    history = await _load_recent_history(db, conv.id)

    # Store ONLY non-PII metadata (filename + redaction counts), never raw resume text!
    user_meta = {
        "attachment": {
            "filename": parsed.filename,
            "file_type": parsed.file_type,
            "pages": parsed.page_count,
            "pii_redacted": parsed.redaction_counts,
        }
    }
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=user_prompt,
        metadata_json=user_meta,
    )
    db.add(user_msg)
    await db.flush()

    graph = get_agent_graph()
    result = await graph.ainvoke(
        {
            "user_query": user_prompt,
            "history": history,
            "redacted_resume_text": parsed.redacted_text,
            "resume_filename": parsed.filename,
            "redaction_counts": parsed.redaction_counts,
            "telemetry": [],
            "warnings": [],
        }
    )

    answer = str(result.get("answer") or "").strip()
    job_recs = result.get("job_recommendations") or []
    profile = result.get("resume_profile")
    warnings = list(result.get("warnings") or [])
    stages: list[StageTelemetry] = list(result.get("telemetry") or [])

    assistant_meta = {
        "intent": "resume_jobs",
        "citations": [],
        "job_recommendations": job_recs,
        "resume_profile": profile,
        "pii_redacted": parsed.redaction_counts,
        "refused": False,
        "warnings": warnings,
    }
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=answer,
        metadata_json=assistant_meta,
    )
    db.add(assistant_msg)
    await db.flush()

    if stages:
        await persist_telemetry_logs(db, conv.id, assistant_msg.id, stages)

    conv.updated_at = datetime.now(timezone.utc)
    if conv.title == "New Chat":
        conv.title = f"Resume Match: {parsed.filename[:32]}"

    await db.commit()
    await db.refresh(user_msg)
    await db.refresh(assistant_msg)
    await db.refresh(conv)

    background_tasks.add_task(
        evaluate_turn_sentiment_and_category,
        conversation_id=conv.id,
        assistant_message_id=assistant_msg.id,
        user_query=f"Resume upload for job recommendations: {user_prompt}",
        assistant_reply=answer,
        refused=False,
    )

    return ChatResponse(
        conversation_id=conv.id,
        conversation_title=conv.title,
        user_message=MessageOut(
            id=user_msg.id,
            conversation_id=conv.id,
            role="user",
            content=user_msg.content,
            metadata_json=user_meta,
            created_at=user_msg.created_at,
        ),
        assistant_message=MessageOut(
            id=assistant_msg.id,
            conversation_id=conv.id,
            role="assistant",
            content=assistant_msg.content,
            metadata_json=assistant_meta,
            telemetry=_stage_list_to_summary(stages),
            created_at=assistant_msg.created_at,
        ),
        warnings=warnings,
    )


@router.post("/feedback", response_model=FeedbackResponse)
async def submit_feedback(
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FeedbackResponse:
    """Record explicit HUMAN sentiment feedback (HAPPY | NEUTRAL | NOT_HAPPY) for an AI message."""
    res = await db.execute(
        select(Message, Conversation)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Message.id == payload.message_id,
            Conversation.user_id == current_user.id,
        )
    )
    row = res.first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    message, conv = row

    sentiment_enum = SentimentValue(payload.sentiment)
    existing_res = await db.execute(
        select(FeedbackSentiment).where(
            FeedbackSentiment.message_id == message.id,
            FeedbackSentiment.source == FeedbackSource.HUMAN,
        )
    )
    existing = existing_res.scalar_one_or_none()
    if existing is None:
        db.add(
            FeedbackSentiment(
                conversation_id=conv.id,
                message_id=message.id,
                source=FeedbackSource.HUMAN,
                sentiment=sentiment_enum,
                category=None,
            )
        )
    else:
        existing.sentiment = sentiment_enum

    await db.commit()
    return FeedbackResponse(
        message_id=message.id,
        conversation_id=conv.id,
        source=FeedbackSource.HUMAN.value,
        sentiment=sentiment_enum.value,
    )

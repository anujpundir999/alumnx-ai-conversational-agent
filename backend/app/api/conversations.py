"""Persistent conversation history endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.entities import (
    Conversation,
    FeedbackSentiment,
    FeedbackSource,
    Message,
    TelemetryLog,
    User,
)
from app.schemas.api import (
    ConversationCreateRequest,
    ConversationMessagesResponse,
    ConversationSummary,
    MessageOut,
    StageTelemetryOut,
    TelemetrySummaryOut,
)
from app.services.telemetry import usd_to_inr

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _build_telemetry_summary(logs: list[TelemetryLog]) -> TelemetrySummaryOut | None:
    if not logs:
        return None
    in_tok = sum(l.input_tokens for l in logs)
    out_tok = sum(l.output_tokens for l in logs)
    cost_usd = round(sum(l.cost_usd for l in logs), 8)
    latency_ms = sum(l.latency_ms for l in logs)
    stages = [
        StageTelemetryOut(
            stage=l.stage,
            model=l.model,
            input_tokens=l.input_tokens,
            output_tokens=l.output_tokens,
            total_tokens=l.input_tokens + l.output_tokens,
            cost_usd=round(l.cost_usd, 8),
            cost_inr=usd_to_inr(l.cost_usd),
            latency_ms=l.latency_ms,
        )
        for l in logs
    ]
    return TelemetrySummaryOut(
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=in_tok + out_tok,
        cost_usd=cost_usd,
        cost_inr=usd_to_inr(cost_usd),
        latency_ms=latency_ms,
        stages=stages,
    )


async def build_conversation_summary(
    db: AsyncSession, conv: Conversation
) -> ConversationSummary:
    """Compute message count, last preview, and token/cost totals for one conversation."""
    msg_count_res = await db.execute(
        select(func.count(Message.id)).where(Message.conversation_id == conv.id)
    )
    msg_count = int(msg_count_res.scalar() or 0)

    last_msg_res = await db.execute(
        select(Message.content)
        .where(Message.conversation_id == conv.id)
        .order_by(desc(Message.created_at))
        .limit(1)
    )
    last_content = last_msg_res.scalar_one_or_none() or ""
    preview = last_content.replace("\n", " ").strip()
    if len(preview) > 90:
        preview = preview[:87] + "..."

    tel_res = await db.execute(
        select(
            func.coalesce(func.sum(TelemetryLog.input_tokens + TelemetryLog.output_tokens), 0),
            func.coalesce(func.sum(TelemetryLog.cost_usd), 0.0),
        ).where(TelemetryLog.conversation_id == conv.id)
    )
    total_tokens, total_cost = tel_res.one()
    cost_usd = round(float(total_cost or 0.0), 8)

    return ConversationSummary(
        id=conv.id,
        title=conv.title,
        last_message_preview=preview,
        message_count=msg_count,
        total_tokens=int(total_tokens or 0),
        total_cost_usd=cost_usd,
        total_cost_inr=usd_to_inr(cost_usd),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get("", response_model=list[ConversationSummary])
async def list_conversations(
    q: str | None = Query(default=None, description="Optional title search filter"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationSummary]:
    """List the signed-in user's conversations with totals for the WhatsApp sidebar."""
    stmt = select(Conversation).where(Conversation.user_id == current_user.id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Conversation.title.ilike(pattern))
    stmt = stmt.order_by(desc(Conversation.updated_at))

    convs = (await db.execute(stmt)).scalars().all()
    if not convs:
        return []

    conv_ids = [c.id for c in convs]

    # Batch aggregate counts and telemetry to avoid N+1 queries
    counts_res = await db.execute(
        select(Message.conversation_id, func.count(Message.id))
        .where(Message.conversation_id.in_(conv_ids))
        .group_by(Message.conversation_id)
    )
    count_map = {cid: int(cnt) for cid, cnt in counts_res.all()}

    tel_res = await db.execute(
        select(
            TelemetryLog.conversation_id,
            func.coalesce(func.sum(TelemetryLog.input_tokens + TelemetryLog.output_tokens), 0),
            func.coalesce(func.sum(TelemetryLog.cost_usd), 0.0),
        )
        .where(TelemetryLog.conversation_id.in_(conv_ids))
        .group_by(TelemetryLog.conversation_id)
    )
    tel_map = {cid: (int(tok), float(cost)) for cid, tok, cost in tel_res.all()}

    # Latest message per conversation via Python grouping over recent ordered messages
    latest_res = await db.execute(
        select(Message.conversation_id, Message.content)
        .where(Message.conversation_id.in_(conv_ids))
        .order_by(desc(Message.created_at))
    )
    preview_map: dict[UUID, str] = {}
    for cid, content in latest_res.all():
        if cid not in preview_map:
            cleaned = (content or "").replace("\n", " ").strip()
            preview_map[cid] = cleaned[:87] + "..." if len(cleaned) > 90 else cleaned

    summaries: list[ConversationSummary] = []
    for c in convs:
        tokens, cost = tel_map.get(c.id, (0, 0.0))
        cost_usd = round(cost, 8)
        summaries.append(
            ConversationSummary(
                id=c.id,
                title=c.title,
                last_message_preview=preview_map.get(c.id, ""),
                message_count=count_map.get(c.id, 0),
                total_tokens=tokens,
                total_cost_usd=cost_usd,
                total_cost_inr=usd_to_inr(cost_usd),
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
        )
    return summaries


@router.post("", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationSummary:
    """Create a fresh persistent conversation."""
    conv = Conversation(user_id=current_user.id, title=payload.title.strip() or "New Chat")
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return await build_conversation_summary(db, conv)


@router.get("/{conversation_id}/messages", response_model=ConversationMessagesResponse)
async def get_conversation_messages(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationMessagesResponse:
    """Load full message history, citations, job cards, feedback, and telemetry."""
    conv_res = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    conv = conv_res.scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    messages = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.asc())
        )
    ).scalars().all()

    msg_ids = [m.id for m in messages]
    tel_by_msg: dict[UUID, list[TelemetryLog]] = {}
    fb_by_msg: dict[UUID, dict[str, str | None]] = {}

    if msg_ids:
        tels = (
            await db.execute(
                select(TelemetryLog)
                .where(TelemetryLog.message_id.in_(msg_ids))
                .order_by(TelemetryLog.created_at.asc())
            )
        ).scalars().all()
        for t in tels:
            if t.message_id:
                tel_by_msg.setdefault(t.message_id, []).append(t)

        fbs = (
            await db.execute(
                select(FeedbackSentiment).where(FeedbackSentiment.message_id.in_(msg_ids))
            )
        ).scalars().all()
        for f in fbs:
            entry = fb_by_msg.setdefault(
                f.message_id, {"human": None, "ai": None, "category": None}
            )
            if f.source == FeedbackSource.HUMAN:
                entry["human"] = f.sentiment.value
            elif f.source == FeedbackSource.AI:
                entry["ai"] = f.sentiment.value
                entry["category"] = f.category

    out_messages: list[MessageOut] = []
    for m in messages:
        fb = fb_by_msg.get(m.id, {})
        out_messages.append(
            MessageOut(
                id=m.id,
                conversation_id=m.conversation_id,
                role="assistant" if m.role == "assistant" else "user",
                content=m.content,
                metadata_json=m.metadata_json or {},
                human_sentiment=fb.get("human"),
                ai_sentiment=fb.get("ai"),
                category=fb.get("category"),
                telemetry=_build_telemetry_summary(tel_by_msg.get(m.id, [])),
                created_at=m.created_at,
            )
        )

    summary = await build_conversation_summary(db, conv)
    return ConversationMessagesResponse(conversation=summary, messages=out_messages)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete one of the signed-in user's conversations."""
    conv_res = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    conv = conv_res.scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    await db.delete(conv)
    await db.commit()

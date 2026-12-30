"""Executive analytics dashboard aggregation endpoints."""

from collections import Counter

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.db.session import get_db
from app.models.entities import (
    Conversation,
    FeedbackSentiment,
    FeedbackSource,
    Message,
    QueryCategory,
    SentimentValue,
    TelemetryLog,
    User,
)
from app.schemas.api import (
    AnalyticsConversationRow,
    AnalyticsConversationsResponse,
    AnalyticsSummaryResponse,
    CategoryCount,
    SentimentCounts,
    StageCostItem,
)
from app.services.telemetry import usd_to_inr

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummaryResponse)
async def get_analytics_summary(db: AsyncSession = Depends(get_db)) -> AnalyticsSummaryResponse:
    """Return KPI totals, categories, Human vs AI sentiment, Silent Dissatisfaction, and stage costs."""
    settings = get_settings()

    total_convs = int((await db.execute(select(func.count(Conversation.id)))).scalar() or 0)
    total_msgs = int((await db.execute(select(func.count(Message.id)))).scalar() or 0)

    tel_totals = (
        await db.execute(
            select(
                func.coalesce(func.sum(TelemetryLog.input_tokens), 0),
                func.coalesce(func.sum(TelemetryLog.output_tokens), 0),
                func.coalesce(func.sum(TelemetryLog.cost_usd), 0.0),
                func.coalesce(func.avg(TelemetryLog.latency_ms), 0.0),
            )
        )
    ).one()
    in_tok = int(tel_totals[0] or 0)
    out_tok = int(tel_totals[1] or 0)
    total_cost_usd = round(float(tel_totals[2] or 0.0), 8)
    avg_latency_ms = int(round(float(tel_totals[3] or 0.0)))

    # Stage-wise breakdown
    stage_rows = (
        await db.execute(
            select(
                TelemetryLog.stage,
                func.count(TelemetryLog.id),
                func.coalesce(func.sum(TelemetryLog.input_tokens), 0),
                func.coalesce(func.sum(TelemetryLog.output_tokens), 0),
                func.coalesce(func.sum(TelemetryLog.cost_usd), 0.0),
                func.coalesce(func.avg(TelemetryLog.latency_ms), 0.0),
            )
            .group_by(TelemetryLog.stage)
            .order_by(desc(func.sum(TelemetryLog.cost_usd)))
        )
    ).all()
    stage_breakdown = [
        StageCostItem(
            stage=str(stage),
            calls=int(calls),
            input_tokens=int(s_in),
            output_tokens=int(s_out),
            total_tokens=int(s_in) + int(s_out),
            cost_usd=round(float(s_cost), 8),
            cost_inr=usd_to_inr(float(s_cost)),
            avg_latency_ms=int(round(float(s_lat or 0.0))),
        )
        for stage, calls, s_in, s_out, s_cost, s_lat in stage_rows
    ]

    # Question categories (from AI Evaluated rows)
    cat_rows = (
        await db.execute(
            select(FeedbackSentiment.category, func.count(FeedbackSentiment.id))
            .where(
                FeedbackSentiment.source == FeedbackSource.AI,
                FeedbackSentiment.category.is_not(None),
            )
            .group_by(FeedbackSentiment.category)
        )
    ).all()
    cat_map = {str(cat): int(cnt) for cat, cnt in cat_rows}
    question_categories = [
        CategoryCount(category=c.value, count=cat_map.get(c.value, 0))
        for c in QueryCategory
    ]

    # Strictly separated Human vs AI sentiment counts
    sent_rows = (
        await db.execute(
            select(
                FeedbackSentiment.source,
                FeedbackSentiment.sentiment,
                func.count(FeedbackSentiment.id),
            ).group_by(FeedbackSentiment.source, FeedbackSentiment.sentiment)
        )
    ).all()
    human_counts = {"HAPPY": 0, "NEUTRAL": 0, "NOT_HAPPY": 0}
    ai_counts = {"HAPPY": 0, "NEUTRAL": 0, "NOT_HAPPY": 0}
    for source, sentiment, cnt in sent_rows:
        s_val = sentiment.value if hasattr(sentiment, "value") else str(sentiment)
        src_val = source.value if hasattr(source, "value") else str(source)
        if src_val == FeedbackSource.HUMAN.value and s_val in human_counts:
            human_counts[s_val] = int(cnt)
        elif src_val == FeedbackSource.AI.value and s_val in ai_counts:
            ai_counts[s_val] = int(cnt)

    # Silent Dissatisfaction: assistant messages where AI evaluated NOT_HAPPY
    # AND there is NO explicit HUMAN feedback row for that message.
    human_fb = aliased(FeedbackSentiment)
    silent_res = await db.execute(
        select(func.count(FeedbackSentiment.id))
        .outerjoin(
            human_fb,
            (human_fb.message_id == FeedbackSentiment.message_id)
            & (human_fb.source == FeedbackSource.HUMAN),
        )
        .where(
            FeedbackSentiment.source == FeedbackSource.AI,
            FeedbackSentiment.sentiment == SentimentValue.NOT_HAPPY,
            human_fb.id.is_(None),
        )
    )
    silent_dissatisfaction_count = int(silent_res.scalar() or 0)

    return AnalyticsSummaryResponse(
        total_conversations=total_convs,
        total_messages=total_msgs,
        total_input_tokens=in_tok,
        total_output_tokens=out_tok,
        total_tokens=in_tok + out_tok,
        total_cost_usd=total_cost_usd,
        total_cost_inr=usd_to_inr(total_cost_usd),
        usd_to_inr_rate=settings.usd_to_inr_rate,
        avg_latency_ms=avg_latency_ms,
        silent_dissatisfaction_count=silent_dissatisfaction_count,
        question_categories=question_categories,
        human_sentiment=SentimentCounts(**human_counts),
        ai_sentiment=SentimentCounts(**ai_counts),
        stage_breakdown=stage_breakdown,
    )


@router.get("/conversations", response_model=AnalyticsConversationsResponse)
async def get_analytics_conversations(
    q: str | None = Query(default=None, description="Search by title, email, or user name"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsConversationsResponse:
    """Return paginated, searchable conversation-level analytics rows."""
    base_stmt = select(Conversation, User).join(User, Conversation.user_id == User.id)
    count_stmt = select(func.count(Conversation.id)).join(User, Conversation.user_id == User.id)

    if q and q.strip():
        pat = f"%{q.strip()}%"
        cond = or_(
            Conversation.title.ilike(pat),
            User.email.ilike(pat),
            User.name.ilike(pat),
        )
        base_stmt = base_stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int((await db.execute(count_stmt)).scalar() or 0)
    rows = (
        await db.execute(
            base_stmt.order_by(desc(Conversation.updated_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    if not rows:
        return AnalyticsConversationsResponse(items=[], total=total, page=page, page_size=page_size)

    conv_ids = [c.id for c, _ in rows]

    msg_counts_raw = (
        await db.execute(
            select(Message.conversation_id, func.count(Message.id))
            .where(Message.conversation_id.in_(conv_ids))
            .group_by(Message.conversation_id)
        )
    ).all()
    msg_count_map = {cid: int(cnt) for cid, cnt in msg_counts_raw}

    tel_raw = (
        await db.execute(
            select(
                TelemetryLog.conversation_id,
                func.coalesce(func.sum(TelemetryLog.input_tokens + TelemetryLog.output_tokens), 0),
                func.coalesce(func.sum(TelemetryLog.cost_usd), 0.0),
                func.coalesce(func.avg(TelemetryLog.latency_ms), 0.0),
            )
            .where(TelemetryLog.conversation_id.in_(conv_ids))
            .group_by(TelemetryLog.conversation_id)
        )
    ).all()
    tel_map = {
        cid: (int(tok), float(cost), int(round(float(lat or 0.0))))
        for cid, tok, cost, lat in tel_raw
    }

    fb_rows = (
        await db.execute(
            select(FeedbackSentiment)
            .where(FeedbackSentiment.conversation_id.in_(conv_ids))
            .order_by(desc(FeedbackSentiment.created_at))
        )
    ).scalars().all()

    cats_by_conv: dict = {}
    human_by_msg_conv: dict = {}
    ai_by_msg_conv: dict = {}
    latest_human: dict = {}
    latest_ai: dict = {}
    for fb in fb_rows:
        cid = fb.conversation_id
        s_val = fb.sentiment.value if hasattr(fb.sentiment, "value") else str(fb.sentiment)
        if fb.source == FeedbackSource.HUMAN:
            human_by_msg_conv.setdefault(cid, set()).add(fb.message_id)
            latest_human.setdefault(cid, s_val)
        else:
            if fb.category:
                cats_by_conv.setdefault(cid, []).append(fb.category)
            ai_by_msg_conv.setdefault(cid, {})[fb.message_id] = s_val
            latest_ai.setdefault(cid, s_val)

    items: list[AnalyticsConversationRow] = []
    for conv, user in rows:
        tokens, cost, avg_lat = tel_map.get(conv.id, (0, 0.0, 0))
        cost_usd = round(cost, 8)
        cats = cats_by_conv.get(conv.id, [])
        primary_cat = Counter(cats).most_common(1)[0][0] if cats else None

        rated_msgs = human_by_msg_conv.get(conv.id, set())
        ai_map = ai_by_msg_conv.get(conv.id, {})
        silent = any(
            msg_id not in rated_msgs and sent == SentimentValue.NOT_HAPPY.value
            for msg_id, sent in ai_map.items()
        )

        items.append(
            AnalyticsConversationRow(
                id=conv.id,
                title=conv.title,
                user_email=user.email,
                user_name=user.name,
                message_count=msg_count_map.get(conv.id, 0),
                total_tokens=tokens,
                total_cost_usd=cost_usd,
                total_cost_inr=usd_to_inr(cost_usd),
                avg_latency_ms=avg_lat,
                primary_category=primary_cat,
                human_sentiment=latest_human.get(conv.id),
                ai_sentiment=latest_ai.get(conv.id),
                silent_dissatisfaction=silent,
                updated_at=conv.updated_at,
            )
        )

    return AnalyticsConversationsResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )

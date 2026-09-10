"""docs/api-market.html

Ba GET không bao giờ gọi provider — chỉ đọc cache. Ba refresh mới thực sự gọi
ra ngoài, và chỉ khi người dùng bấm nút.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import RequestContext, get_context, get_limiter, get_providers, get_settings
from app.config import Settings
from app.core.i18n import range_bounds
from app.core.ratelimit import RateLimiter
from app.schemas.hot_news import HotNewsListOut
from app.schemas.market import AiAnalysisOut, CalendarListOut, NewsItemOut, NewsListOut, NewsSavedIn
from app.services import hot_news_service, market_service

router = APIRouter(prefix="/market", tags=["market"])


@router.get("/ai-analysis", response_model=None)
def get_ai_analysis(ctx: RequestContext = Depends(get_context)) -> Response:
    today = ctx.now.astimezone(ctx.tz).date()
    result = market_service.get_ai_analysis(ctx.db, ctx.account_id, ctx.locale, today, ctx.now)
    if result is None:
        return Response(status_code=204)
    return Response(
        content=AiAnalysisOut.model_validate(result).model_dump_json(by_alias=True),
        media_type="application/json",
    )


@router.post("/ai-analysis/refresh", response_model=AiAnalysisOut, status_code=202)
def refresh_ai_analysis(
    ctx: RequestContext = Depends(get_context),
    limiter: RateLimiter = Depends(get_limiter),
    providers=Depends(get_providers),
) -> dict:
    today = ctx.now.astimezone(ctx.tz).date()
    return market_service.refresh_ai_analysis(
        ctx.db, limiter, providers.ai, candle_provider=providers.xau, account_id=ctx.account_id, locale=ctx.locale, today=today, now=ctx.now
    )


@router.get("/news", response_model=NewsListOut)
def list_news(
    limit: int = Query(default=20, ge=1, le=50),
    saved: bool | None = Query(default=None),
    from_: date | None = Query(default=None, alias="from"),
    to: date | None = Query(default=None),
    ctx: RequestContext = Depends(get_context),
) -> dict:
    from_utc, to_utc = (None, None)
    if from_ or to:
        from_utc, to_utc = range_bounds(from_, to, ctx.tz, default_days=9999, today=ctx.now.astimezone(ctx.tz).date())
    return market_service.list_news(ctx.db, ctx.locale, limit=limit, saved=saved, from_utc=from_utc, to_utc=to_utc)


@router.post("/news/refresh", response_model=NewsListOut, status_code=202)
def refresh_news(
    ctx: RequestContext = Depends(get_context),
    providers=Depends(get_providers),
    settings: Settings = Depends(get_settings),
) -> dict:
    return market_service.refresh_news(
        ctx.db, providers.news, providers.translation, locale=ctx.locale,
        retention_days=settings.news_retention_days, now=ctx.now,
    )


@router.put("/news/{article_id}/saved", response_model=None)
def set_news_saved(article_id: str, body: NewsSavedIn, ctx: RequestContext = Depends(get_context)) -> dict:
    result = market_service.set_news_saved(ctx.db, article_id, body.is_saved, ctx.locale)
    return NewsItemOut.model_validate(result).model_dump(by_alias=True)


@router.get("/hot-news", response_model=HotNewsListOut)
def list_hot_news(
    limit: int = Query(default=50, ge=1, le=200),
    ctx: RequestContext = Depends(get_context),
) -> dict:
    """Luôn đọc cache — không có nút "làm mới": poll nền tự đổ tin vào DB, xem
    app/services/hot_news_service.py."""
    return {"items": hot_news_service.list_recent(ctx.db, limit)}


@router.get("/calendar", response_model=CalendarListOut)
def list_calendar(
    from_: date | None = Query(default=None, alias="from"),
    to: date | None = Query(default=None),
    min_rating: int = Query(default=1, ge=1, le=3, alias="minRating"),
    country: str | None = Query(default=None),
    ctx: RequestContext = Depends(get_context),
) -> dict:
    today = ctx.now.astimezone(ctx.tz).date()
    from datetime import timedelta

    from_day = from_ or today
    to_day = to or (today + timedelta(days=7))
    from_utc, _ = range_bounds(from_day, from_day, ctx.tz, default_days=1, today=today)
    _, to_utc = range_bounds(to_day, to_day, ctx.tz, default_days=1, today=today)
    return market_service.list_calendar(
        ctx.db, ctx.locale, from_utc=from_utc, to_utc=to_utc, min_rating=min_rating, country=country
    )


@router.post("/calendar/refresh", response_model=CalendarListOut, status_code=202)
def refresh_calendar(ctx: RequestContext = Depends(get_context), providers=Depends(get_providers)) -> dict:
    return market_service.refresh_calendar(ctx.db, providers.calendar, providers.translation, locale=ctx.locale)

from __future__ import annotations

from app.schemas.common import ApiModel, StrictApiModel
from app.schemas.xau_analysis import XauAnalysis


class ImpactOut(ApiModel):
    article_id: str
    sentiment: str | None
    title: str
    note: str


class AiAnalysisOut(ApiModel):
    id: str
    verdict: str          # enum → khoá market.verdict.*
    lang: str
    is_fallback_lang: bool
    summary: str
    model: str
    created_at: str
    impacts: list[ImpactOut]
    xau: XauAnalysis | None = None


class NewsItemOut(ApiModel):
    """sourceLang chỉ có mặt khi isFallbackLang = true."""

    id: str
    source: str
    url: str
    published_at: str
    sentiment: str | None
    is_saved: bool
    lang: str
    is_fallback_lang: bool
    source_lang: str | None = None
    title: str
    summary: str


class NewsListOut(ApiModel):
    items: list[NewsItemOut]


class NewsSavedIn(StrictApiModel):
    is_saved: bool


class CalendarItemOut(ApiModel):
    id: str
    occurs_at: str
    country: str
    rating: int
    lang: str
    is_fallback_lang: bool
    source_lang: str | None = None
    title: str
    note: str
    # Chuỗi chứ không phải số: nhà cung cấp trả "52.1", "3.2%", "-0.4M" —
    # mỗi chỉ số một đơn vị riêng, ép về số là mất đơn vị.
    actual: str | None
    forecast: str | None
    previous: str | None


class CalendarListOut(ApiModel):
    items: list[CalendarItemOut]

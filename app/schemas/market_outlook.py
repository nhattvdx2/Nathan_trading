from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel

Timeframe = Literal["D", "4H", "1H", "15M", "5M"]
Trend = Literal["up", "down", "sideway"]
Validity = Literal["active", "expired"]


class MarketOutlookOut(ApiModel):
    id: str
    content: str
    timeframe: Timeframe
    trend: Trend
    support_zone: str
    resistance_zone: str
    special_note: str
    structure: str
    current_leg: str
    ema: str
    key_level: str
    invalidation: str
    h1_in_h4: str
    m15_in_h1: str
    momentum: str
    strategy_date: str
    created_at: str
    updated_at: str
    invalidated_at: str | None


class MarketOutlookListOut(ApiModel):
    items: list[MarketOutlookOut]


class MarketOutlookCreate(StrictApiModel):
    """`strategy_date` KHÔNG có ở đây — server luôn gán ngày hiện tại (theo múi
    giờ người dùng) lúc tạo, xem market_outlook_service.create."""

    timeframe: Timeframe
    trend: Trend
    support_zone: str = Field(default="", max_length=200)
    resistance_zone: str = Field(default="", max_length=200)
    special_note: str = Field(default="", max_length=100)
    structure: str = Field(default="", max_length=2_000)
    current_leg: str = Field(default="", max_length=2_000)
    ema: str = Field(default="", max_length=2_000)
    key_level: str = Field(default="", max_length=2_000)
    invalidation: str = Field(default="", max_length=2_000)
    h1_in_h4: str = Field(default="", max_length=2_000)
    m15_in_h1: str = Field(default="", max_length=2_000)
    momentum: str = Field(default="", max_length=2_000)
    content: str = Field(min_length=1, max_length=20_000)


class MarketOutlookPatch(StrictApiModel):
    """Sửa nội dung/khung/xu hướng — không sửa được `strategyDate`."""

    timeframe: Timeframe | None = None
    trend: Trend | None = None
    support_zone: str | None = Field(default=None, max_length=200)
    resistance_zone: str | None = Field(default=None, max_length=200)
    special_note: str | None = Field(default=None, max_length=100)
    structure: str | None = Field(default=None, max_length=2_000)
    current_leg: str | None = Field(default=None, max_length=2_000)
    ema: str | None = Field(default=None, max_length=2_000)
    key_level: str | None = Field(default=None, max_length=2_000)
    invalidation: str | None = Field(default=None, max_length=2_000)
    h1_in_h4: str | None = Field(default=None, max_length=2_000)
    m15_in_h1: str | None = Field(default=None, max_length=2_000)
    momentum: str | None = Field(default=None, max_length=2_000)
    content: str | None = Field(default=None, min_length=1, max_length=20_000)

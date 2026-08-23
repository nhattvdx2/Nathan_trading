from __future__ import annotations

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel


class SymbolOut(ApiModel):
    code: str
    display_name: str
    kind: str
    price_digits: int
    contract_size: float
    quote_currency: str
    is_active: bool


class SymbolListOut(ApiModel):
    items: list[SymbolOut]


class QuoteOut(ApiModel):
    symbol_code: str
    price_digits: int
    bid: float | None
    ask: float | None
    mid: float
    source: str
    updated_at: str
    age_seconds: int
    is_stale: bool


class QuoteListOut(ApiModel):
    items: list[QuoteOut]
    as_of: str


class QuoteIn(StrictApiModel):
    """mid bắt buộc trừ khi gửi đủ bid và ask — khi đó server tự tính trung bình.

    Không có updatedAt: client có đồng hồ sai sẽ ghi báo giá "của tương lai" và
    cờ isStale vĩnh viễn không bật.
    """

    mid: float | None = Field(default=None, gt=0)
    bid: float | None = Field(default=None, gt=0)
    ask: float | None = Field(default=None, gt=0)

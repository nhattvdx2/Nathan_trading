from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel


class ClosedTradeOut(ApiModel):
    id: str
    symbol_code: str
    price_digits: int
    direction: str
    size: float
    open_price: float
    close_price: float
    pnl: float          # gộp — mọi tổng là pnl + fee
    fee: float
    stop_loss: float | None
    take_profit: float | None
    opened_at: str
    closed_at: str
    plan_id: str | None
    note: str | None
    is_good: bool
    parent_trade_id: str | None


class TradeSummary(ApiModel):
    count: int
    win_rate: float | None   # null khi chưa có lệnh nào, không phải 0
    total_pnl: float


class TradeListOut(ApiModel):
    items: list[ClosedTradeOut]
    summary: TradeSummary
    page: int
    page_size: int
    total: int


class OpenTradeOut(ApiModel):
    id: str
    symbol_code: str
    price_digits: int
    direction: str
    size: float
    open_price: float
    current_price: float | None   # null khi mã chưa có báo giá
    floating_pnl: float | None
    stop_loss: float | None
    take_profit: float | None
    opened_at: str
    plan_id: str | None
    note: str | None
    is_good: bool
    parent_trade_id: str | None


class CurrentActionOut(ApiModel):
    code: Literal["watch_ema50_m5", "check_plan", "observe_market", "entry_allowed"]
    cooldown_minutes: int | None
    available_at: str | None


class OpenTradeListOut(ApiModel):
    """quotesAsOf là báo giá CŨ NHẤT trong tập, không phải mới nhất."""

    items: list[OpenTradeOut]
    total_floating_pnl: float
    quotes_as_of: str | None
    quotes_stale: bool
    quotes_age_seconds: int | None
    current_action: CurrentActionOut


class InitialTradeOut(ApiModel):
    """Bản rút gọn — dùng để lấp ô chọn "lệnh cha" ở popup ghi lệnh nhồi thêm."""

    id: str
    symbol_code: str
    direction: str
    size: float
    open_price: float
    opened_at: str
    closed_at: str | None


class InitialTradeListOut(ApiModel):
    items: list[InitialTradeOut]


class TradeOpenIn(StrictApiModel):
    """closePrice + closedAt cùng có mặt → ghi tay một lệnh đã đóng thẳng từ

    lúc tạo (server tự tính pnl, xem trade_service.open_trade). Vắng cả hai →
    mở một lệnh sống như trước. Nửa vời (chỉ một trong hai) là lỗi field.
    """

    symbol_code: str = Field(min_length=1, max_length=32)
    direction: Literal["buy", "sell"]
    size: float = Field(gt=0)
    open_price: float = Field(gt=0)
    opened_at: str | None = None
    close_price: float | None = Field(default=None, gt=0)
    closed_at: str | None = None
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    fee: float = 0.0          # được phép âm: hoàn phí, swap dương
    plan_id: str | None = None
    note: str | None = None  # không giới hạn độ dài — cột DB là TEXT
    is_good: bool = True     # đánh giá thủ công — mặc định coi là lệnh tốt
    parent_trade_id: str | None = None  # có mặt → đây là lệnh nhồi thêm


class TradeCloseIn(StrictApiModel):
    close_price: float = Field(gt=0)
    closed_at: str | None = None
    fee: float | None = None
    note: str | None = None
    is_good: bool | None = None


class TradePatch(StrictApiModel):
    """pnl không bao giờ nhận từ client — luôn tính lại từ bốn thành phần."""

    note: str | None = None
    is_good: bool | None = None
    parent_trade_id: str | None = None
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    fee: float | None = None
    plan_id: str | None = None
    direction: Literal["buy", "sell"] | None = None
    size: float | None = Field(default=None, gt=0)
    open_price: float | None = Field(default=None, gt=0)
    opened_at: str | None = None
    close_price: float | None = Field(default=None, gt=0)
    closed_at: str | None = None

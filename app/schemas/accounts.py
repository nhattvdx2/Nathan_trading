from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel


class EquityBreakdown(ApiModel):
    """Bốn thành phần đi kèm response.

    Khi người dùng hỏi "sao vốn của tôi lại là con số này", câu trả lời nằm ngay
    trong cùng một response chứ không phải trong log của server.
    """

    initial_capital: float
    net_cash_flow: float
    realized_pnl: float
    floating_pnl: float


class AccountOut(ApiModel):
    id: str
    name: str
    base_currency: str
    initial_capital: float
    created_at: str
    equity: float
    breakdown: EquityBreakdown
    quotes_stale: bool
    as_of: str


class CashFlowOut(ApiModel):
    id: str
    occurred_at: str
    direction: str
    amount: float
    note: str | None


class CashFlowSummary(ApiModel):
    total_deposit: float
    total_withdraw: float
    net_flow: float


class CashFlowListOut(ApiModel):
    items: list[CashFlowOut]
    summary: CashFlowSummary
    page: int
    page_size: int
    total: int


class AccountSummaryOut(ApiModel):
    id: str
    name: str
    base_currency: str
    initial_capital: float
    created_at: str
    equity: float
    is_active: bool


class AccountListOut(ApiModel):
    items: list[AccountSummaryOut]


_CURRENCY_PATTERN = r"^[A-Z]{3}$"


class AccountCreateIn(StrictApiModel):
    name: str = Field(min_length=1, max_length=80)
    base_currency: str = Field(default="USD", pattern=_CURRENCY_PATTERN)
    initial_capital: float = Field(ge=0)


class AccountUpdateIn(StrictApiModel):
    name: str = Field(min_length=1, max_length=80)
    base_currency: str = Field(pattern=_CURRENCY_PATTERN)
    initial_capital: float = Field(ge=0)


class CashFlowIn(StrictApiModel):
    occurred_at: str
    direction: Literal["deposit", "withdraw"]
    amount: float = Field(gt=0)  # luôn dương — dấu nằm ở direction
    note: str | None = Field(default=None, max_length=200)

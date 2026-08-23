from __future__ import annotations

from app.schemas.common import ApiModel


class EquityCard(ApiModel):
    amount: float
    floating_pnl: float


class RealizedCard(ApiModel):
    amount: float
    win_rate: float | None


class SessionCard(ApiModel):
    """`since` để giao diện hiện "Kể từ {date}" và để kiểm chứng múi giờ."""

    count: int
    since: str


class OpenCard(ApiModel):
    count: int
    floating_pnl: float


class OverviewCards(ApiModel):
    equity: EquityCard
    realized_pnl: RealizedCard
    trades_this_session: SessionCard
    open_trades: OpenCard


class PlanProgress(ApiModel):
    done: float
    target: float
    ratio: float | None   # không kẹp ở 1 — vượt mục tiêu là thông tin có ích


class ActivePlanOut(ApiModel):
    id: str
    timeframe: str
    status: str
    name: str
    progress: PlanProgress
    trades_entered: int
    open_trades: int
    drawdown_remaining: float


class GuidanceOut(ApiModel):
    lang: str
    is_fallback_lang: bool
    current: str
    after: str


class OverviewOut(ApiModel):
    as_of: str
    base_currency: str
    cards: OverviewCards
    active_plan: ActivePlanOut | None
    guidance: GuidanceOut | None
    quotes_stale: bool

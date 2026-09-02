from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel
from app.schemas.overview import PlanAlertOut

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
DATETIME_PATTERN = r"^\d{4}-\d{2}-\d{2}T([01]\d|2[0-3]):[0-5]\d:[0-5]\dZ$"


# --------------------------------------------------------------------------- ra

class PlanDailyOut(ApiModel):
    target_profit: float
    max_drawdown: float
    size: float
    time_start: str  # giờ địa phương của kế hoạch, KHÔNG quy đổi
    time_end: str
    max_trades_per_hour: int
    max_positions: int
    max_losses: int
    max_size: float


class PlanMonthlyOut(ApiModel):
    start_capital: float
    end_capital: float
    daily_target: float
    daily_max_drawdown: float
    max_size: float
    allocation: str


class PlanResultOut(ApiModel):
    """Chỉ có mặt khi kế hoạch ngày đã done/cancelled — xem plan_service._compute_result."""

    positions: int
    orders: int
    win_count: int
    loss_count: int
    achieved_pnl: float
    avg_trade_seconds: float | None
    total_seconds: float | None
    rest_seconds: float | None
    verdict: Literal["pass", "fail"] | None
    # Snapshot 5 cảnh báo rủi ro chụp lúc kế hoạch chuyển done/cancelled — xem
    # plan_service._snapshot_finish_alerts. Rỗng nếu kế hoạch chưa từng active
    # hoặc không cảnh báo nào bị vượt lúc đó.
    alerts: list[PlanAlertOut]


class PlanOut(ApiModel):
    """Đúng một trong hai khối `daily`/`monthly` có mặt.

    Khối không dùng vắng mặt hoàn toàn (exclude_none ở router), không phải null:
    front-end đọc plan.daily.* sau khi đã kiểm timeframe.
    """

    id: str
    timeframe: str
    status: str
    name: str
    symbol_code: str
    direction: str
    strategy: str
    effective_from: str
    effective_to: str
    activated_at: str | None
    started_at: str | None
    ended_at: str | None
    started_capital: float | None
    created_at: str
    trade_count: int
    daily: PlanDailyOut | None = None
    monthly: PlanMonthlyOut | None = None
    result: PlanResultOut | None = None


class PlanListOut(ApiModel):
    items: list[PlanOut]


class PlanMonthlyStageOut(ApiModel):
    """Một nút trên thanh lịch sử "giai đoạn" — xem plan_service.monthly_stage_history."""

    id: str
    name: str
    status: str
    stage: int
    achieved_pnl: float | None


class PlanMonthlyStageHistoryOut(ApiModel):
    items: list[PlanMonthlyStageOut]


class PlanRef(ApiModel):
    id: str
    status: str
    activated_at: str | None = None
    started_capital: float | None = None


class ActivateOut(ApiModel):
    """Trả cả hai bản ghi để client vẽ lại đúng hai thẻ, không tải lại danh sách."""

    activated: PlanRef
    demoted: PlanRef | None


# -------------------------------------------------------------------------- vào

class PlanCreateBase(StrictApiModel):
    name: str = Field(min_length=1, max_length=10_000)
    symbol_code: str = Field(min_length=1, max_length=32)
    direction: Literal["buy", "sell", "both"]
    effective_from: str = Field(pattern=DATE_PATTERN)
    effective_to: str = Field(pattern=DATE_PATTERN)
    strategy: str = Field(default="", max_length=10_000)


class PlanCreateDaily(PlanCreateBase):
    timeframe: Literal["daily"]
    target_profit: float = Field(gt=0)
    max_drawdown: float = Field(gt=0)
    size: float = Field(gt=0)
    time_start: str = Field(pattern=TIME_PATTERN)
    time_end: str = Field(pattern=TIME_PATTERN)
    max_trades_per_hour: int = Field(ge=1)
    max_positions: int = Field(ge=1)
    max_losses: int = Field(ge=1)
    max_size: float = Field(gt=0)


class PlanCreateMonthly(PlanCreateBase):
    timeframe: Literal["monthly"]
    start_capital: float = Field(gt=0)
    end_capital: float
    daily_target: float = Field(gt=0)
    daily_max_drawdown: float = Field(gt=0)
    max_size: float = Field(gt=0)
    # Danh sách tài sản giao dịch — text tự do, không còn yêu cầu tổng 100%.
    allocation: str = Field(min_length=1, max_length=10_000)


# Union có phân biệt: một model gộp với mười trường `| None` thì Pydantic không
# kiểm được gì cả — nó chấp nhận kế hoạch ngày kèm startCapital, và mọi luật
# "bắt buộc" phải viết tay ở service.
PlanCreate = Annotated[
    PlanCreateDaily | PlanCreateMonthly, Field(discriminator="timeframe")
]


class PlanPatch(StrictApiModel):
    """Sửa nội dung hoặc chuyển trạng thái. Không đổi được timeframe và symbolCode."""

    name: str | None = Field(default=None, min_length=1, max_length=10_000)
    direction: Literal["buy", "sell", "both"] | None = None
    strategy: str | None = Field(default=None, max_length=10_000)
    effective_from: str | None = Field(default=None, pattern=DATE_PATTERN)
    effective_to: str | None = Field(default=None, pattern=DATE_PATTERN)
    status: Literal["pending", "done", "cancelled"] | None = None

    # mốc thời gian thực tế — chỉ sửa được khi kế hoạch đã done/cancelled,
    # xem plan_service.patch()
    started_at: str | None = Field(default=None, pattern=DATETIME_PATTERN)
    ended_at: str | None = Field(default=None, pattern=DATETIME_PATTERN)

    # khối ngày
    target_profit: float | None = Field(default=None, gt=0)
    max_drawdown: float | None = Field(default=None, gt=0)
    size: float | None = Field(default=None, gt=0)
    time_start: str | None = Field(default=None, pattern=TIME_PATTERN)
    time_end: str | None = Field(default=None, pattern=TIME_PATTERN)
    max_trades_per_hour: int | None = Field(default=None, ge=1)
    max_positions: int | None = Field(default=None, ge=1)
    max_losses: int | None = Field(default=None, ge=1)

    # khối tháng
    start_capital: float | None = Field(default=None, gt=0)
    end_capital: float | None = None
    daily_target: float | None = Field(default=None, gt=0)
    daily_max_drawdown: float | None = Field(default=None, gt=0)
    max_size: float | None = Field(default=None, gt=0)
    allocation: str | None = Field(default=None, min_length=1, max_length=10_000)

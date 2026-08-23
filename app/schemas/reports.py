from __future__ import annotations

from app.schemas.common import ApiModel


class ReportCards(ApiModel):
    total_pnl: float
    trade_count: int
    avg_win: float | None
    avg_loss: float | None   # giữ dấu âm


class PositionOut(ApiModel):
    symbol_code: str
    direction: str
    size: float
    pnl: float


class EquityPoint(ApiModel):
    at: str
    balance: float
    delta: float
    positions: list[PositionOut]


class Bucket(ApiModel):
    """Object chứ không phải chuỗi nhãn: nhãn trục là việc của client.

    Server trả sẵn "Th.07" thì đổi ngôn ngữ phải gọi lại toàn bộ báo cáo chỉ để
    đổi nhãn trục.
    """

    key: str
    start: str
    end: str


class FrequencyPoint(ApiModel):
    bucket: Bucket
    count: int
    wins: int


class VolumePoint(ApiModel):
    bucket: Bucket
    notional: float
    positions: list[PositionOut]


class PnlPoint(ApiModel):
    bucket: Bucket
    pnl: float


class SymbolPerformance(ApiModel):
    symbol_code: str
    count: int
    win_rate: float | None
    pnl: float


class ReportOut(ApiModel):
    timeframe: str
    base_currency: str
    range: dict[str, str]   # {"from": …, "to": …} — `from` là từ khoá của Python
    cards: ReportCards
    equity: list[EquityPoint]
    frequency: list[FrequencyPoint]
    volume: list[VolumePoint]
    pnl_by_bucket: list[PnlPoint]
    by_symbol: list[SymbolPerformance]

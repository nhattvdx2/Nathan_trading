"""Typed evidence and fixed Zen-1 routine; no order execution fields."""
from typing import Literal
from pydantic import Field
from app.schemas.common import ApiModel, StrictApiModel


class Candle(ApiModel):
    time: int
    open: float
    high: float
    low: float
    close: float
    closed: bool = True


class Swing(ApiModel):
    time: int
    price: float
    kind: Literal['high', 'low']


class FrameAnalysis(ApiModel):
    timeframe: Literal['H4', 'H1', 'M15']
    commentary: str = ''
    as_of: str
    close: float
    structure: Literal['bullish', 'bearish', 'range']
    current_leg: Literal['bullish_impulse', 'bearish_impulse', 'bullish_correction', 'bearish_correction', 'consolidation', 'transition']
    momentum: Literal['bullish', 'bearish', 'neutral']
    ema20: float
    ema50: float
    ema200: float
    ema_alignment: Literal['bullish', 'bearish', 'mixed']
    invalidation: float | None
    location: Literal['premium', 'discount', 'equilibrium', 'unknown']
    swings: list[Swing]
    candles: list[Candle]


class RoutineStep(ApiModel):
    number: int
    title: str
    role: Literal['manual', 'analysis', 'conditional']
    detail: str


class AnalysisSource(ApiModel):
    title: str
    url: str


class StrategyRef(ApiModel):
    id: str
    title: str
    updated_at: str


class XauAnalysis(ApiModel):
    version: Literal['zen1-xau-v3'] = 'zen1-xau-v3'
    symbol: Literal['XAUUSD.s'] = 'XAUUSD.s'
    source: Literal['Bybit TradFi'] = 'Bybit TradFi'
    chart_url: str = 'https://www.bybit.com/vi-VN/trade/tradfi/XAUUSD.s'
    data_status: Literal['ready', 'unavailable', 'stale', 'strategy_missing']
    commentary_status: Literal['ai', 'rules_only', 'not_requested'] = 'not_requested'
    bias: Literal['buy', 'sell', 'no_trade'] = 'no_trade'
    score: int = 0
    action: Literal['wait'] = 'wait'
    frames: list[FrameAnalysis] = Field(default_factory=list)
    poi_low: float | None = None
    poi_high: float | None = None
    target: float | None = None
    scenario: str = ''
    routine: list[RoutineStep] = Field(default_factory=list)
    strategies: list[StrategyRef] = Field(default_factory=list)
    sources: list[AnalysisSource] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    strategy_digest: str = ''


class AiCommentary(StrictApiModel):
    """The model explains evidence; it cannot change bias, prices or steps."""
    summary: str = Field(min_length=1, max_length=3000)
    observation: str = Field(min_length=1, max_length=4000)
    poi: str = Field(min_length=1, max_length=1500)
    scenario: str = Field(min_length=1, max_length=2000)
    m15: str = Field(min_length=1, max_length=3000)

export type MarketView = "news" | "calendar" | "summary" | "saved";
export type MainTab = "system" | "trading" | "market";
export type TradingView = "daily" | "history" | "report";

export interface AppConfig {
  csrf_token: string;
  scan_roots: string[];
  authentication_enabled: boolean;
}

export interface InstrumentConfig {
  size: number | string | null;
  stop_loss_usd: number | string | null;
  take_profit_usd: number | string | null;
}

export interface PhaseConfig {
  entry_start: string;
  entry_end: string;
  target_expect_from: number | string | null;
  target_expect_to: number | string | null;
  max_drawdown: number | string | null;
  max_position: number | string | null;
  strategy: string;
  instruments: Record<string, InstrumentConfig>;
}

export interface LevelConfig {
  id: string;
  level?: number;
  cap: number | string | null;
  target_expect: number | string | null;
  max_drawdown: number | string | null;
  standard_size: number | string | null;
  p1: PhaseConfig;
  p2: PhaseConfig;
  p3: PhaseConfig;
}

export interface HourlyPlan {
  id: string;
  start_time: string;
  end_time: string;
  target: number | string | null;
  max_drawdown: number | string | null;
  max_trades: number | string | null;
  max_concurrent_trades: number | string | null;
  hourly_trade_limit: number | string | null;
  allow_pyramiding: boolean;
  strategy: string;
  instruments: Record<string, number | string | null>;
}

export interface DailyPlan {
  max_drawdown: number | string | null;
  hourly_plans: HourlyPlan[];
}

export interface TradingStageStep {
  id: string;
  name: string;
  orders: TradingStageOrder[];
  total_take_profit?: number;
  max_stop_loss?: number;
}

export interface TradingStageOrder {
  id: string;
  size: number | string | null;
  take_profit: number | string | null;
  stop_loss: number | string | null;
}

export interface TradingStage {
  id: string;
  name: string;
  cap_from: number | string | null;
  cap_to: number | string | null;
  steps: TradingStageStep[];
}

export interface MarketNewsItem {
  id: string;
  source: string;
  source_key: string;
  logo: string;
  title: string;
  summary: string;
  sentiment: "positive" | "neutral" | "negative";
  impact: number;
  age: string;
  url: string;
  market?: string;
  assets: string[];
  topics?: string[];
  saved: boolean;
  official: boolean;
  translations?: Record<string, { title: string; summary: string }>;
}

export interface CalendarEvent {
  id: string;
  time: string;
  event_at: string;
  timestamp: number;
  country: string;
  currency: string;
  name: string;
  importance: number;
  impact?: string;
  actual: string;
  forecast: string;
  previous: string;
  source_url: string;
}

export type MarketView = "news" | "calendar" | "summary" | "saved";
export type MainTab = "system" | "trading" | "market";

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
  assets: string[];
  saved: boolean;
  official: boolean;
}

export interface CalendarEvent {
  id: string;
  time: string;
  event_at: string;
  country: string;
  currency: string;
  name: string;
  impact: string;
  actual: string;
  forecast: string;
  previous: string;
  source_url: string;
}

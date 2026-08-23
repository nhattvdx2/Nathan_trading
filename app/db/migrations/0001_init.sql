-- Mười tám bảng và tám chỉ mục.
-- Nguồn: docs/nen-tang-du-lieu.html và FE_Trade_journal/docs/co-so-du-lieu.html
-- Cú pháp trung lập để chuyển sang PostgreSQL mà không phải thiết kế lại.

-- ---------- nhóm 1 · nhận dạng và tuỳ chọn ----------

CREATE TABLE users (
  id            TEXT PRIMARY KEY,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,            -- argon2id, không bao giờ là plaintext
  display_name  TEXT NOT NULL,
  is_demo       INTEGER NOT NULL DEFAULT 0,
  disabled_at   TEXT,                     -- có giá trị -> 403 account_disabled
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL
);

CREATE TABLE refresh_tokens (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,        -- lưu HASH, không lưu token
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  user_agent TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE settings (
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  key        TEXT NOT NULL,
  value_json TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, key)
);

-- ---------- nhóm 2 · danh mục, vốn và báo giá ----------

CREATE TABLE symbols (
  code           TEXT PRIMARY KEY,        -- 'XAU/USD', 'NAS100' — không bao giờ dịch
  kind           TEXT NOT NULL CHECK (kind IN ('forex','metal','index','energy')),
  contract_size  REAL NOT NULL,
  price_digits   INTEGER NOT NULL,        -- XAU 1, EUR/USD 4, NAS100 0
  quote_currency TEXT NOT NULL,
  is_active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE symbol_names (
  symbol_code  TEXT NOT NULL REFERENCES symbols(code) ON DELETE CASCADE,
  locale       TEXT NOT NULL,
  display_name TEXT NOT NULL,
  PRIMARY KEY (symbol_code, locale)
);

CREATE TABLE accounts (
  id              TEXT PRIMARY KEY,
  user_id         TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name            TEXT NOT NULL,
  base_currency   TEXT NOT NULL DEFAULT 'USD',
  initial_capital REAL NOT NULL,
  created_at      TEXT NOT NULL
);

CREATE TABLE cash_flows (
  id          TEXT PRIMARY KEY,
  account_id  TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  occurred_at TEXT NOT NULL,
  direction   TEXT NOT NULL CHECK (direction IN ('deposit','withdraw')),
  amount      REAL NOT NULL CHECK (amount > 0),   -- dấu nằm ở direction
  note        TEXT
);

CREATE TABLE quotes (
  symbol_code TEXT PRIMARY KEY REFERENCES symbols(code) ON DELETE CASCADE,
  bid         REAL,
  ask         REAL,
  mid         REAL NOT NULL,
  source      TEXT NOT NULL,              -- 'manual' ở giai đoạn 1–4
  updated_at  TEXT NOT NULL
);

-- ---------- nhóm 3 · kế hoạch ----------

CREATE TABLE plans (
  id             TEXT PRIMARY KEY,
  account_id     TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  timeframe      TEXT NOT NULL CHECK (timeframe IN ('daily','monthly')),
  name           TEXT NOT NULL,           -- người dùng nhập, KHÔNG dịch
  symbol_code    TEXT NOT NULL REFERENCES symbols(code),
  direction      TEXT NOT NULL CHECK (direction IN ('buy','sell','both')),
  status         TEXT NOT NULL CHECK (status IN ('pending','active','done','cancelled')),
  strategy       TEXT NOT NULL DEFAULT '',
  effective_from TEXT NOT NULL,
  effective_to   TEXT NOT NULL,
  activated_at   TEXT,
  created_at     TEXT NOT NULL,
  CHECK (effective_to >= effective_from),
  CHECK ((status = 'active') = (activated_at IS NOT NULL))
);

-- Ràng buộc "chỉ một kế hoạch active mỗi khung thời gian". Đặt ở đây chứ không ở
-- tầng service: hai request đồng thời có thể cùng đọc thấy "chưa có active" rồi
-- cùng ghi. Chỉ mục này thì không thua cuộc đua đó.
CREATE UNIQUE INDEX ux_plans_one_active
  ON plans (account_id, timeframe)
  WHERE status = 'active';

CREATE TABLE plan_daily (
  plan_id             TEXT PRIMARY KEY REFERENCES plans(id) ON DELETE CASCADE,
  target_profit       REAL NOT NULL CHECK (target_profit > 0),
  max_drawdown        REAL NOT NULL CHECK (max_drawdown > 0),
  size                REAL NOT NULL CHECK (size > 0),
  time_start          TEXT NOT NULL,
  time_end            TEXT NOT NULL,
  max_trades_per_hour INTEGER NOT NULL CHECK (max_trades_per_hour >= 1),
  max_trades          INTEGER NOT NULL CHECK (max_trades >= 1),
  max_losses          INTEGER NOT NULL CHECK (max_losses >= 1),
  CHECK (time_end > time_start),
  CHECK (max_trades >= max_trades_per_hour),
  CHECK (max_losses <= max_trades)
);

CREATE TABLE plan_monthly (
  plan_id            TEXT PRIMARY KEY REFERENCES plans(id) ON DELETE CASCADE,
  start_capital      REAL NOT NULL CHECK (start_capital > 0),
  end_capital        REAL NOT NULL,
  daily_target       REAL NOT NULL CHECK (daily_target > 0),
  daily_max_drawdown REAL NOT NULL CHECK (daily_max_drawdown > 0),
  max_size           REAL NOT NULL CHECK (max_size > 0),
  CHECK (end_capital > start_capital)
);

CREATE TABLE plan_allocations (
  plan_id     TEXT NOT NULL REFERENCES plan_monthly(plan_id) ON DELETE CASCADE,
  symbol_code TEXT NOT NULL REFERENCES symbols(code),
  weight      REAL NOT NULL CHECK (weight > 0 AND weight <= 1),
  PRIMARY KEY (plan_id, symbol_code)
);

-- ---------- nhóm 4 · lệnh và phân tích AI ----------

CREATE TABLE trades (
  id            TEXT PRIMARY KEY,
  account_id    TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  plan_id       TEXT REFERENCES plans(id) ON DELETE SET NULL,
  symbol_code   TEXT NOT NULL REFERENCES symbols(code),
  direction     TEXT NOT NULL CHECK (direction IN ('buy','sell')),
  size          REAL NOT NULL CHECK (size > 0),
  open_price    REAL NOT NULL,
  opened_at     TEXT NOT NULL,
  close_price   REAL,                     -- NULL khi còn mở
  closed_at     TEXT,                     -- NULL khi còn mở
  pnl           REAL,                     -- gộp, chưa trừ fee; chốt lúc đóng
  stop_loss     REAL,
  take_profit   REAL,
  fee           REAL NOT NULL DEFAULT 0,  -- ĐƯỢC PHÉP ÂM (hoàn phí, swap dương)
  contract_size REAL NOT NULL,            -- CHỤP LẠI lúc mở lệnh
  note          TEXT,
  -- Ba trường đóng lệnh đi cùng nhau hoặc cùng vắng mặt. Nửa vời là dữ liệu hỏng.
  CHECK ((closed_at IS NULL AND close_price IS NULL AND pnl IS NULL)
      OR (closed_at IS NOT NULL AND close_price IS NOT NULL AND pnl IS NOT NULL)),
  CHECK (closed_at IS NULL OR closed_at >= opened_at)
);

CREATE TABLE ai_analyses (
  id           TEXT PRIMARY KEY,
  account_id   TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  scope        TEXT NOT NULL CHECK (scope IN ('market','strategy')),
  target_date  TEXT NOT NULL,
  locale       TEXT NOT NULL,
  verdict      TEXT NOT NULL CHECK (verdict IN ('match','partial_match','mismatch','no_data')),
  summary      TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  model        TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  UNIQUE (account_id, scope, target_date, locale)
);

-- ---------- nhóm 5 · dữ liệu thị trường (dùng chung, không theo tài khoản) ----------

CREATE TABLE news_articles (
  id           TEXT PRIMARY KEY,
  source       TEXT NOT NULL,
  source_lang  TEXT NOT NULL,
  title        TEXT NOT NULL,             -- nguyên văn, ngôn ngữ gốc
  summary      TEXT NOT NULL,
  url          TEXT NOT NULL UNIQUE,
  published_at TEXT NOT NULL,
  sentiment    TEXT CHECK (sentiment IN ('positive','negative','neutral')),
  is_saved     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE news_translations (
  article_id  TEXT NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
  locale      TEXT NOT NULL,
  source_hash TEXT NOT NULL,              -- hash nội dung gốc lúc dịch
  title       TEXT NOT NULL,
  summary     TEXT NOT NULL,
  model       TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  PRIMARY KEY (article_id, locale)
);

CREATE TABLE calendar_events (
  id         TEXT PRIMARY KEY,
  occurs_at  TEXT NOT NULL,
  country    TEXT NOT NULL,
  rating     INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 3),
  source_key TEXT NOT NULL UNIQUE,        -- khoá nhà cung cấp, chống trùng khi nạp lại
  actual     TEXT,
  forecast   TEXT,
  previous   TEXT
);

CREATE TABLE calendar_event_translations (
  event_id TEXT NOT NULL REFERENCES calendar_events(id) ON DELETE CASCADE,
  locale   TEXT NOT NULL,
  title    TEXT NOT NULL,
  note     TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (event_id, locale)
);

-- ---------- chỉ mục ----------
-- Bảy chỉ mục, mỗi cái phục vụ một truy vấn có thật. Đừng thêm chỉ mục "phòng
-- xa" — chúng làm chậm ghi và che mất truy vấn thực sự cần tối ưu.

CREATE INDEX ix_trades_account_closed  ON trades (account_id, closed_at);
CREATE INDEX ix_trades_account_opened  ON trades (account_id, opened_at);
CREATE INDEX ix_trades_plan            ON trades (plan_id);
CREATE INDEX ix_plans_account_tf_status ON plans (account_id, timeframe, status);
CREATE INDEX ix_calendar_occurs        ON calendar_events (occurs_at);
CREATE INDEX ix_news_published         ON news_articles (published_at DESC);
CREATE INDEX ix_refresh_user_revoked   ON refresh_tokens (user_id, revoked_at);

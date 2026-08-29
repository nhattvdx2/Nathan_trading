-- "Trading strategy" — hai danh sách ghi chú người dùng tự viết: chiến lược
-- giao dịch (kind='strategy') và bài học kinh nghiệm (kind='lesson'). Cùng
-- một hình dạng nên gộp một bảng, lọc theo `kind`, thay vì hai bảng giống hệt.
CREATE TABLE strategy_notes (
  id         TEXT PRIMARY KEY,
  account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  kind       TEXT NOT NULL CHECK (kind IN ('strategy', 'lesson')),
  title      TEXT NOT NULL,
  content    TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX ix_strategy_notes_account_kind_created
  ON strategy_notes (account_id, kind, created_at DESC);

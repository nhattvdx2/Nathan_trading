-- Thêm kind='summary' (tab "Tóm tắt nội dung") cạnh 'strategy'/'lesson' hiện có.
--
-- SQLite không có ALTER TABLE DROP CONSTRAINT — phải dựng lại bảng để nới CHECK.
CREATE TABLE strategy_notes_new (
  id         TEXT PRIMARY KEY,
  account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  kind       TEXT NOT NULL CHECK (kind IN ('strategy', 'lesson', 'summary')),
  title      TEXT NOT NULL,
  content    TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

INSERT INTO strategy_notes_new (id, account_id, kind, title, content, created_at, updated_at)
SELECT id, account_id, kind, title, content, created_at, updated_at
FROM strategy_notes;

DROP TABLE strategy_notes;
ALTER TABLE strategy_notes_new RENAME TO strategy_notes;

CREATE INDEX ix_strategy_notes_account_kind_created
  ON strategy_notes (account_id, kind, created_at DESC);

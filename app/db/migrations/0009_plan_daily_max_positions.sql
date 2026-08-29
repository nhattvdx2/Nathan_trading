-- Đổi max_trades → max_positions, và bỏ ràng buộc "max_trades >= max_trades_per_hour".
--
-- Hai con số này đo hai thứ khác nhau: max_trades_per_hour là trần LỆNH mỗi
-- giờ, còn cột này (đổi tên thành max_positions) là trần VỊ THẾ được phép mở
-- trong CẢ khung giờ của kế hoạch (time_start→time_end) — không liên quan gì
-- đến nhau, so sánh chúng bằng CHECK là sai. max_losses <= max_trades vẫn hợp
-- lý sau khi đổi tên (không lỗ nhiều vị thế hơn số vị thế cho phép) nên giữ
-- lại, chỉ đổi tên cột trong biểu thức.
--
-- SQLite không có ALTER TABLE DROP CONSTRAINT — phải dựng lại bảng.
CREATE TABLE plan_daily_new (
  plan_id             TEXT PRIMARY KEY REFERENCES plans(id) ON DELETE CASCADE,
  target_profit       REAL NOT NULL CHECK (target_profit > 0),
  max_drawdown        REAL NOT NULL CHECK (max_drawdown > 0),
  size                REAL NOT NULL CHECK (size > 0),
  time_start          TEXT NOT NULL,
  time_end            TEXT NOT NULL,
  max_trades_per_hour INTEGER NOT NULL CHECK (max_trades_per_hour >= 1),
  max_positions       INTEGER NOT NULL CHECK (max_positions >= 1),
  max_losses          INTEGER NOT NULL CHECK (max_losses >= 1),
  max_size            REAL,
  CHECK (time_end > time_start),
  CHECK (max_losses <= max_positions)
);

INSERT INTO plan_daily_new (
  plan_id, target_profit, max_drawdown, size, time_start, time_end,
  max_trades_per_hour, max_positions, max_losses, max_size
)
SELECT
  plan_id, target_profit, max_drawdown, size, time_start, time_end,
  max_trades_per_hour, max_trades, max_losses, max_size
FROM plan_daily;

DROP TABLE plan_daily;
ALTER TABLE plan_daily_new RENAME TO plan_daily;

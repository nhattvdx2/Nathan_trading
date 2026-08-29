-- Nhận định thị trường — chiến lược do người dùng tự viết và lưu lại, thay
-- cho khối "Chiến lược thực hiện" cũ (guidance AI tự sinh theo kế hoạch đang
-- active, xem app/services/overview_service.py bản trước migration này).
-- Tối đa MỘT bản ghi "đang áp dụng" mỗi tài khoản tại một thời điểm — cùng
-- khuôn với ux_plans_one_active.
CREATE TABLE market_outlooks (
  id            TEXT PRIMARY KEY,
  account_id    TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  name          TEXT NOT NULL,
  content       TEXT NOT NULL DEFAULT '',
  -- Ngày người dùng tự đặt cho chiến lược (điền ở popup tạo) — KHÁC
  -- created_at (mốc server ghi bản ghi), người dùng được phép chọn lùi ngày.
  strategy_date TEXT NOT NULL,
  is_active     INTEGER NOT NULL DEFAULT 0 CHECK (is_active IN (0,1)),
  created_at    TEXT NOT NULL
);

CREATE UNIQUE INDEX ux_market_outlooks_one_active
  ON market_outlooks (account_id)
  WHERE is_active = 1;

CREATE INDEX ix_market_outlooks_account_created
  ON market_outlooks (account_id, created_at DESC);

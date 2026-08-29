-- "Nhận định thị trường" đổi từ mô hình "một bản đang áp dụng + lịch sử" sang
-- mô hình "bảng khung thời gian": mỗi ngày tối đa 5 thẻ D/4H/1H/15M/5M, mỗi
-- thẻ là nhận định MỚI NHẤT của khung đó trong ngày (bản trùng khung cũ hơn
-- vẫn nằm trong bảng, chỉ không hiển thị — xem market_outlook_service.board).
--
-- Bỏ `name` (không cần tên chiến lược nữa) và `is_active`/chỉ mục một-bản-
-- đang-áp-dụng (khái niệm "áp dụng" không còn). Hai bản ghi có sẵn không có
-- timeframe/trend — backfill '5M'/'sideway' làm giá trị tạm, người dùng tự
-- sửa lại qua popup Sửa.
DROP INDEX IF EXISTS ux_market_outlooks_one_active;

ALTER TABLE market_outlooks
  ADD COLUMN timeframe TEXT NOT NULL DEFAULT '5M'
  CHECK (timeframe IN ('D', '4H', '1H', '15M', '5M'));

ALTER TABLE market_outlooks
  ADD COLUMN trend TEXT NOT NULL DEFAULT 'sideway'
  CHECK (trend IN ('up', 'down', 'sideway'));

ALTER TABLE market_outlooks DROP COLUMN name;
ALTER TABLE market_outlooks DROP COLUMN is_active;

CREATE INDEX ix_market_outlooks_account_date_tf
  ON market_outlooks (account_id, strategy_date, timeframe, created_at DESC);

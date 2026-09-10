-- Dữ liệu phân tích có cấu trúc cho ba khung 4H, 1H và 15M trong mục
-- "Nhận định thị trường". Mọi cột dùng chuỗi rỗng làm mặc định để các nhận
-- định cũ và hai khung D/5M tiếp tục đọc được mà không cần backfill.
ALTER TABLE market_outlooks ADD COLUMN structure TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN current_leg TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN ema TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN key_level TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN invalidation TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN h1_in_h4 TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN m15_in_h1 TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN momentum TEXT NOT NULL DEFAULT '';

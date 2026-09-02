-- "Tin nóng" — feed tapchiphowall.com/market-updates, dữ liệu DÙNG CHUNG,
-- KHÔNG theo account (giống news_articles, xem news_repo.py) — mọi tài khoản
-- nhìn thấy cùng một danh sách. Nạp bằng poll nền mỗi
-- HOT_NEWS_POLL_INTERVAL_SECONDS giây (xem app/main.py lifespan +
-- app/services/hot_news_service.py), KHÁC market_service.refresh_news (chỉ
-- gọi khi người dùng bấm nút) — tin nóng cần luôn sẵn tin mới nhất, không đợi
-- ai đó chủ động làm mới.
CREATE TABLE hot_news (
  id           TEXT PRIMARY KEY,   -- data-post-id gốc từ tapchiphowall.com, chống trùng khi poll lặp lại
  text         TEXT NOT NULL,
  source       TEXT NOT NULL,
  published_at TEXT NOT NULL,
  fetched_at   TEXT NOT NULL       -- lúc BE thấy tin này lần đầu, không phải published_at
);

CREATE INDEX ix_hot_news_published ON hot_news (published_at DESC);

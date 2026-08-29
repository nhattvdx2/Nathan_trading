-- Cho phép người dùng CHỦ ĐỘNG đánh dấu một thẻ nhận định "hết hiệu lực"
-- trước khi khung thời gian của nó tự hết hạn (ví dụ: giá đã phá vùng nhận
-- định, kịch bản không còn đúng nữa). NULL = chưa đánh dấu, thẻ theo đúng
-- luật hết hạn tự động theo khung ở app/services/market_outlook_service.py.
-- Hành động một chiều — không có API bỏ đánh dấu.
ALTER TABLE market_outlooks ADD COLUMN invalidated_at TEXT;

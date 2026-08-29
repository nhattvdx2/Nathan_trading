-- Thêm ba trường theo góp ý người dùng cho "Nhận định thị trường": vùng hỗ
-- trợ/kháng cự (hiển thị cùng dòng xu hướng trên thẻ) và lưu ý đặc biệt (hiển
-- thị tách riêng khỏi nội dung nhận định chung, giới hạn 100 ký tự ở form).
-- Cả ba đều tuỳ chọn — bản ghi cũ backfill chuỗi rỗng, panel chỉ hiển thị khi
-- có nội dung.
ALTER TABLE market_outlooks ADD COLUMN support_zone TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN resistance_zone TEXT NOT NULL DEFAULT '';
ALTER TABLE market_outlooks ADD COLUMN special_note TEXT NOT NULL DEFAULT '';

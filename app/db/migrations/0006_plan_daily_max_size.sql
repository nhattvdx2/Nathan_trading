-- "Khối lượng tối đa" cho kế hoạch ngày — trần khối lượng của MỘT VỊ THẾ sau
-- khi nhồi lệnh (xem trades.parent_trade_id, migration 0004), tách khỏi
-- `size` giờ chỉ còn nghĩa là khối lượng lệnh KHỞI ĐẦU. plan_monthly đã có
-- max_size với đúng ý nghĩa này từ đầu.
--
-- Không thêm NOT NULL/CHECK ngay ở ALTER: SQLite bắt CHECK mới phải đúng cho
-- giá trị DEFAULT dùng chung mọi dòng cũ, mà default hợp lệ duy nhất cho cột
-- mới thêm này (0) lại phạm chính CHECK (> 0). Backfill bằng size hiện có
-- (không nhồi gì thì max_size == size, hợp lý làm điểm khởi đầu) — ràng buộc
-- "bắt buộc, > 0, ≥ size" nằm ở tầng ứng dụng (schemas/plans.py,
-- plan_service._validate_daily_fields), như size vốn cũng chỉ được ép ở đó
-- khi PATCH một phần.
ALTER TABLE plan_daily ADD COLUMN max_size REAL;
UPDATE plan_daily SET max_size = size;

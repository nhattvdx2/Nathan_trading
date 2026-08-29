-- Ghi lại "thực tế" của một kế hoạch, tách khỏi effective_from/effective_to
-- (ngày người dùng ĐẶT ra khi tạo kế hoạch) — xem app/services/plan_service.py:
--
-- started_capital: chụp lại vốn hiện có (equity — đã KHÔNG tính lệnh đang mở,
-- xem app/services/account_service.py) ngay lúc kế hoạch được kích hoạt. Mốc
-- so sánh lãi/lỗ "kể từ khi kế hoạch này bắt đầu", không lẫn với biến động giá
-- của lệnh còn đang chạy tại thời điểm kích hoạt.
--
-- ended_at: lúc kế hoạch chuyển sang done/cancelled — activated_at đã có sẵn
-- làm "thời gian bắt đầu thực tế", còn thời điểm kết thúc thì trước giờ không
-- lưu ở đâu cả.
ALTER TABLE plans ADD COLUMN started_capital REAL;
ALTER TABLE plans ADD COLUMN ended_at TEXT;

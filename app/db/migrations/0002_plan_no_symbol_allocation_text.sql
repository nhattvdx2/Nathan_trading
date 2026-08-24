-- Kế hoạch không còn chọn mã giao dịch ở màn hình Kế hoạch (FE bỏ dropdown),
-- và tránh trùng lặp ý nghĩa với "chỉ một kế hoạch active mỗi khung thời gian"
-- (đã có ux_plans_one_active) — luật chồng khoảng hiệu lực theo symbol_code bỏ
-- đi ở tầng service; cột plans.symbol_code vẫn giữ NOT NULL, server tự gửi một
-- mã cố định thay người dùng, không cần đổi lược đồ bảng plans.
--
-- Phân bổ tài sản kế hoạch tháng chuyển từ danh sách trọng số phải tổng 100%
-- sang một dòng text tự do — người dùng chỉ liệt kê tài sản.
ALTER TABLE plan_monthly ADD COLUMN allocation TEXT NOT NULL DEFAULT '';

DROP TABLE plan_allocations;

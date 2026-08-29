-- Nhật ký các lần "chạy" (kích hoạt → hoàn thành/thất bại) của MỘT kế hoạch
-- THÁNG — nuôi thanh lịch sử "giai đoạn" ở FE (xem
-- app/services/plan_service.py: monthly_stage_history/reopen_monthly).
--
-- Người dùng coi các kế hoạch tháng (vd "Giai đoạn 1", "Giai đoạn 2"...) là
-- một bộ mẫu CỐ ĐỊNH, dựng sẵn để chọn nhanh — "mở lại" một kế hoạch đã
-- done/cancelled KHÔNG tạo bản ghi mới, mà đưa CHÍNH kế hoạch đó về pending
-- để chạy lại (xem reopen_monthly). plans.status chỉ giữ được trạng thái
-- HIỆN TẠI của một kế hoạch — không đủ để biết nó đã done/cancelled bao
-- nhiêu lần trước đó với kết quả gì, nên mỗi lần một kế hoạch tháng chuyển
-- sang done/cancelled, một dòng nhật ký được thêm vào đây (xem patch()),
-- độc lập với trạng thái hiện tại của plans — "mở lại" rồi chạy lại không
-- xoá hay sửa các dòng nhật ký cũ.
CREATE TABLE plan_stage_runs (
  id           TEXT PRIMARY KEY,
  plan_id      TEXT NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  account_id   TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  status       TEXT NOT NULL CHECK (status IN ('done', 'cancelled')),
  achieved_pnl REAL NOT NULL,
  occurred_at  TEXT NOT NULL
);

CREATE INDEX ix_plan_stage_runs_account_time ON plan_stage_runs (account_id, occurred_at);

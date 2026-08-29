-- Backfill started_at (migration 0007) cho các dòng đã tồn tại từ trước.
--
-- Chỉ điền được cho kế hoạch đang active: activated_at của nó vẫn còn, sao
-- chép thẳng sang started_at là giá trị chính xác. Kế hoạch đã done/cancelled
-- từ trước migration 0007 thì activated_at đã bị xoá về NULL từ lâu (theo
-- patch(), trước khi started_at tồn tại) — không còn nguồn nào để biết đúng
-- thời điểm bắt đầu thật, nên started_at của chúng vẫn để NULL thay vì đoán.
UPDATE plans SET started_at = activated_at
WHERE activated_at IS NOT NULL AND started_at IS NULL;

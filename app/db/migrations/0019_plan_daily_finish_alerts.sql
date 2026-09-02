-- Chụp lại 5 cảnh báo rủi ro (xem app/services/plan_risk.py) của một kế
-- hoạch NGÀY ngay lúc nó chuyển done/cancelled, để phục vụ review sau — xem
-- plan_service._snapshot_finish_alerts. JSON array các {code, current, limit}
-- (cùng dạng "alerts" ở GET /overview), rỗng nếu kế hoạch chưa từng active
-- hoặc không cảnh báo nào bị vượt.
ALTER TABLE plan_daily ADD COLUMN finish_alerts TEXT NOT NULL DEFAULT '[]';

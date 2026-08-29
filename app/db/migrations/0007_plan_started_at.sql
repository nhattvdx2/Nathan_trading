-- "Thời gian bắt đầu thực tế" bền vững qua done/cancelled.
--
-- activated_at bị CHECK ((status = 'active') = (activated_at IS NOT NULL)) xoá
-- về NULL ngay khi kế hoạch rời active (xem plan_service.patch), nên một khi
-- kế hoạch đã done/cancelled thì không còn cách nào biết nó từng bắt đầu lúc
-- nào. started_at ghi cùng giá trị với activated_at ngay lúc activate() nhưng
-- không bao giờ bị xoá — cặp với ended_at (migration 0005) làm khung thời
-- gian thực tế của một kế hoạch đã xong.
ALTER TABLE plans ADD COLUMN started_at TEXT;

-- Đổi luật "hiệu lực" của nhận định thị trường: bỏ hẳn khái niệm "bảng theo
-- ngày" — mỗi khung thời gian (D/4H/1H/15M/5M) giờ chỉ có TỐI ĐA MỘT thẻ đang
-- hiệu lực (invalidated_at IS NULL) tại một thời điểm, bất kể ngày tạo. Thẻ
-- MỚI TẠO của một khung tự động khiến thẻ đang hiệu lực trước đó của CÙNG
-- khung (nếu có) chuyển hết hiệu lực — xem market_outlook_service.create.
--
-- Backfill: dữ liệu cũ theo mô hình "mới nhất mỗi khung MỖI NGÀY" có thể có
-- nhiều thẻ cùng khung khác ngày đều invalidated_at NULL — chỉ giữ thẻ MỚI
-- TẠO NHẤT (theo created_at) của mỗi (account_id, timeframe) là hiệu lực,
-- invalidate hết các thẻ còn lại.
UPDATE market_outlooks
SET invalidated_at = created_at
WHERE invalidated_at IS NULL
  AND id NOT IN (
    SELECT id FROM (
      SELECT id,
             ROW_NUMBER() OVER (
               PARTITION BY account_id, timeframe
               ORDER BY created_at DESC, rowid DESC
             ) AS rn
      FROM market_outlooks
      WHERE invalidated_at IS NULL
    )
    WHERE rn = 1
  );

-- `updated_at`: mốc sửa gần nhất, phục vụ tính năng sau này (chưa dùng để
-- tính hiệu lực) — backfill bằng created_at cho bản ghi cũ.
ALTER TABLE market_outlooks ADD COLUMN updated_at TEXT NOT NULL DEFAULT '';
UPDATE market_outlooks SET updated_at = created_at WHERE updated_at = '';

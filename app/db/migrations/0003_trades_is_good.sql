-- Đánh giá thủ công một lệnh là "tốt" hay không, độc lập với lãi/lỗ (một lệnh
-- lãi vẫn có thể đi ngược kế hoạch, và ngược lại). Mặc định TRUE — ghi tay một
-- lệnh thì mặc định coi là đã theo đúng kế hoạch trừ khi người dùng bỏ tích.
ALTER TABLE trades ADD COLUMN is_good INTEGER NOT NULL DEFAULT 1;

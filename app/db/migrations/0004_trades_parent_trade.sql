-- Lệnh "nhồi thêm" (pyramid/DCA vào cùng một vị thế) tham chiếu lệnh "khởi
-- đầu" qua parent_trade_id. NULL nghĩa là chính nó là lệnh khởi đầu.
--
-- ON DELETE SET NULL, không CASCADE: xoá lệnh khởi đầu không kéo theo xoá các
-- lệnh nhồi thêm — chúng chỉ đơn giản trở thành lệnh khởi đầu độc lập (đúng
-- luật ở tầng service: một lệnh khởi đầu là lệnh có parent_trade_id NULL).
ALTER TABLE trades ADD COLUMN parent_trade_id TEXT REFERENCES trades(id) ON DELETE SET NULL;

CREATE INDEX ix_trades_parent ON trades (parent_trade_id);

-- Tài khoản giao dịch đang được chọn của người dùng, sống lâu hơn một access
-- token (15 phút): /auth/refresh chạy lại mỗi lần tải trang và cần biết phải
-- cấp claim `act` nào mà không đá người dùng về tài khoản cũ nhất.
ALTER TABLE users ADD COLUMN active_account_id TEXT REFERENCES accounts(id) ON DELETE SET NULL;

CREATE INDEX ix_accounts_user ON accounts (user_id);

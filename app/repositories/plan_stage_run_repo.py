"""plan_stage_runs — nhật ký các lần done/cancelled của một kế hoạch THÁNG.

Xem migration 0010 và app/services/plan_service.py (monthly_stage_history,
reopen_monthly) cho bối cảnh: kế hoạch tháng có thể được "mở lại" (đưa về
pending) và chạy lại nhiều lần trên CÙNG một plan_id — plans.status chỉ giữ
được trạng thái hiện tại nên mỗi lần kết thúc (done/cancelled) được chốt lại
thành một dòng ở đây, độc lập với trạng thái hiện tại của plans.
"""

from __future__ import annotations

import sqlite3


def insert(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    plan_id: str,
    account_id: str,
    status: str,
    achieved_pnl: float,
    occurred_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO plan_stage_runs (id, plan_id, account_id, status, achieved_pnl, occurred_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (run_id, plan_id, account_id, status, achieved_pnl, occurred_at),
    )


def list_by_account(conn: sqlite3.Connection, account_id: str) -> list[sqlite3.Row]:
    """Theo đúng thứ tự xảy ra — nuôi thanh lịch sử "giai đoạn"."""
    return conn.execute(
        "SELECT * FROM plan_stage_runs WHERE account_id = ? ORDER BY occurred_at ASC, rowid ASC",
        (account_id,),
    ).fetchall()

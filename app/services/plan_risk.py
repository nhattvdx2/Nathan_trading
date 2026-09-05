"""5 ngưỡng rủi ro của một kế hoạch NGÀY — dùng chung giữa
`overview_service._active_daily_plan` (kế hoạch đang active, tính lại mỗi lần
đọc) và `plan_service` (chụp lại MỘT LẦN lúc kế hoạch chuyển done/cancelled,
xem `plan_service._snapshot_finish_alerts`) để lưu lại phục vụ review sau.

Không thể suy ngược `compute()` sau khi kế hoạch đã kết thúc: `max_size` và
`trades_per_hour` là số tại THỜI ĐIỂM (khối lượng đang mở, số lệnh 1 giờ gần
nhất) — vị thế đóng hết/giờ trôi qua thì các số này tự về 0, nên phải chụp
lúc còn "sống".
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from app.core.i18n import iso_utc
from app.core.money import money
from app.repositories import trade_repo


def compute(
    conn: sqlite3.Connection, plan_id: str, activated_at: str, daily: sqlite3.Row, now: datetime,
) -> list[dict]:
    """`daily` cần có target_profit/max_drawdown/max_size/max_trades_per_hour/
    max_positions/max_losses — một Row của `plan_daily` hoặc SELECT lồng đủ
    các cột này (xem cách gọi ở `overview_service`)."""
    initial_rows = [
        t for t in trade_repo.list_by_plan_since(conn, plan_id, activated_at)
        if t["parent_trade_id"] is None
    ]
    trades = trade_repo.with_addons(conn, initial_rows)

    open_rows = [t for t in trades if t["closed_at"] is None]
    closed_rows = [t for t in trades if t["closed_at"] is not None]

    open_size_sum = money(sum(t["size"] for t in open_rows))
    positions_n = len(initial_rows)
    loss_count = sum(1 for t in closed_rows if (t["pnl"] + t["fee"]) < 0)
    done = money(sum(t["pnl"] + t["fee"] for t in closed_rows))

    one_hour_ago = iso_utc(now - timedelta(hours=1))
    last_hour_count = sum(1 for t in trades if t["opened_at"] >= one_hour_ago)

    loss_since_activation = max(0.0, -done)

    alerts: list[dict] = []
    if open_size_sum > daily["max_size"]:
        alerts.append({"code": "max_size", "current": open_size_sum, "limit": daily["max_size"]})
    if last_hour_count > daily["max_trades_per_hour"]:
        alerts.append({
            "code": "trades_per_hour", "current": last_hour_count, "limit": daily["max_trades_per_hour"],
        })
    if positions_n > daily["max_positions"]:
        alerts.append({"code": "max_positions", "current": positions_n, "limit": daily["max_positions"]})
    if loss_count > daily["max_losses"]:
        alerts.append({"code": "max_losses", "current": loss_count, "limit": daily["max_losses"]})
    if loss_since_activation > daily["max_drawdown"]:
        alerts.append({
            "code": "max_drawdown", "current": money(loss_since_activation), "limit": daily["max_drawdown"],
        })
    return alerts

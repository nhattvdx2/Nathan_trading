"""Tổng quan phiên — docs/api-overview.html.

Hai khối trong một request: bốn thẻ tổng hợp và kế hoạch ngày đang chạy.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from app.core.i18n import day_bounds, iso_utc
from app.core.money import money, ratio
from app.repositories import account_repo, trade_repo


def _cards(conn: sqlite3.Connection, account_id: str, tz, now: datetime, price_provider=None) -> dict:
    from app.services.account_service import get_account
    from app.services.trade_service import session_count

    account = get_account(conn, account_id, now, price_provider=price_provider)
    session_n, since = session_count(conn, account_id, tz, now)

    # Lãi/lỗ ở thẻ này tính THEO NGÀY — "ĐÃ CHỐT" nghĩa là lệnh ĐÓNG trong ngày
    # hôm nay (giờ địa phương), không phải tổng lãi/lỗ đã chốt từ trước tới
    # giờ. Lọc theo `closed_at` (không phải `opened_at`): một lệnh mở hôm
    # trước, đóng hôm nay VẪN được chốt hôm nay và phải cộng vào thẻ này —
    # trước đây lọc theo `opened_at` làm những lệnh "gối ngày" kiểu này biến
    # mất khỏi thẻ dù đã thực sự đóng hôm nay. Cùng quy ước với lịch sử giao
    # dịch (`trade_repo._where_closed` lọc theo `closed_at`).
    today = now.astimezone(tz).date()
    day_start, day_end = day_bounds(today, tz)
    daily_row = conn.execute(
        """
        SELECT COUNT(*) AS n, SUM(CASE WHEN (pnl - fee) > 0 THEN 1 ELSE 0 END) AS wins,
               COALESCE(SUM(pnl - fee), 0) AS total_pnl
          FROM trades
         WHERE account_id = ? AND closed_at IS NOT NULL AND closed_at >= ? AND closed_at < ?
        """,
        (account_id, day_start, day_end),
    ).fetchone()

    open_count = conn.execute(
        "SELECT COUNT(*) AS n FROM trades WHERE account_id = ? AND closed_at IS NULL",
        (account_id,),
    ).fetchone()["n"]

    return {
        "cards": {
            "equity": {
                "amount": account["equity"],
                "floating_pnl": account["breakdown"]["floating_pnl"],
            },
            "realized_pnl": {
                "amount": money(daily_row["total_pnl"]),
                "win_rate": ratio(daily_row["wins"], daily_row["n"]),
            },
            "trades_this_session": {"count": session_n, "since": since},
            "open_trades": {"count": open_count, "floating_pnl": account["breakdown"]["floating_pnl"]},
        },
        "quotes_stale": account["quotes_stale"],
    }


def _active_daily_plan(conn: sqlite3.Connection, account_id: str, now: datetime) -> dict | None:
    """Kế hoạch NGÀY đang active — Tổng quan chỉ quan tâm plan ngày, kế hoạch
    tháng có khối "chiến lược" riêng ở bảng phải (`right-panel.ts`, không đụng
    ở đây). Tiến độ so lãi/lỗ ĐÃ CHỐT của ĐÚNG các lệnh gắn plan này, TỪ LÚC
    kế hoạch được kích hoạt (`p.activated_at`) trở đi, với `target_profit` —
    không phải lãi/lỗ hôm nay toàn tài khoản (`cards.realized_pnl`) như trước:
    plan có thể kích hoạt lệch ngày lịch, và lệnh không gắn plan này không nên
    tính vào tiến độ của nó.

    Lấy nguyên các dòng lệnh (`trade_repo.list_by_plan_since`, TỪ lúc kích
    hoạt trở đi) rồi tính bằng Python — cùng phong cách với
    `plan_service._compute_result` — thay vì aggregate trong SQL, vì còn cần
    đối chiếu với 5 ngưỡng rủi ro của plan (`alerts` bên dưới) mà một câu SQL
    GROUP BY duy nhất không diễn đạt gọn được.

    `trades_entered` giữ nguyên ý nghĩa cũ: MỌI dòng lệnh gắn plan này (kể cả
    lệnh nhồi thêm qua `parent_trade_id`), không riêng vị thế gốc — khác với
    `positions_n` dùng cho cảnh báo `max_positions` bên dưới, vốn đúng nghĩa
    "vị thế" (chỉ đếm dòng có `parent_trade_id IS NULL`, như
    `plan_service._compute_result`).

    Lệnh nhồi thêm tính theo LỆNH CHA có nằm trong khung kích hoạt hay không
    (`trade_repo.with_addons` — công thức DÙNG CHUNG với
    `plan_service._compute_result`, sửa logic thì sửa ở đó), KHÔNG theo
    `opened_at`/`plan_id` của riêng nó. Trước đây một lệnh nhồi thêm vào một
    vị thế đã mở TỪ TRƯỚC lúc kích hoạt (nên lệnh cha không thuộc plan này)
    vẫn bị tính vào `trades_entered`/`done` chỉ vì bản thân nó mở sau
    `activated_at` — sai với ý nghĩa "lệnh của kế hoạch NÀY".
    """
    row = conn.execute(
        """
        SELECT p.id, p.name, p.activated_at, d.target_profit, d.max_drawdown,
               d.max_size, d.max_trades_per_hour, d.max_positions, d.max_losses
          FROM plans p
          JOIN plan_daily d ON d.plan_id = p.id
         WHERE p.account_id = ? AND p.timeframe = 'daily' AND p.status = 'active'
        """,
        (account_id,),
    ).fetchone()
    if row is None:
        return None

    initial_rows = [
        t for t in trade_repo.list_by_plan_since(conn, row["id"], row["activated_at"])
        if t["parent_trade_id"] is None
    ]
    trades = trade_repo.with_addons(conn, initial_rows)

    open_rows = [t for t in trades if t["closed_at"] is None]
    closed_rows = [t for t in trades if t["closed_at"] is not None]

    trades_entered = len(trades)
    open_trades = len(open_rows)
    open_size_sum = money(sum(t["size"] for t in open_rows))
    positions_n = len(initial_rows)
    loss_count = sum(1 for t in closed_rows if (t["pnl"] - t["fee"]) < 0)
    done = money(sum(t["pnl"] - t["fee"] for t in closed_rows))

    one_hour_ago = iso_utc(now - timedelta(hours=1))
    last_hour_count = sum(1 for t in trades if t["opened_at"] >= one_hour_ago)

    loss_since_activation = max(0.0, -done)
    drawdown_remaining = max(0.0, row["max_drawdown"] - loss_since_activation)

    alerts: list[dict] = []
    if open_size_sum > row["max_size"]:
        alerts.append({"code": "max_size", "current": open_size_sum, "limit": row["max_size"]})
    if last_hour_count > row["max_trades_per_hour"]:
        alerts.append({
            "code": "trades_per_hour", "current": last_hour_count, "limit": row["max_trades_per_hour"],
        })
    if positions_n > row["max_positions"]:
        alerts.append({"code": "max_positions", "current": positions_n, "limit": row["max_positions"]})
    if loss_count > row["max_losses"]:
        alerts.append({"code": "max_losses", "current": loss_count, "limit": row["max_losses"]})
    if loss_since_activation > row["max_drawdown"]:
        alerts.append({
            "code": "max_drawdown", "current": money(loss_since_activation), "limit": row["max_drawdown"],
        })

    return {
        "id": row["id"],
        "timeframe": "daily",
        "status": "active",
        "name": row["name"],
        "progress": {
            "done": done,
            "target": money(row["target_profit"]),
            "ratio": ratio(done, row["target_profit"]),
        },
        "trades_entered": trades_entered,
        "open_trades": open_trades,
        "drawdown_remaining": money(drawdown_remaining),
        "alerts": alerts,
    }


def get_overview(
    conn: sqlite3.Connection, account_id: str, tz, now: datetime,
    price_provider=None,
) -> dict:
    cards_block = _cards(conn, account_id, tz, now, price_provider=price_provider)
    active_plan = _active_daily_plan(conn, account_id, now)

    account_row = account_repo.get(conn, account_id)
    return {
        "as_of": iso_utc(now),
        "base_currency": account_row["base_currency"] if account_row else "USD",
        "cards": cards_block["cards"],
        "active_plan": active_plan,
        "quotes_stale": cards_block["quotes_stale"],
    }

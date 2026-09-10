"""trades.

Lệnh đang mở và lệnh đã đóng là CÙNG MỘT BẢN GHI, phân biệt bằng closed_at.
_where_closed dựng đúng một mệnh đề WHERE dùng chung cho truy vấn trang và
truy vấn tổng hợp — hai chỗ dựng điều kiện riêng sẽ làm hai con số nói khác
nhau về cùng một tập dữ liệu.
"""

from __future__ import annotations

import sqlite3

SORT_WHITELIST = {"closedAt": "closed_at", "openedAt": "opened_at", "pnl": "pnl"}


def _where_closed(
    account_id: str,
    *,
    result: str | None,
    from_utc: str | None,
    to_utc: str | None,
    symbol_code: str | None,
    plan_id: str | None,
) -> tuple[str, list]:
    parts = ["account_id = ?", "closed_at IS NOT NULL"]
    args: list = [account_id]
    if result == "win":
        parts.append("(pnl + fee) > 0")
    elif result == "loss":
        parts.append("(pnl + fee) < 0")
    if from_utc:
        parts.append("closed_at >= ?")
        args.append(from_utc)
    if to_utc:
        parts.append("closed_at < ?")
        args.append(to_utc)
    if symbol_code:
        parts.append("symbol_code = ?")
        args.append(symbol_code)
    if plan_id:
        parts.append("plan_id = ?")
        args.append(plan_id)
    return " AND ".join(parts), args


def list_closed(
    conn: sqlite3.Connection,
    account_id: str,
    *,
    result: str | None,
    from_utc: str | None,
    to_utc: str | None,
    symbol_code: str | None,
    plan_id: str | None,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
) -> tuple[list[sqlite3.Row], sqlite3.Row]:
    where, args = _where_closed(
        account_id, result=result, from_utc=from_utc, to_utc=to_utc,
        symbol_code=symbol_code, plan_id=plan_id,
    )

    summary = conn.execute(
        f"""
        SELECT COUNT(*) AS count,
               SUM(CASE WHEN (pnl + fee) > 0 THEN 1 ELSE 0 END) AS win_count,
               COALESCE(SUM(pnl + fee), 0) AS total_pnl
          FROM trades WHERE {where}
        """,
        args,
    ).fetchone()

    sort_col = SORT_WHITELIST.get(sort, "closed_at")
    dir_sql = "ASC" if direction == "asc" else "DESC"
    items = conn.execute(
        f"""
        SELECT t.*, s.price_digits FROM trades t JOIN symbols s ON s.code = t.symbol_code
         WHERE {where}
         ORDER BY t.{sort_col} {dir_sql}
         LIMIT ? OFFSET ?
        """,
        [*args, page_size, (page - 1) * page_size],
    ).fetchall()
    return items, summary


def count_closed(
    conn: sqlite3.Connection, account_id: str, *, result, from_utc, to_utc, symbol_code, plan_id
) -> int:
    where, args = _where_closed(
        account_id, result=result, from_utc=from_utc, to_utc=to_utc,
        symbol_code=symbol_code, plan_id=plan_id,
    )
    return conn.execute(f"SELECT COUNT(*) AS n FROM trades WHERE {where}", args).fetchone()["n"]


def list_open(conn: sqlite3.Connection, account_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT t.*, s.price_digits, q.mid AS quote_mid, q.updated_at AS quote_updated_at
          FROM trades t
          JOIN symbols s ON s.code = t.symbol_code
          LEFT JOIN quotes q ON q.symbol_code = t.symbol_code
         WHERE t.account_id = ? AND t.closed_at IS NULL
         ORDER BY t.opened_at DESC
        """,
        (account_id,),
    ).fetchall()


def list_position_legs(conn: sqlite3.Connection, account_id: str) -> list[sqlite3.Row]:
    """Các trường tối thiểu để gom lệnh khởi đầu và lệnh nhồi thành vị thế.

    Không giới hạn theo khoảng lịch sử: action hiện tại luôn cần hai vị thế
    hoàn tất gần nhất, kể cả khi chúng nằm ngoài trang lịch sử mặc định.
    """
    return conn.execute(
        """
        SELECT id, parent_trade_id, closed_at, pnl, fee
          FROM trades
         WHERE account_id = ?
         ORDER BY opened_at ASC
        """,
        (account_id,),
    ).fetchall()


def list_entered_since(conn: sqlite3.Connection, account_id: str, since_utc: str) -> list[sqlite3.Row]:
    """Mọi lệnh (mở lẫn đóng) có `opened_at >= since_utc` — CÙNG điều kiện với
    `session_count`, nuôi popup chi tiết của thẻ "LỆNH ĐÃ VÀO" ở Tổng quan
    (xem trade_service.list_entered_today)."""
    return conn.execute(
        """
        SELECT t.*, s.price_digits, q.mid AS quote_mid, q.updated_at AS quote_updated_at
          FROM trades t
          JOIN symbols s ON s.code = t.symbol_code
          LEFT JOIN quotes q ON q.symbol_code = t.symbol_code
         WHERE t.account_id = ? AND t.opened_at >= ?
         ORDER BY t.opened_at DESC
        """,
        (account_id, since_utc),
    ).fetchall()


def get(conn: sqlite3.Connection, account_id: str, trade_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT t.*, s.price_digits FROM trades t JOIN symbols s ON s.code = t.symbol_code "
        "WHERE t.account_id = ? AND t.id = ?",
        (account_id, trade_id),
    ).fetchone()


def list_initial(conn: sqlite3.Connection, account_id: str) -> list[sqlite3.Row]:
    """Lệnh khởi đầu (parent_trade_id NULL) — nguồn cho ô chọn "lệnh cha"."""
    return conn.execute(
        """
        SELECT * FROM trades
         WHERE account_id = ? AND parent_trade_id IS NULL
         ORDER BY opened_at DESC
        """,
        (account_id,),
    ).fetchall()


def has_children(conn: sqlite3.Connection, account_id: str, trade_id: str) -> bool:
    """True nếu có lệnh nhồi thêm nào đang trỏ về trade_id này."""
    row = conn.execute(
        "SELECT 1 FROM trades WHERE account_id = ? AND parent_trade_id = ? LIMIT 1",
        (account_id, trade_id),
    ).fetchone()
    return row is not None


def insert(conn: sqlite3.Connection, row: dict) -> None:
    """row["close_price"]/["closed_at"]/["pnl"] có thể vắng mặt — ghi tay một

    lệnh đã đóng thẳng từ POST /trades cần cả ba, mở lệnh sống thì cả ba NULL.
    """
    conn.execute(
        """
        INSERT INTO trades (id, account_id, plan_id, symbol_code, direction, size, open_price,
                             opened_at, close_price, closed_at, pnl, stop_loss, take_profit,
                             fee, contract_size, note, is_good, parent_trade_id)
        VALUES (:id, :account_id, :plan_id, :symbol_code, :direction, :size, :open_price,
                :opened_at, :close_price, :closed_at, :pnl, :stop_loss, :take_profit, :fee, :contract_size,
                :note, :is_good, :parent_trade_id)
        """,
        {"close_price": None, "closed_at": None, "pnl": None, **row},
    )


def close(conn: sqlite3.Connection, account_id: str, trade_id: str, *, close_price: float,
          closed_at: str, pnl: float, fee: float, note: str | None, is_good: bool | None) -> int:
    """Một câu UPDATE ghi cả ba trường cùng lúc — nửa vời là dữ liệu hỏng."""
    cur = conn.execute(
        """
        UPDATE trades SET close_price = ?, closed_at = ?, pnl = ?, fee = ?,
                           note = COALESCE(?, note), is_good = COALESCE(?, is_good)
         WHERE account_id = ? AND id = ? AND closed_at IS NULL
        """,
        (close_price, closed_at, pnl, fee, note, is_good, account_id, trade_id),
    )
    return cur.rowcount


def update(conn: sqlite3.Connection, account_id: str, trade_id: str, fields: dict) -> int:
    if not fields:
        return 1
    cols = ", ".join(f"{k} = ?" for k in fields)
    cur = conn.execute(
        f"UPDATE trades SET {cols} WHERE account_id = ? AND id = ?",
        [*fields.values(), account_id, trade_id],
    )
    return cur.rowcount


def delete(conn: sqlite3.Connection, account_id: str, trade_id: str) -> int:
    cur = conn.execute("DELETE FROM trades WHERE account_id = ? AND id = ?", (account_id, trade_id))
    return cur.rowcount


def list_by_plan(conn: sqlite3.Connection, plan_id: str) -> list[sqlite3.Row]:
    """Mọi lệnh (mở lẫn đóng, gốc lẫn nhồi thêm) gắn với một kế hoạch — nuôi
    khối "kết quả" khi kế hoạch đã done/cancelled."""
    return conn.execute(
        "SELECT * FROM trades WHERE plan_id = ? ORDER BY opened_at ASC", (plan_id,)
    ).fetchall()


def list_addons_by_parents(conn: sqlite3.Connection, parent_ids: list[str]) -> list[sqlite3.Row]:
    """Mọi lệnh nhồi thêm có `parent_trade_id` nằm trong `parent_ids` — dùng để
    tính khối "kết quả" của kế hoạch ngày: lệnh nhồi tính theo lệnh CHA (cha
    có nằm trong khung giờ kế hoạch hay không), không theo `plan_id`/thời gian
    mở của chính nó — xem `with_addons`."""
    if not parent_ids:
        return []
    placeholders = ",".join("?" for _ in parent_ids)
    return conn.execute(
        f"SELECT * FROM trades WHERE parent_trade_id IN ({placeholders}) ORDER BY opened_at ASC",
        parent_ids,
    ).fetchall()


def with_addons(conn: sqlite3.Connection, initial_rows: list[sqlite3.Row]) -> list[sqlite3.Row]:
    """CÔNG THỨC DÙNG CHUNG: ghép `initial_rows` (lệnh khởi đầu, đã lọc
    `parent_trade_id IS NULL` VÀ nằm trong khung giờ kế hoạch ở tầng gọi) với
    mọi lệnh nhồi thêm của CHÍNH các lệnh đó.

    Lệnh nhồi được tính theo LỆNH CHA có thuộc kế hoạch/khung giờ hay không,
    KHÔNG theo `opened_at`/`plan_id` của riêng nó — một lệnh nhồi có thể mở
    muộn hơn nhiều (thậm chí sau khi kế hoạch đã kết thúc) và vẫn phải tính,
    trong khi một lệnh nhồi thêm vào vị thế mở TỪ TRƯỚC (lệnh cha không thuộc
    kế hoạch này) thì KHÔNG được tính dù bản thân nó mở trong khung giờ.

    Đổi công thức "lệnh nhồi tính theo ai" thì sửa DUY NHẤT ở đây — điểm gọi
    chung của `plan_service._compute_result` (kết quả kế hoạch ngày đã
    done/cancelled) và `overview_service._active_daily_plan` (kế hoạch ngày
    đang active ở Tổng quan)."""
    addon_rows = list_addons_by_parents(conn, [r["id"] for r in initial_rows])
    by_id = {r["id"]: r for r in initial_rows}
    for r in addon_rows:
        by_id[r["id"]] = r
    return list(by_id.values())


def list_by_plan_since(conn: sqlite3.Connection, plan_id: str, since_utc: str) -> list[sqlite3.Row]:
    """Như `list_by_plan`, nhưng chỉ lệnh mở TỪ `since_utc` trở đi — kế hoạch
    THÁNG có thể "mở lại" (xem plan_service.reopen_monthly) và chạy lại nhiều
    lần trên cùng một plan_id; lọc theo `started_at` của LẦN CHẠY hiện tại thì
    mới tách đúng lệnh của lần này, không cộng gộp cả lệnh của lần chạy
    trước — xem plan_service.monthly_stage_history/_monthly_achieved_pnl."""
    return conn.execute(
        "SELECT * FROM trades WHERE plan_id = ? AND opened_at >= ? ORDER BY opened_at ASC",
        (plan_id, since_utc),
    ).fetchall()


def unlink_outside_window(conn: sqlite3.Connection, plan_id: str, start_utc: str, end_utc: str) -> int:
    """Gỡ plan_id của các lệnh đang gắn plan này mà `opened_at` rơi ra ngoài
    [start_utc, end_utc) — gọi khi startedAt/endedAt của plan bị sửa lại."""
    cur = conn.execute(
        "UPDATE trades SET plan_id = NULL "
        "WHERE plan_id = ? AND (opened_at < ? OR opened_at >= ?)",
        (plan_id, start_utc, end_utc),
    )
    return cur.rowcount


def link_within_window(
    conn: sqlite3.Connection, plan_id: str, account_id: str, symbol_code: str, start_utc: str, end_utc: str,
) -> int:
    """Gắn plan_id cho các lệnh CHƯA có plan_id, cùng tài khoản/mã, có `opened_at`
    rơi trong [start_utc, end_utc) — không "cướp" lệnh đã gắn plan khác."""
    cur = conn.execute(
        "UPDATE trades SET plan_id = ? "
        "WHERE account_id = ? AND symbol_code = ? AND plan_id IS NULL "
        "AND opened_at >= ? AND opened_at < ?",
        (plan_id, account_id, symbol_code, start_utc, end_utc),
    )
    return cur.rowcount


def session_count(conn: sqlite3.Connection, account_id: str, since_utc: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM trades WHERE account_id = ? AND opened_at >= ?",
        (account_id, since_utc),
    ).fetchone()["n"]

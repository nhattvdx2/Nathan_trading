"""Báo cáo hiệu suất — docs/api-reports.html.

Một request, năm chuỗi số liệu, tất cả gom từ cùng một tập lệnh đã đóng. Gom
nhóm chạy bằng strftime với độ lệch múi giờ truyền vào — hạn chế đã biết: đây
là một hằng số cho cả kỳ báo cáo nên vùng có giờ mùa hè sẽ lệch ở nửa kỳ.
Asia/Ho_Chi_Minh không có giờ mùa hè nên hiện tại không ảnh hưởng.

`_bucket_starts` dựng danh sách nhóm rỗng bằng CÁCH TÍNH NHÃN GIỐNG HỆT truy
vấn SQL (đi bộ từng tick và gọi cùng công thức nhãn), không phải một sơ đồ cửa
sổ độc lập — hai cách tính khác nhau sẽ lệch nhãn ở biên và làm rơi dữ liệu
khỏi báo cáo một cách im lặng.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.core.errors import AppError
from app.core.i18n import day_bounds, iso_utc, parse_iso, tz_offset_modifier
from app.core.money import money, ratio

MAX_POSITIONS_PER_BUCKET = 20
MAX_EQUITY_POINTS = 2000


@dataclass(frozen=True)
class TimeframeSpec:
    bucket_expr: str          # biểu thức SQLite trên (closed_at, :off)
    default_buckets: int      # "12 nhóm gần nhất" — cùng một con số cho cả năm khung
    max_days: int
    max_buckets: int
    tick: timedelta           # bước đi bộ khi dựng danh sách nhóm rỗng


_H4_EXPR = (
    "strftime('%Y-%m-%dT', closed_at, :off) || "
    # `||` binds TIGHTER than `*` in SQLite, so the hour-rounding arithmetic
    # must be fully parenthesised before concatenating — without the outer
    # parens this silently computes ('0' || hour_div4) * 4 instead and drops
    # the leading zero (e.g. "00" -> 0 -> "0").
    "substr('0' || ((CAST(strftime('%H', closed_at, :off) AS INTEGER) / 4) * 4), -2)"
)

TIMEFRAMES: dict[str, TimeframeSpec] = {
    "month": TimeframeSpec("strftime('%Y-%m', closed_at, :off)", 12, 1830, 60, timedelta(days=1)),
    "week": TimeframeSpec("strftime('%Y-W%W', closed_at, :off)", 12, 730, 104, timedelta(days=1)),
    "day": TimeframeSpec("strftime('%Y-%m-%d', closed_at, :off)", 12, 366, 366, timedelta(days=1)),
    "h4": TimeframeSpec(_H4_EXPR, 12, 62, 372, timedelta(hours=4)),
    "h1": TimeframeSpec("strftime('%Y-%m-%dT%H', closed_at, :off)", 12, 31, 744, timedelta(hours=1)),
}


def _label(moment: datetime, timeframe: str) -> str:
    """Cùng công thức nhãn với bucket_expr phía SQL — đã kiểm chứng %W của
    Python và SQLite ra cùng kết quả trên mọi mốc kiểm thử."""
    if timeframe == "month":
        return moment.strftime("%Y-%m")
    if timeframe == "week":
        return moment.strftime("%Y-W%W")
    if timeframe == "day":
        return moment.strftime("%Y-%m-%d")
    if timeframe == "h4":
        hour = (moment.hour // 4) * 4
        return f"{moment.strftime('%Y-%m-%dT')}{hour:02d}"
    return moment.strftime("%Y-%m-%dT%H")  # h1


def _floor_to_tick(moment: datetime, timeframe: str) -> datetime:
    moment = moment.replace(second=0, microsecond=0)
    if timeframe == "h4":
        return moment.replace(minute=0, hour=(moment.hour // 4) * 4)
    if timeframe == "h1":
        return moment.replace(minute=0)
    return moment.replace(hour=0, minute=0)


def _bucket_starts(from_dt: datetime, to_dt: datetime, timeframe: str, tz) -> list[tuple[str, str, str]]:
    spec = TIMEFRAMES[timeframe]
    local_to = to_dt.astimezone(tz)
    cursor = _floor_to_tick(from_dt.astimezone(tz), timeframe)

    out: list[tuple[str, str, str]] = []
    current_key: str | None = None
    current_start: datetime | None = None

    while cursor < local_to:
        key = _label(cursor, timeframe)
        if key != current_key:
            if current_key is not None:
                out.append((current_key, iso_utc(current_start), iso_utc(cursor)))
            current_key, current_start = key, cursor
        cursor += spec.tick

    if current_key is not None:
        out.append((current_key, iso_utc(current_start), iso_utc(max(cursor, local_to))))
    return out


def _default_from(timeframe: str, to_utc: str, tz, n: int) -> str:
    """`from` sao cho đi bộ tick-by-tick từ đây tới `to_utc` cho đúng N nhãn
    nhóm — không phải trừ một khoảng ngày cố định rồi để `_bucket_starts` tự
    floor xuống, vì floor sau khi trừ luôn cộng thêm một nhóm thừa ở đầu (đã
    bắt bởi test_empty_account_report: 13 nhóm thay vì 12)."""
    to_local = parse_iso(to_utc).astimezone(tz)

    if timeframe == "month":
        total = to_local.year * 12 + (to_local.month - 1) - (n - 1)
        year, month0 = divmod(total, 12)
        return day_bounds(date(year, month0 + 1, 1), tz)[0]
    if timeframe == "week":
        # Trừ đúng bội số 7 ngày giữ nguyên vị trí trong tuần %W, nên nhãn vẫn
        # thẳng hàng với truy vấn SQL dù không snap về đầu tuần dương lịch.
        start_day = to_local.date() - timedelta(days=7 * (n - 1))
        return day_bounds(start_day, tz)[0]
    if timeframe == "day":
        start_day = to_local.date() - timedelta(days=n - 1)
        return day_bounds(start_day, tz)[0]
    if timeframe == "h4":
        floor_now = to_local.replace(minute=0, second=0, microsecond=0)
        floor_now = floor_now.replace(hour=(floor_now.hour // 4) * 4)
        return iso_utc(floor_now - timedelta(hours=4 * (n - 1)))
    # h1
    floor_now = to_local.replace(minute=0, second=0, microsecond=0)
    return iso_utc(floor_now - timedelta(hours=n - 1))


def _resolve_range(
    timeframe: str, from_day: date | None, to_day: date | None, tz, now: datetime
) -> tuple[str, str]:
    spec = TIMEFRAMES[timeframe]
    to_utc = day_bounds(to_day, tz)[1] if to_day is not None else iso_utc(now)
    from_utc = (
        day_bounds(from_day, tz)[0]
        if from_day is not None
        else _default_from(timeframe, to_utc, tz, spec.default_buckets)
    )
    return from_utc, to_utc


def get_report(
    conn: sqlite3.Connection,
    account_id: str,
    *,
    timeframe: str,
    from_day: date | None,
    to_day: date | None,
    tz,
    now: datetime,
) -> dict:
    if from_day and to_day and from_day > to_day:
        raise AppError("invalid_date_range", 400, field="from", message=f"from {from_day} > to {to_day}")

    spec = TIMEFRAMES[timeframe]
    from_utc, to_utc = _resolve_range(timeframe, from_day, to_day, tz, now)

    span_days = (parse_iso(to_utc) - parse_iso(from_utc)).total_seconds() / 86400
    if span_days > spec.max_days:
        raise AppError(
            "range_too_large", 413, field="from",
            message=f"range spans {span_days:.0f} days, max {spec.max_days}",
            params={"maxDays": spec.max_days},
        )

    tz_off = tz_offset_modifier(tz, now)

    return {
        "timeframe": timeframe,
        "base_currency": "USD",
        "range": {"from": from_utc, "to": to_utc},
        "cards": _cards(conn, account_id, from_utc, to_utc),
        "equity": _equity_curve(conn, account_id, from_utc, to_utc),
        "frequency": _series(conn, account_id, timeframe, from_utc, to_utc, tz, tz_off, kind="frequency"),
        "volume": _series(conn, account_id, timeframe, from_utc, to_utc, tz, tz_off, kind="volume"),
        "pnl_by_bucket": _series(conn, account_id, timeframe, from_utc, to_utc, tz, tz_off, kind="pnl"),
        "by_symbol": _by_symbol(conn, account_id, from_utc, to_utc),
    }


def _cards(conn: sqlite3.Connection, account_id: str, from_utc: str, to_utc: str) -> dict:
    row = conn.execute(
        """
        SELECT COUNT(*) AS n,
               COALESCE(SUM(pnl - fee), 0) AS total_pnl,
               AVG(CASE WHEN (pnl - fee) > 0 THEN (pnl - fee) END) AS avg_win,
               AVG(CASE WHEN (pnl - fee) < 0 THEN (pnl - fee) END) AS avg_loss
          FROM trades
         WHERE account_id = ? AND closed_at IS NOT NULL AND closed_at >= ? AND closed_at < ?
        """,
        (account_id, from_utc, to_utc),
    ).fetchone()
    return {
        "total_pnl": money(row["total_pnl"]),
        "trade_count": row["n"] or 0,
        "avg_win": money(row["avg_win"]) if row["avg_win"] is not None else None,
        "avg_loss": money(row["avg_loss"]) if row["avg_loss"] is not None else None,
    }


def _off_bindings(spec: TimeframeSpec, tz_off: str) -> tuple[str, ...]:
    """`bucket_expr` có thể chứa `:off` nhiều lần (h4 dùng hai `strftime` con) —
    mỗi lần xuất hiện đổi thành một `?` riêng, nên phải lặp `tz_off` đúng số
    lần đó, không phải luôn một lần. Thiếu bước này ném
    `sqlite3.ProgrammingError: Incorrect number of bindings supplied` cho bất
    kỳ khung nào có nhiều hơn một `:off` (hiện chỉ có "h4")."""
    return (tz_off,) * spec.bucket_expr.count(":off")


def _series(conn, account_id, timeframe: str, from_utc, to_utc, tz, tz_off, *, kind: str) -> list[dict]:
    spec = TIMEFRAMES[timeframe]
    rows = conn.execute(
        f"""
        SELECT {spec.bucket_expr.replace(':off', '?')} AS bucket_key,
               COUNT(*) AS trades,
               SUM(CASE WHEN (pnl - fee) > 0 THEN 1 ELSE 0 END) AS wins,
               SUM(pnl - fee) AS pnl,
               SUM(open_price * size * contract_size) AS notional
          FROM trades
         WHERE account_id = ? AND closed_at IS NOT NULL AND closed_at >= ? AND closed_at < ?
         GROUP BY bucket_key
        """,
        (*_off_bindings(spec, tz_off), account_id, from_utc, to_utc),
    ).fetchall()
    by_key = {r["bucket_key"]: r for r in rows}

    positions_by_key: dict[str, list[dict]] = {}
    if kind == "volume":
        positions_by_key = _positions_by_bucket(conn, account_id, spec, from_utc, to_utc, tz_off)

    out = []
    for key, start, end in _bucket_starts(parse_iso(from_utc), parse_iso(to_utc), timeframe, tz):
        r = by_key.get(key)
        bucket = {"key": key, "start": start, "end": end}
        if kind == "frequency":
            out.append({"bucket": bucket, "count": (r["trades"] if r else 0) or 0, "wins": (r["wins"] if r else 0) or 0})
        elif kind == "volume":
            out.append({
                "bucket": bucket,
                "notional": money(r["notional"]) if r else 0.0,
                "positions": positions_by_key.get(key, []),
            })
        else:
            out.append({"bucket": bucket, "pnl": money(r["pnl"]) if r else 0.0})
    return out


def _positions_by_bucket(conn, account_id, spec: TimeframeSpec, from_utc, to_utc, tz_off) -> dict[str, list[dict]]:
    rows = conn.execute(
        f"""
        SELECT {spec.bucket_expr.replace(':off', '?')} AS bucket_key,
               symbol_code, direction, size, (pnl - fee) AS pnl
          FROM trades
         WHERE account_id = ? AND closed_at IS NOT NULL AND closed_at >= ? AND closed_at < ?
         ORDER BY ABS(pnl - fee) DESC
        """,
        (*_off_bindings(spec, tz_off), account_id, from_utc, to_utc),
    ).fetchall()
    out: dict[str, list[dict]] = {}
    for r in rows:
        bucket_list = out.setdefault(r["bucket_key"], [])
        if len(bucket_list) < MAX_POSITIONS_PER_BUCKET:
            bucket_list.append(
                {"symbol_code": r["symbol_code"], "direction": r["direction"], "size": r["size"], "pnl": money(r["pnl"])}
            )
    return out


def _by_symbol(conn: sqlite3.Connection, account_id: str, from_utc: str, to_utc: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT symbol_code, COUNT(*) AS n,
               SUM(CASE WHEN (pnl - fee) > 0 THEN 1 ELSE 0 END) AS wins,
               SUM(pnl - fee) AS pnl
          FROM trades
         WHERE account_id = ? AND closed_at IS NOT NULL AND closed_at >= ? AND closed_at < ?
         GROUP BY symbol_code
         ORDER BY pnl DESC
        """,
        (account_id, from_utc, to_utc),
    ).fetchall()
    return [
        {"symbol_code": r["symbol_code"], "count": r["n"], "win_rate": ratio(r["wins"], r["n"]), "pnl": money(r["pnl"])}
        for r in rows
    ]


def _equity_curve(conn: sqlite3.Connection, account_id: str, from_utc: str, to_utc: str) -> list[dict]:
    """Chuỗi sự kiện, không phải chuỗi theo nhóm. Điểm neo đầu tiên mang số dư
    TRƯỚC khoảng đang xem — không có nó, đường cong bắt đầu từ 0 và người xem
    tưởng tài khoản mới mở."""
    account_row = conn.execute(
        "SELECT initial_capital FROM accounts WHERE id = ?", (account_id,)
    ).fetchone()
    initial_capital = account_row["initial_capital"] if account_row else 0.0

    before_cf = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN direction = 'deposit' THEN amount ELSE -amount END), 0) AS n "
        "FROM cash_flows WHERE account_id = ? AND occurred_at < ?",
        (account_id, from_utc),
    ).fetchone()["n"]
    before_pnl = conn.execute(
        "SELECT COALESCE(SUM(pnl - fee), 0) AS n FROM trades "
        "WHERE account_id = ? AND closed_at IS NOT NULL AND closed_at < ?",
        (account_id, from_utc),
    ).fetchone()["n"]
    anchor_balance = money(initial_capital + before_cf + before_pnl)

    cash_events = conn.execute(
        "SELECT occurred_at AS at, CASE WHEN direction = 'deposit' THEN amount ELSE -amount END AS delta "
        "FROM cash_flows WHERE account_id = ? AND occurred_at >= ? AND occurred_at < ?",
        (account_id, from_utc, to_utc),
    ).fetchall()

    trade_events = conn.execute(
        "SELECT closed_at AS at, symbol_code, direction, size, (pnl - fee) AS delta FROM trades "
        "WHERE account_id = ? AND closed_at IS NOT NULL AND closed_at >= ? AND closed_at < ? "
        "ORDER BY closed_at",
        (account_id, from_utc, to_utc),
    ).fetchall()

    # Gom lệnh đóng cùng một khắc thành một điểm.
    trades_by_moment: dict[str, list[sqlite3.Row]] = {}
    for row in trade_events:
        trades_by_moment.setdefault(row["at"], []).append(row)

    points: list[dict] = [{"at": from_utc, "delta": 0.0, "positions": []}]
    for row in cash_events:
        points.append({"at": row["at"], "delta": money(row["delta"]), "positions": []})
    for moment, rows in trades_by_moment.items():
        delta = money(sum(r["delta"] for r in rows))
        positions = [
            {"symbol_code": r["symbol_code"], "direction": r["direction"], "size": r["size"], "pnl": money(r["delta"])}
            for r in rows
        ]
        points.append({"at": moment, "delta": delta, "positions": positions})

    points.sort(key=lambda p: p["at"])

    if len(points) - 1 > MAX_EQUITY_POINTS:
        points = _downsample(points, MAX_EQUITY_POINTS)

    balance = anchor_balance
    out = []
    for point in points:
        balance = money(balance + point["delta"])
        out.append({"at": point["at"], "balance": balance, "delta": point["delta"], "positions": point["positions"]})
    return out


def _downsample(points: list[dict], target: int) -> list[dict]:
    """Gộp sự kiện theo nhóm khi vượt quá số điểm cho phép. Giữ điểm neo đầu
    tiên nguyên vẹn; positions bị cắt bớt là phần duy nhất mất mát."""
    anchor, rest = points[0], points[1:]
    if not rest:
        return points

    bucket_span = max(1, len(rest) // target)
    grouped: list[dict] = [anchor]
    for i in range(0, len(rest), bucket_span):
        chunk = rest[i : i + bucket_span]
        delta = money(sum(p["delta"] for p in chunk))
        positions = [pos for p in chunk for pos in p["positions"]]
        positions.sort(key=lambda p: abs(p["pnl"]), reverse=True)
        grouped.append({"at": chunk[-1]["at"], "delta": delta, "positions": positions[:MAX_POSITIONS_PER_BUCKET]})
    return grouped

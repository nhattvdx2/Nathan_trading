"""Kế hoạch giao dịch — docs/api-plans.html.

Nhóm nhiều luật nghiệp vụ nhất trong hệ thống. Hai điểm mấu chốt:
- Kích hoạt dựa vào chỉ mục một phần ux_plans_one_active để thắng cuộc đua
  giữa hai request đồng thời — service bắt IntegrityError và dịch nó.
- tradeCount luôn là COUNT(*) tính lại, không phải cột lưu sẵn.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.core.errors import AppError
from app.core.i18n import iso_utc, parse_iso
from app.core.money import money
from app.core.security import new_id
from app.db.connection import transaction
from app.repositories import plan_repo, plan_stage_run_repo, symbol_repo, trade_repo


# --------------------------------------------------------------------- output

def _shape_daily(row: sqlite3.Row) -> dict:
    return {
        "target_profit": money(row["target_profit"]),
        "max_drawdown": money(row["max_drawdown"]),
        "size": row["size"],
        "time_start": row["time_start"],
        "time_end": row["time_end"],
        "max_trades_per_hour": row["max_trades_per_hour"],
        "max_positions": row["max_positions"],
        "max_losses": row["max_losses"],
        "max_size": row["max_size"],
    }


def _shape_monthly(row: sqlite3.Row) -> dict:
    return {
        "start_capital": money(row["start_capital"]),
        "end_capital": money(row["end_capital"]),
        "daily_target": money(row["daily_target"]),
        "daily_max_drawdown": money(row["daily_max_drawdown"]),
        "max_size": row["max_size"],
        "allocation": row["allocation"],
    }


_FINISHED_STATUSES = {"done", "cancelled"}


def _window_seconds(time_start: str, time_end: str) -> float:
    """`time_end`/`time_start` là "HH:MM" cùng ngày, đã được validate `end > start`."""
    start_h, start_m = (int(part) for part in time_start.split(":"))
    end_h, end_m = (int(part) for part in time_end.split(":"))
    return float((end_h * 60 + end_m) - (start_h * 60 + start_m)) * 60


def _compute_result(conn: sqlite3.Connection, plan_id: str, daily: sqlite3.Row) -> dict:
    """Khối "kết quả" của một kế hoạch ngày đã done/cancelled — luôn trả về dữ
    liệu dù kế hoạch chưa vào lệnh nào (0 vị thế vẫn là một kết quả hợp lệ,
    khác với "chưa tính").

    "Tổng thời gian" lấy từ khung giờ đã đặt sẵn (`time_start`/`time_end`) chứ
    không phải `activated_at`→`ended_at`: `activated_at` bị patch() xoá về NULL
    ngay khi kế hoạch rời trạng thái active (xem `patch`), nên không còn tồn
    tại lúc kế hoạch đã done/cancelled.

    "Vị thế" (`positions`) CHỈ đếm lệnh khởi đầu (`parent_trade_id IS NULL`)
    đã gắn kế hoạch này — tức có thời gian mở nằm trong khung `startedAt`→
    `endedAt` của kế hoạch (linking ở `_resync_trade_links`/`open_trade`).
    "Lệnh" (`orders`) CỘNG THÊM mọi lệnh nhồi thêm của CHÍNH CÁC lệnh khởi đầu
    đó — xét theo lệnh CHA có nằm trong khung giờ hay không, KHÔNG theo thời
    gian mở/`plan_id` của riêng lệnh nhồi (một lệnh nhồi có thể mở muộn hơn,
    thậm chí sau `endedAt`, vẫn tính vào kế hoạch nếu lệnh cha thuộc kế hoạch
    này) — xem trade_repo.with_addons (công thức dùng chung với
    overview_service._active_daily_plan). Lợi nhuận (`achieved_pnl`) tính
    trên cả hai loại lệnh này.
    """
    initial_rows = [r for r in trade_repo.list_by_plan(conn, plan_id) if r["parent_trade_id"] is None]
    rows = trade_repo.with_addons(conn, initial_rows)

    positions = len(initial_rows)
    closed = [r for r in rows if r["closed_at"] is not None]

    win_count = sum(1 for r in closed if (r["pnl"] - r["fee"]) > 0)
    loss_count = sum(1 for r in closed if (r["pnl"] - r["fee"]) < 0)
    achieved_pnl = money(sum((r["pnl"] - r["fee"]) for r in closed))

    durations = [
        (parse_iso(r["closed_at"]) - parse_iso(r["opened_at"])).total_seconds() for r in closed
    ]
    busy_seconds = sum(durations)
    avg_trade_seconds = busy_seconds / len(durations) if durations else None

    total_seconds = _window_seconds(daily["time_start"], daily["time_end"])
    rest_seconds = max(total_seconds - busy_seconds, 0.0)

    target_profit = daily["target_profit"]
    return {
        "positions": positions,
        "orders": len(rows),
        "win_count": win_count,
        "loss_count": loss_count,
        "achieved_pnl": achieved_pnl,
        "avg_trade_seconds": avg_trade_seconds,
        "total_seconds": total_seconds,
        "rest_seconds": rest_seconds,
        "verdict": "pass" if achieved_pnl >= target_profit else "fail",
    }


def _shape_plan(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    out = {
        "id": row["id"],
        "timeframe": row["timeframe"],
        "status": row["status"],
        "name": row["name"],
        "symbol_code": row["symbol_code"],
        "direction": row["direction"],
        "strategy": row["strategy"],
        "effective_from": row["effective_from"],
        "effective_to": row["effective_to"],
        "activated_at": row["activated_at"],
        "started_at": row["started_at"],
        "ended_at": row["ended_at"],
        "started_capital": row["started_capital"],
        "created_at": row["created_at"],
        "trade_count": row["trade_count"],
        "daily": None,
        "monthly": None,
        "result": None,
    }
    if row["timeframe"] == "daily":
        daily = plan_repo.get_daily(conn, row["id"])
        if daily is not None:
            out["daily"] = _shape_daily(daily)
        if daily is not None and row["status"] in _FINISHED_STATUSES:
            out["result"] = _compute_result(conn, row["id"], daily)
    else:
        monthly = plan_repo.get_monthly(conn, row["id"])
        if monthly is not None:
            out["monthly"] = _shape_monthly(monthly)
    return out


def get(conn: sqlite3.Connection, account_id: str, plan_id: str) -> dict:
    row = plan_repo.get(conn, account_id, plan_id)
    if row is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    return _shape_plan(conn, row)


def list_plans(
    conn: sqlite3.Connection, account_id: str, *, timeframe: str | None, status: str | None
) -> list[dict]:
    rows = plan_repo.list_by(conn, account_id, timeframe=timeframe, status=status)
    return [_shape_plan(conn, r) for r in rows]


def _monthly_achieved_pnl_since(conn: sqlite3.Connection, plan_id: str, since_utc: str) -> float:
    """Lãi/lỗ thực tế của một kế hoạch THÁNG, chỉ tính lệnh mở TỪ `since_utc`
    (thường là `started_at` của LẦN CHẠY hiện tại) — kế hoạch có thể "mở lại"
    và chạy nhiều lần trên cùng plan_id, lọc theo mốc này để không cộng gộp
    lệnh của lần chạy trước vào kết quả lần này."""
    rows = trade_repo.list_by_plan_since(conn, plan_id, since_utc)
    closed = [r for r in rows if r["closed_at"] is not None]
    return money(sum((r["pnl"] - r["fee"]) for r in closed))


def monthly_stage_history(conn: sqlite3.Connection, account_id: str) -> list[dict]:
    """Chuỗi "giai đoạn" của kế hoạch tháng — nuôi thanh lịch sử ở đầu tab
    "Kế hoạch giao dịch tháng" trên FE.

    Người dùng coi các kế hoạch tháng (vd "Giai đoạn 1", "Giai đoạn 2"...) là
    một bộ mẫu CỐ ĐỊNH, dựng sẵn để chọn nhanh — "mở lại" một kế hoạch đã kết
    thúc không tạo bản ghi mới, mà đưa CHÍNH nó về pending để chạy lại (xem
    `reopen_monthly`). Vì vậy KHÔNG thể suy ra thanh này từ trạng thái HIỆN
    TẠI của bảng `plans` — một kế hoạch có thể đã done/cancelled nhiều lần
    với kết quả khác nhau. Nguồn thật là `plan_stage_runs`, một dòng nhật ký
    mỗi lần kết thúc (xem `_log_monthly_finish`, gọi từ `patch()`):
    - Mỗi lần "Hoàn thành" (done): mũi tên mang lãi/lỗ thực tế, giai đoạn KẾ
      TIẾP lên một bậc.
    - Mỗi lần "Thất bại" (cancelled): mũi tên mang lãi/lỗ thực tế, giai đoạn
      KẾ TIẾP quay lại giai đoạn 1.
    Kế hoạch tháng đang "active" (nếu có, tối đa một) được nối thêm ở CUỐI
    làm nút hiện tại, mũi tên còn để trống vì chưa có kết cục. Kế hoạch
    "pending" (chưa từng chạy, hoặc đã chạy nhưng đang chờ "mở lại" lần nữa)
    không xuất hiện — thanh trống cho tới lần kích hoạt đầu tiên.
    """
    runs = plan_stage_run_repo.list_by_account(conn, account_id)

    items: list[dict] = []
    stage = 1
    for run in runs:
        plan = plan_repo.get(conn, account_id, run["plan_id"])
        items.append({
            "id": run["id"],
            "name": plan["name"] if plan is not None else "",
            "status": run["status"],
            "stage": stage,
            "achieved_pnl": run["achieved_pnl"],
        })
        if run["status"] == "done":
            stage += 1
        elif run["status"] == "cancelled":
            stage = 1

    active = plan_repo.get_active_monthly(conn, account_id)
    if active is not None:
        items.append({
            "id": f"active:{active['id']}",
            "name": active["name"],
            "status": "active",
            "stage": stage,
            "achieved_pnl": None,
        })
    return items


def _log_monthly_finish(conn: sqlite3.Connection, current: dict, occurred_at: str) -> None:
    """Chốt một dòng nhật ký "giai đoạn" ngay trước khi một kế hoạch THÁNG
    chuyển sang done/cancelled — gọi từ `patch()`, bên trong transaction của
    nó. `current` là bản ghi TRƯỚC khi patch, `current["started_at"]` vẫn còn
    là mốc bắt đầu của lần chạy vừa kết thúc."""
    achieved_pnl = _monthly_achieved_pnl_since(conn, current["id"], current["started_at"])
    plan_stage_run_repo.insert(
        conn,
        run_id=new_id(),
        plan_id=current["id"],
        account_id=current["account_id"],
        status=current["status"],
        achieved_pnl=achieved_pnl,
        occurred_at=occurred_at,
    )


def reopen_monthly(conn: sqlite3.Connection, account_id: str, plan_id: str, now: datetime) -> dict:
    """"Mở lại" một kế hoạch THÁNG đã kết thúc (done/cancelled) — đưa CHÍNH
    kế hoạch đó (không tạo bản ghi mới) về "pending" để chạy lại.

    Kết cục của lần chạy VỪA XONG đã được chốt vào `plan_stage_runs` lúc nó
    chuyển sang done/cancelled (xem `_log_monthly_finish`) nên không mất khi
    kế hoạch chạy lại — thanh lịch sử "giai đoạn" giữ nguyên dòng đó, chỉ
    thêm dòng MỚI khi kế hoạch này done/cancelled lần kế tiếp.
    """
    current = plan_repo.get(conn, account_id, plan_id)
    if current is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    if current["timeframe"] != "monthly":
        raise AppError(
            "plan_reopen_not_allowed", 409,
            message=f"plan {plan_id} is daily; only monthly plans can be reopened",
        )
    if current["status"] not in _FINISHED_STATUSES:
        raise AppError(
            "plan_reopen_not_allowed", 409,
            message=f"plan {plan_id} is {current['status']}, must be done/cancelled to reopen",
        )

    with transaction(conn):
        plan_repo.update_plan(conn, account_id, plan_id, {"status": "pending", "ended_at": None})

    return get(conn, account_id, plan_id)


# ------------------------------------------------------------------ tạo mới

def _check_symbol(conn: sqlite3.Connection, code: str, field: str) -> None:
    symbol = symbol_repo.get_symbol(conn, code)
    if symbol is None:
        raise AppError("symbol_not_found", 404, field=field, message=f"unknown symbol {code}")
    if not symbol["is_active"]:
        raise AppError("symbol_inactive", 422, field=field, message=f"symbol {code} is inactive")


def _validate_daily_fields(d: dict) -> None:
    """Ràng buộc liên trường của tab ngày. CHECK trong SQL là lưới an toàn
    cuối cùng — không phải chỗ sinh mã lỗi có ngữ cảnh cho client."""
    if d["time_end"] <= d["time_start"]:
        raise AppError(
            "time_end_must_follow_start", 422, field="timeEnd",
            message=f"timeEnd {d['time_end']} <= timeStart {d['time_start']}",
        )
    # KHÔNG so max_positions với max_trades_per_hour — hai con số đo hai thứ
    # khác nhau (trần vị thế cho cả khung giờ plan, và trần lệnh mỗi giờ),
    # không liên quan nên không ràng buộc lẫn nhau.
    if d["max_losses"] > d["max_positions"]:
        raise AppError(
            "validation_failed", 422, field="maxLosses",
            message=f"maxLosses {d['max_losses']} > maxPositions {d['max_positions']}",
        )
    if d["max_size"] < d["size"]:
        raise AppError(
            "validation_failed", 422, field="maxSize",
            message=f"maxSize {d['max_size']} < size {d['size']}",
        )


def _validate_monthly_fields(m: dict) -> None:
    if m["end_capital"] <= m["start_capital"]:
        raise AppError(
            "end_capital_must_exceed_start", 422, field="endCapital",
            message=f"endCapital {m['end_capital']} <= startCapital {m['start_capital']}",
            params={"min": m["start_capital"]},
        )


def create(conn: sqlite3.Connection, account_id: str, body: dict, now: datetime) -> dict:
    if body["timeframe"] == "daily":
        _validate_daily_fields(body)
    else:
        _validate_monthly_fields(body)

    _check_symbol(conn, body["symbol_code"], "symbolCode")

    plan_id = new_id()
    with transaction(conn):
        plan_repo.insert_plan(
            conn,
            plan_id=plan_id,
            account_id=account_id,
            timeframe=body["timeframe"],
            name=body["name"],
            symbol_code=body["symbol_code"],
            direction=body["direction"],
            strategy=body["strategy"],
            effective_from=body["effective_from"],
            effective_to=body["effective_to"],
            created_at=iso_utc(now),
        )
        if body["timeframe"] == "daily":
            plan_repo.insert_daily(conn, plan_id, body)
        else:
            plan_repo.insert_monthly(conn, plan_id, body)

    return get(conn, account_id, plan_id)


# ------------------------------------------------------------------ sửa

_STATUS_TRANSITIONS = {
    "pending": {"cancelled"},
    "active": {"done", "cancelled", "pending"},
    # "done"/"cancelled" là ngõ cụt qua PATCH — "mở lại" một kế hoạch THÁNG đã
    # kết thúc đi qua reopen_monthly() (POST /plans/{id}/reopen), tạo một bản
    # sao mới chứ KHÔNG hồi trạng thái của bản ghi cũ, để lịch sử "giai đoạn"
    # giữ nguyên kết cục đã có (xem monthly_stage_history).
    "done": set(),
    "cancelled": set(),
}

_DAILY_FIELDS = {
    "target_profit", "max_drawdown", "size", "time_start", "time_end",
    "max_trades_per_hour", "max_positions", "max_losses", "max_size",
}
_MONTHLY_FIELDS = {
    "start_capital", "end_capital", "daily_target", "daily_max_drawdown", "max_size", "allocation",
}
_PLAN_FIELDS = {"name", "direction", "strategy", "effective_from", "effective_to"}

# started_at/ended_at: hai trường DUY NHẤT còn sửa được sau khi kế hoạch đã
# done/cancelled — mọi trường khác bị khoá hẳn (xem nhánh "đã khoá" bên dưới).
# Không ảnh hưởng total_seconds/rest_seconds của result: khối đó cố ý tính từ
# time_start/time_end cấu hình sẵn, không phải started_at/ended_at thực tế —
# xem _compute_result. NHƯNG có ảnh hưởng gián tiếp tới positions/orders/
# win_count/loss_count/achieved_pnl: sửa xong, _resync_trade_links() chạy lại
# để lệnh nào rơi ra ngoài khung giờ mới thì gỡ plan_id, lệnh nào rơi vào mà
# chưa gắn plan nào thì gắn vào plan này — xem _resync_trade_links.
_TIMING_FIELDS = {"started_at", "ended_at"}


def _validate_timing_fields(started_at: str | None, ended_at: str | None) -> None:
    if started_at is not None and ended_at is not None and parse_iso(ended_at) < parse_iso(started_at):
        raise AppError(
            "ended_at_must_follow_started_at", 422, field="endedAt",
            message=f"endedAt {ended_at} < startedAt {started_at}",
        )


def _resync_trade_links(
    conn: sqlite3.Connection, plan_id: str, account_id: str, symbol_code: str,
    started_at: str, ended_at: str,
) -> None:
    """Đồng bộ lại lệnh↔kế hoạch theo khung giờ startedAt/endedAt mới.

    Gỡ lệnh đang gắn plan này mà giờ rơi ra ngoài khung mới; gắn thêm lệnh cùng
    tài khoản/mã đang chưa có plan nào mà rơi vào khung mới. KHÔNG đụng lệnh đã
    gắn một plan KHÁC — resync chỉ chăm sóc đúng phạm vi của plan đang sửa.
    """
    trade_repo.unlink_outside_window(conn, plan_id, started_at, ended_at)
    trade_repo.link_within_window(conn, plan_id, account_id, symbol_code, started_at, ended_at)


def patch(conn: sqlite3.Connection, account_id: str, plan_id: str, fields: dict, now: datetime) -> dict:
    current = plan_repo.get(conn, account_id, plan_id)
    if current is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")

    # Chụp lại TRƯỚC khi block "status" bên dưới có thể tự thêm "ended_at" vào
    # fields (lúc chuyển done/cancelled) — nếu tính từ fields đã bị thêm, một
    # lệnh chuyển trạng thái bình thường sẽ bị hiểu nhầm thành "đang sửa
    # timing" và ăn nhầm lỗi plan_not_finished.
    timing_level = {k: v for k, v in fields.items() if k in _TIMING_FIELDS}

    if "status" in fields:
        target = fields["status"]
        if target not in _STATUS_TRANSITIONS.get(current["status"], set()):
            raise AppError(
                "plan_already_active", 409,
                message=f"cannot move plan {plan_id} from {current['status']} to {target}",
            )
        if target != "active" and current["activated_at"] is not None:
            fields = {**fields, "activated_at": None}
        # "Kết thúc thực tế" — chỉ done/cancelled tính là kết thúc, hạ xuống
        # pending không phải (kế hoạch có thể được kích hoạt lại sau).
        if target in ("done", "cancelled"):
            fields = {**fields, "ended_at": iso_utc(now)}

    if timing_level:
        if current["status"] not in _FINISHED_STATUSES:
            raise AppError(
                "plan_not_finished", 409,
                message=f"plan {plan_id} is {current['status']}, "
                        f"startedAt/endedAt only editable after done/cancelled",
            )
        merged_started = timing_level.get("started_at", current["started_at"])
        merged_ended = timing_level.get("ended_at", current["ended_at"])
        _validate_timing_fields(merged_started, merged_ended)

    if current["status"] in ("done", "cancelled") and set(fields) - {"status"} - _TIMING_FIELDS:
        raise AppError(
            "plan_already_active", 409,
            message=f"plan {plan_id} is {current['status']} and cannot be edited",
        )

    plan_level = {
        k: v for k, v in fields.items()
        if k in _PLAN_FIELDS or k in ("status", "activated_at", "ended_at") or k in _TIMING_FIELDS
    }
    daily_level = {k: v for k, v in fields.items() if k in _DAILY_FIELDS}
    monthly_level = {k: v for k, v in fields.items() if k in _MONTHLY_FIELDS}

    if daily_level and current["timeframe"] == "daily":
        existing_daily = plan_repo.get_daily(conn, plan_id)
        _validate_daily_fields({**dict(existing_daily), **daily_level})

    if monthly_level and current["timeframe"] == "monthly":
        existing_monthly = plan_repo.get_monthly(conn, plan_id)
        _validate_monthly_fields({**dict(existing_monthly), **monthly_level})

    finishing_monthly = (
        "status" in fields
        and fields["status"] in ("done", "cancelled")
        and current["timeframe"] == "monthly"
    )

    with transaction(conn):
        if finishing_monthly:
            # PHẢI chốt nhật ký TRƯỚC update_plan bên dưới: _log_monthly_finish
            # đọc current["status"] (giá trị MỚI, "done"/"cancelled") và
            # current["started_at"] (mốc bắt đầu của lần chạy vừa xong) —
            # gán tay vì `current` là Row chụp trước patch, chưa phản ánh
            # target status.
            _log_monthly_finish(
                conn,
                {**dict(current), "status": fields["status"]},
                fields["ended_at"],
            )
        if plan_level:
            plan_repo.update_plan(conn, account_id, plan_id, plan_level)
        if daily_level:
            plan_repo.update_daily(conn, plan_id, daily_level)
        if monthly_level:
            plan_repo.update_monthly(conn, plan_id, monthly_level)
        if timing_level and merged_started is not None and merged_ended is not None:
            _resync_trade_links(
                conn, plan_id, account_id, current["symbol_code"], merged_started, merged_ended,
            )

    return get(conn, account_id, plan_id)


# ------------------------------------------------------------------ kích hoạt

def activate(conn: sqlite3.Connection, account_id: str, plan_id: str, now: datetime) -> dict:
    current = plan_repo.get(conn, account_id, plan_id)
    if current is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    if current["status"] != "pending":
        raise AppError(
            "plan_already_active", 409,
            message=f"plan {plan_id} is {current['status']}, cannot activate",
        )

    # Chụp "vốn khởi điểm" của kế hoạch — equity hiện tại, đã KHÔNG tính lãi/lỗ
    # trôi của lệnh đang mở (xem app/services/account_service.py). Đọc trước
    # transaction: chỉ là SELECT, không cần khoá cùng phần ghi bên dưới.
    from app.services.account_service import get_account
    started_capital = get_account(conn, account_id, now)["equity"]

    try:
        with transaction(conn):
            demoted = plan_repo.deactivate_active(conn, account_id, current["timeframe"])
            updated = plan_repo.activate(conn, account_id, plan_id, iso_utc(now), started_capital)
            if updated == 0:
                raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    except sqlite3.IntegrityError as error:
        # Đụng ux_plans_one_active: một request khác đã kích hoạt một kế hoạch
        # khác trong lúc này thắng cuộc đua.
        raise AppError(
            "plan_already_active", 409,
            message=f"race on activating plan {plan_id}: {error}",
        ) from error

    activated_row = plan_repo.get(conn, account_id, plan_id)
    return {
        "activated": {
            "id": activated_row["id"],
            "status": activated_row["status"],
            "activated_at": activated_row["activated_at"],
            "started_capital": activated_row["started_capital"],
        },
        "demoted": (
            {"id": demoted["id"], "status": "pending", "activated_at": None, "started_capital": None}
            if demoted is not None
            else None
        ),
    }


# ------------------------------------------------------------------ xoá

def delete(conn: sqlite3.Connection, account_id: str, plan_id: str) -> None:
    current = plan_repo.get(conn, account_id, plan_id)
    if current is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    if current["status"] == "active":
        raise AppError("plan_is_active", 409, message=f"plan {plan_id} is active")

    count = plan_repo.trade_count(conn, plan_id)
    # Kế hoạch đã done/cancelled: xoá vẫn được dù còn lệnh gắn vào — trades.plan_id
    # là FK "ON DELETE SET NULL" (PRAGMA foreign_keys=ON bật ở mọi connection,
    # xem app/db/connection.py) nên DB tự gỡ plan_id về NULL, KHÔNG xoá lệnh,
    # lịch sử giao dịch giữ nguyên. pending: giữ nguyên luật cũ, chặn xoá nếu
    # còn lệnh — bình thường không nên có, có nghĩa là dữ liệu bất thường cần
    # xem lại tay.
    if count > 0 and current["status"] not in _FINISHED_STATUSES:
        raise AppError(
            "plan_has_trades", 409,
            message=f"plan {plan_id} still has {count} trades",
            params={"count": count},
        )

    plan_repo.delete(conn, account_id, plan_id)

"""Tổng quan phiên — docs/api-overview.html.

Ba khối trong một request: bốn thẻ tổng hợp, kế hoạch ngày đang chạy, và
hướng dẫn chiến lược. Guidance là ngoại lệ duy nhất trong hệ thống được phép tự
gọi provider mà không cần người dùng bấm nút — ba rào chắn giữ nó không lan ra:
một lần mỗi ngày mỗi ngôn ngữ, hạn 5 giây, và thất bại không phải lỗi (null).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime

from app.core.i18n import iso_utc
from app.core.money import money, ratio
from app.core.security import new_id
from app.repositories import account_repo, ai_repo


def _cards(conn: sqlite3.Connection, account_id: str, tz, now: datetime) -> dict:
    from app.services.account_service import get_account
    from app.services.trade_service import session_count

    account = get_account(conn, account_id, now)
    session_n, since = session_count(conn, account_id, tz, now)

    win_count_row = conn.execute(
        "SELECT COUNT(*) AS n, SUM(CASE WHEN (pnl - fee) > 0 THEN 1 ELSE 0 END) AS wins "
        "FROM trades WHERE account_id = ? AND closed_at IS NOT NULL",
        (account_id,),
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
                "amount": account["breakdown"]["realized_pnl"],
                "win_rate": ratio(win_count_row["wins"], win_count_row["n"]),
            },
            "trades_this_session": {"count": session_n, "since": since},
            "open_trades": {"count": open_count, "floating_pnl": account["breakdown"]["floating_pnl"]},
        },
        "quotes_stale": account["quotes_stale"],
    }


def _active_daily_plan(conn: sqlite3.Connection, account_id: str) -> dict | None:
    row = conn.execute(
        """
        SELECT p.id, p.name, d.target_profit, d.max_drawdown,
               COALESCE(SUM(CASE WHEN t.closed_at IS NOT NULL THEN t.pnl - t.fee END), 0) AS done,
               COUNT(t.id) AS trades_entered,
               SUM(CASE WHEN t.closed_at IS NULL THEN 1 ELSE 0 END) AS open_trades
          FROM plans p
          JOIN plan_daily d ON d.plan_id = p.id
          LEFT JOIN trades t ON t.plan_id = p.id
         WHERE p.account_id = ? AND p.timeframe = 'daily' AND p.status = 'active'
         GROUP BY p.id, p.name, d.target_profit, d.max_drawdown
        """,
        (account_id,),
    ).fetchone()
    if row is None:
        return None

    done = money(row["done"] or 0)
    drawdown_remaining = max(0.0, row["max_drawdown"] - max(0.0, -done))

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
        "trades_entered": row["trades_entered"] or 0,
        "open_trades": row["open_trades"] or 0,
        "drawdown_remaining": money(drawdown_remaining),
    }


def _guidance(
    conn: sqlite3.Connection, account_id: str, locale: str, today: date, active_plan: dict | None,
    now: datetime, provider,
) -> dict | None:
    if active_plan is None:
        return None

    cached = ai_repo.get(conn, account_id, "strategy", today.isoformat(), locale)
    if cached is not None:
        payload = json.loads(cached["payload_json"])
        return {
            "lang": locale,
            "is_fallback_lang": False,
            "current": payload.get("current", ""),
            "after": payload.get("after", ""),
        }

    try:
        result = provider.guidance(active_plan=active_plan, locale=locale)
    except Exception:
        return None

    ai_repo.upsert(
        conn,
        analysis_id=new_id(),
        account_id=account_id,
        scope="strategy",
        target_date=today.isoformat(),
        locale=locale,
        verdict="no_data",
        summary=result.get("current", ""),
        payload_json=json.dumps(result),
        model=result.get("model", "unknown"),
        now=iso_utc(now),
    )
    return {
        "lang": locale,
        "is_fallback_lang": False,
        "current": result.get("current", ""),
        "after": result.get("after", ""),
    }


def get_overview(conn: sqlite3.Connection, account_id: str, locale: str, tz, now: datetime, provider=None) -> dict:
    cards_block = _cards(conn, account_id, tz, now)
    active_plan = _active_daily_plan(conn, account_id)

    guidance = None
    if active_plan is not None and provider is not None:
        today = now.astimezone(tz).date()
        guidance = _guidance(conn, account_id, locale, today, active_plan, now, provider)

    account_row = account_repo.get(conn, account_id)
    return {
        "as_of": iso_utc(now),
        "base_currency": account_row["base_currency"] if account_row else "USD",
        "cards": cards_block["cards"],
        "active_plan": active_plan,
        "guidance": guidance,
        "quotes_stale": cards_block["quotes_stale"],
    }

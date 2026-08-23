"""ai_analyses — scope 'market' (khối AI phân tích) và 'strategy' (guidance)."""

from __future__ import annotations

import sqlite3


def get(conn: sqlite3.Connection, account_id: str, scope: str, target_date: str, locale: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM ai_analyses WHERE account_id = ? AND scope = ? AND target_date = ? AND locale = ?",
        (account_id, scope, target_date, locale),
    ).fetchone()


def upsert(
    conn: sqlite3.Connection,
    *,
    analysis_id: str,
    account_id: str,
    scope: str,
    target_date: str,
    locale: str,
    verdict: str,
    summary: str,
    payload_json: str,
    model: str,
    now: str,
) -> None:
    conn.execute(
        """
        INSERT INTO ai_analyses (id, account_id, scope, target_date, locale, verdict, summary,
                                  payload_json, model, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (account_id, scope, target_date, locale) DO UPDATE SET
          verdict = excluded.verdict, summary = excluded.summary,
          payload_json = excluded.payload_json, model = excluded.model, created_at = excluded.created_at
        """,
        (analysis_id, account_id, scope, target_date, locale, verdict, summary, payload_json, model, now),
    )

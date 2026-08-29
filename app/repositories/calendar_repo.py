"""calendar_events · calendar_event_translations — dữ liệu dùng chung.

Nguồn lịch (tapchiphowall) trả tên sự kiện bằng tiếng Việt — ngược với tin tức,
vốn lấy từ RSS tiếng Anh. calendar_events không có cột title ở tầng gốc như
news_articles, nên 'vi' đóng vai trò bản gốc để COALESCE về khi locale đang
dùng chưa có bản dịch, cùng khuôn mẫu với symbol_repo.list_symbols.
"""

from __future__ import annotations

import sqlite3


def list_events(
    conn: sqlite3.Connection,
    locale: str,
    *,
    from_utc: str,
    to_utc: str,
    min_rating: int,
    country: str | None = None,
) -> list[sqlite3.Row]:
    country_clause = "AND e.country = ?" if country is not None else ""
    params: list[str | int] = [locale, from_utc, to_utc, min_rating]
    if country is not None:
        params.append(country)
    return conn.execute(
        f"""
        SELECT e.*,
               t_loc.title AS t_title, t_loc.note AS t_note,
               t_vi.title  AS vi_title, t_vi.note  AS vi_note,
               (t_loc.title IS NOT NULL) AS has_locale
          FROM calendar_events e
          LEFT JOIN calendar_event_translations t_loc ON t_loc.event_id = e.id AND t_loc.locale = ?
          LEFT JOIN calendar_event_translations t_vi  ON t_vi.event_id  = e.id AND t_vi.locale  = 'vi'
         WHERE e.occurs_at >= ? AND e.occurs_at < ? AND e.rating >= ? {country_clause}
         ORDER BY e.occurs_at ASC
        """,
        params,
    ).fetchall()


def upsert_event(conn: sqlite3.Connection, row: dict) -> str:
    existing = conn.execute(
        "SELECT id FROM calendar_events WHERE source_key = ?", (row["source_key"],)
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE calendar_events SET occurs_at = ?, country = ?, rating = ?, actual = ?, "
            "forecast = ?, previous = ? WHERE id = ?",
            (row["occurs_at"], row["country"], row["rating"], row["actual"],
             row["forecast"], row["previous"], existing["id"]),
        )
        return existing["id"]
    conn.execute(
        """
        INSERT INTO calendar_events (id, occurs_at, country, rating, source_key, actual, forecast, previous)
        VALUES (:id, :occurs_at, :country, :rating, :source_key, :actual, :forecast, :previous)
        """,
        row,
    )
    return row["id"]


def upsert_translation(
    conn: sqlite3.Connection, *, event_id: str, locale: str, title: str, note: str
) -> None:
    conn.execute(
        """
        INSERT INTO calendar_event_translations (event_id, locale, title, note)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (event_id, locale) DO UPDATE SET title = excluded.title, note = excluded.note
        """,
        (event_id, locale, title, note),
    )

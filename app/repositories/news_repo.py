"""news_articles · news_translations — dữ liệu dùng chung, không theo tài khoản."""

from __future__ import annotations

import sqlite3


def list_articles(
    conn: sqlite3.Connection, locale: str, *, limit: int, saved: bool | None,
    from_utc: str | None, to_utc: str | None,
) -> list[sqlite3.Row]:
    sql = [
        "SELECT a.*, t.title AS t_title, t.summary AS t_summary",
        "FROM news_articles a",
        "LEFT JOIN news_translations t ON t.article_id = a.id AND t.locale = ?",
    ]
    args: list = [locale]
    where = []
    if saved is not None:
        where.append("a.is_saved = ?")
        args.append(1 if saved else 0)
    if from_utc:
        where.append("a.published_at >= ?")
        args.append(from_utc)
    if to_utc:
        where.append("a.published_at < ?")
        args.append(to_utc)
    if where:
        sql.append("WHERE " + " AND ".join(where))
    sql.append("ORDER BY a.published_at DESC LIMIT ?")
    args.append(limit)
    return conn.execute(" ".join(sql), args).fetchall()


def get_article_by_url(conn: sqlite3.Connection, url: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM news_articles WHERE url = ?", (url,)).fetchone()


def get_article(conn: sqlite3.Connection, article_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM news_articles WHERE id = ?", (article_id,)).fetchone()


def upsert_article(conn: sqlite3.Connection, row: dict) -> str:
    existing = get_article_by_url(conn, row["url"])
    if existing:
        conn.execute(
            "UPDATE news_articles SET title = ?, summary = ?, sentiment = ? WHERE id = ?",
            (row["title"], row["summary"], row["sentiment"], existing["id"]),
        )
        return existing["id"]
    conn.execute(
        """
        INSERT INTO news_articles (id, source, source_lang, title, summary, url, published_at,
                                    sentiment, is_saved)
        VALUES (:id, :source, :source_lang, :title, :summary, :url, :published_at, :sentiment, 0)
        """,
        row,
    )
    return row["id"]


def set_saved(conn: sqlite3.Connection, article_id: str, is_saved: bool) -> int:
    cur = conn.execute(
        "UPDATE news_articles SET is_saved = ? WHERE id = ?", (1 if is_saved else 0, article_id)
    )
    return cur.rowcount


def upsert_translation(
    conn: sqlite3.Connection, *, article_id: str, locale: str, source_hash: str,
    title: str, summary: str, model: str, now: str,
) -> None:
    conn.execute(
        """
        INSERT INTO news_translations (article_id, locale, source_hash, title, summary, model, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (article_id, locale) DO UPDATE SET
          source_hash = excluded.source_hash, title = excluded.title, summary = excluded.summary,
          model = excluded.model, created_at = excluded.created_at
        """,
        (article_id, locale, source_hash, title, summary, model, now),
    )


def get_translation(conn: sqlite3.Connection, article_id: str, locale: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM news_translations WHERE article_id = ? AND locale = ?",
        (article_id, locale),
    ).fetchone()


def delete_expired(conn: sqlite3.Connection, before_utc: str) -> int:
    """Xoá bài cũ hơn hạn lưu trữ, TRỪ bài đã lưu (is_saved = 1)."""
    cur = conn.execute(
        "DELETE FROM news_articles WHERE published_at < ? AND is_saved = 0", (before_utc,)
    )
    return cur.rowcount

from __future__ import annotations

import json
import hashlib
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class MarketNewsStore:
    def __init__(self, path: Path, retention_days: int = 90, translation_engine: str = "") -> None:
        self.path = path
        self.retention_days = retention_days
        self.translation_engine = translation_engine
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS market_news (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    source_key TEXT NOT NULL,
                    logo TEXT NOT NULL,
                    official INTEGER NOT NULL DEFAULT 0,
                    url TEXT NOT NULL DEFAULT '',
                    published_at TEXT NOT NULL,
                    published_ts INTEGER NOT NULL,
                    market TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    assets_json TEXT NOT NULL DEFAULT '[]',
                    sentiment TEXT NOT NULL DEFAULT 'neutral',
                    sentiment_score REAL NOT NULL DEFAULT 0,
                    impact INTEGER NOT NULL DEFAULT 1,
                    topics_json TEXT NOT NULL DEFAULT '[]',
                    watchlist INTEGER NOT NULL DEFAULT 0,
                    saved INTEGER NOT NULL DEFAULT 0,
                    fetched_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_market_news_published
                    ON market_news(published_ts DESC);
                CREATE INDEX IF NOT EXISTS idx_market_news_saved
                    ON market_news(saved, published_ts DESC);
                CREATE TABLE IF NOT EXISTS market_news_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS market_news_translations (
                    article_id TEXT NOT NULL,
                    language TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    source_hash TEXT NOT NULL,
                    engine TEXT NOT NULL DEFAULT '',
                    translated_at INTEGER NOT NULL,
                    PRIMARY KEY (article_id, language),
                    FOREIGN KEY (article_id) REFERENCES market_news(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS youtube_news_summaries (
                    video_id TEXT NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    channel_title TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    duration TEXT NOT NULL,
                    caption_language TEXT NOT NULL,
                    transcript_excerpt TEXT NOT NULL,
                    transcript_hash TEXT NOT NULL,
                    summary_json TEXT NOT NULL,
                    engine TEXT NOT NULL,
                    summarized_at INTEGER NOT NULL,
                    PRIMARY KEY (video_id, transcript_hash, engine)
                );
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(market_news_translations)")
            }
            if "engine" not in columns:
                connection.execute(
                    "ALTER TABLE market_news_translations ADD COLUMN engine TEXT NOT NULL DEFAULT ''"
                )

    @staticmethod
    def _source_hash(title: str, summary: str) -> str:
        return hashlib.sha256(f"{title}\0{summary}".encode("utf-8")).hexdigest()

    @staticmethod
    def _article_from_row(row: sqlite3.Row) -> dict[str, Any]:
        value = dict(row)
        value["official"] = bool(value.pop("official"))
        value["watchlist"] = bool(value.pop("watchlist"))
        value["saved"] = bool(value.pop("saved"))
        value["timestamp"] = value.pop("published_ts")
        age_seconds = max(0, int(time.time()) - value["timestamp"])
        if age_seconds < 60:
            value["age"] = "Vừa xong"
        elif age_seconds < 3600:
            value["age"] = f"{age_seconds // 60} phút trước"
        elif age_seconds < 86400:
            value["age"] = f"{age_seconds // 3600} giờ trước"
        else:
            value["age"] = f"{age_seconds // 86400} ngày trước"
        value["assets"] = json.loads(value.pop("assets_json"))
        value["topics"] = json.loads(value.pop("topics_json"))
        value.pop("fetched_at", None)
        return value

    def upsert_articles(self, articles: list[dict[str, Any]]) -> dict[str, int]:
        inserted = 0
        updated = 0
        fetched_at = int(time.time())
        with self._lock, self._connect() as connection:
            for article in articles:
                article_id = str(article["id"])
                url = str(article.get("url") or "")
                if url:
                    existing = connection.execute(
                        "SELECT id FROM market_news WHERE url = ? LIMIT 1", (url,)
                    ).fetchone()
                    if existing:
                        article_id = existing["id"]
                exists = connection.execute(
                    "SELECT 1 FROM market_news WHERE id = ?", (article_id,)
                ).fetchone()
                connection.execute(
                    """
                    INSERT INTO market_news (
                        id, source, source_key, logo, official, url, published_at,
                        published_ts, market, title, summary, assets_json, sentiment,
                        sentiment_score, impact, topics_json, watchlist, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        source = excluded.source,
                        source_key = excluded.source_key,
                        logo = excluded.logo,
                        official = excluded.official,
                        url = excluded.url,
                        published_at = excluded.published_at,
                        published_ts = excluded.published_ts,
                        market = excluded.market,
                        title = excluded.title,
                        summary = excluded.summary,
                        assets_json = excluded.assets_json,
                        sentiment = excluded.sentiment,
                        sentiment_score = excluded.sentiment_score,
                        impact = excluded.impact,
                        topics_json = excluded.topics_json,
                        watchlist = excluded.watchlist,
                        fetched_at = excluded.fetched_at
                    """,
                    (
                        article_id,
                        str(article.get("source") or ""),
                        str(article.get("source_key") or ""),
                        str(article.get("logo") or ""),
                        int(bool(article.get("official"))),
                        url,
                        str(article.get("published_at") or ""),
                        int(article.get("timestamp") or fetched_at),
                        str(article.get("market") or "forex"),
                        str(article.get("title") or ""),
                        str(article.get("summary") or ""),
                        json.dumps(article.get("assets") or [], ensure_ascii=False),
                        str(article.get("sentiment") or "neutral"),
                        float(article.get("sentiment_score") or 0),
                        max(1, min(10, int(article.get("impact") or 1))),
                        json.dumps(article.get("topics") or [], ensure_ascii=False),
                        int(bool(article.get("watchlist"))),
                        fetched_at,
                    ),
                )
                if exists:
                    updated += 1
                else:
                    inserted += 1
        return {"inserted": inserted, "updated": updated}

    def prune(self, now: int | None = None) -> int:
        cutoff = int(now or time.time()) - self.retention_days * 86400
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM market_news WHERE published_ts < ? AND saved = 0", (cutoff,)
            )
            return cursor.rowcount

    def set_refresh_metadata(self, sources: dict[str, Any], fetched_at: str) -> None:
        with self._lock, self._connect() as connection:
            for key, value in {
                "sources": json.dumps(sources, ensure_ascii=False),
                "last_fetched_at": fetched_at,
            }.items():
                connection.execute(
                    "INSERT INTO market_news_meta(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )

    def _metadata(self, connection: sqlite3.Connection) -> dict[str, str]:
        return {row["key"]: row["value"] for row in connection.execute("SELECT key, value FROM market_news_meta")}

    def snapshot(self, limit: int = 500) -> dict[str, Any]:
        safe_limit = max(1, min(int(limit), 2000))
        with self._lock, self._connect() as connection:
            latest_rows = connection.execute(
                "SELECT * FROM market_news ORDER BY published_ts DESC LIMIT ?", (safe_limit,)
            ).fetchall()
            saved_rows = connection.execute(
                "SELECT * FROM market_news WHERE saved = 1 ORDER BY published_ts DESC"
            ).fetchall()
            metadata = self._metadata(connection)
            total = connection.execute("SELECT COUNT(*) FROM market_news").fetchone()[0]
            saved = connection.execute("SELECT COUNT(*) FROM market_news WHERE saved = 1").fetchone()[0]
        rows_by_id = {row["id"]: row for row in latest_rows}
        rows_by_id.update({row["id"]: row for row in saved_rows})
        rows = sorted(rows_by_id.values(), key=lambda row: row["published_ts"], reverse=True)
        try:
            sources = json.loads(metadata.get("sources", "{}"))
        except json.JSONDecodeError:
            sources = {}
        articles = [self._article_from_row(row) for row in rows]
        translations = self.get_translations([article["id"] for article in articles], "vi")
        for article in articles:
            article["translations"] = {}
            if article["id"] in translations:
                article["translations"]["vi"] = translations[article["id"]]
        return {
            "articles": articles,
            "sources": sources,
            "last_fetched_at": metadata.get("last_fetched_at", ""),
            "storage": {"total": total, "saved": saved, "retention_days": self.retention_days},
        }

    def get_articles(self, article_ids: list[str]) -> list[dict[str, Any]]:
        ids = list(dict.fromkeys(str(item) for item in article_ids if item))
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM market_news WHERE id IN ({placeholders})", ids
            ).fetchall()
        by_id = {row["id"]: self._article_from_row(row) for row in rows}
        return [by_id[article_id] for article_id in ids if article_id in by_id]

    def get_translations(
        self, article_ids: list[str], language: str
    ) -> dict[str, dict[str, str]]:
        ids = list(dict.fromkeys(str(item) for item in article_ids if item))
        if not ids:
            return {}
        placeholders = ",".join("?" for _ in ids)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT t.article_id, t.title, t.summary, t.source_hash,
                       n.title AS original_title, n.summary AS original_summary
                FROM market_news_translations t
                JOIN market_news n ON n.id = t.article_id
                WHERE t.language = ? AND t.engine = ? AND t.article_id IN ({placeholders})
                """,
                [language, self.translation_engine, *ids],
            ).fetchall()
        return {
            row["article_id"]: {"title": row["title"], "summary": row["summary"]}
            for row in rows
            if row["source_hash"]
            == self._source_hash(row["original_title"], row["original_summary"])
        }

    def save_translations(
        self, language: str, translations: dict[str, dict[str, str]]
    ) -> None:
        if not translations:
            return
        translated_at = int(time.time())
        with self._lock, self._connect() as connection:
            for article_id, translated in translations.items():
                article = connection.execute(
                    "SELECT title, summary FROM market_news WHERE id = ?", (article_id,)
                ).fetchone()
                if not article:
                    continue
                connection.execute(
                    """
                    INSERT INTO market_news_translations (
                        article_id, language, title, summary, source_hash, engine, translated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(article_id, language) DO UPDATE SET
                        title = excluded.title,
                        summary = excluded.summary,
                        source_hash = excluded.source_hash,
                        engine = excluded.engine,
                        translated_at = excluded.translated_at
                    """,
                    (
                        article_id,
                        language,
                        str(translated.get("title") or ""),
                        str(translated.get("summary") or ""),
                        self._source_hash(article["title"], article["summary"]),
                        self.translation_engine,
                        translated_at,
                    ),
                )

    def set_saved(self, article_id: str, saved: bool) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "UPDATE market_news SET saved = ? WHERE id = ?", (int(saved), article_id)
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute("SELECT * FROM market_news WHERE id = ?", (article_id,)).fetchone()
        return self._article_from_row(row)

    def get_youtube_summary(
        self, video_id: str, source_hash: str, engine: str
    ) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM youtube_news_summaries
                WHERE video_id = ? AND transcript_hash = ? AND engine = ?
                """,
                (video_id, source_hash, engine),
            ).fetchone()
        if not row:
            return None
        return self._youtube_summary_from_row(row)

    def save_youtube_summary(
        self, transcript: dict[str, Any], summary: dict[str, Any], engine: str
    ) -> dict[str, Any]:
        metadata = transcript.get("metadata") if isinstance(transcript.get("metadata"), dict) else {}
        caption = transcript.get("caption") if isinstance(transcript.get("caption"), dict) else {}
        transcript_text = str(transcript.get("transcript") or "")
        excerpt = transcript_text[:1800]
        summarized_at = int(time.time())
        row = {
            "video_id": str(transcript.get("video_id") or ""),
            "url": str(transcript.get("url") or ""),
            "title": str(metadata.get("title") or ""),
            "channel_title": str(metadata.get("channel_title") or ""),
            "published_at": str(metadata.get("published_at") or ""),
            "duration": str(metadata.get("duration") or ""),
            "caption_language": str(caption.get("language") or ""),
            "transcript_excerpt": excerpt,
            "transcript_hash": str(transcript.get("transcript_hash") or ""),
            "summary_json": json.dumps(summary, ensure_ascii=False),
            "engine": engine,
            "summarized_at": summarized_at,
        }
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO youtube_news_summaries (
                    video_id, url, title, channel_title, published_at, duration,
                    caption_language, transcript_excerpt, transcript_hash,
                    summary_json, engine, summarized_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id, transcript_hash, engine) DO UPDATE SET
                    url = excluded.url,
                    title = excluded.title,
                    channel_title = excluded.channel_title,
                    published_at = excluded.published_at,
                    duration = excluded.duration,
                    caption_language = excluded.caption_language,
                    transcript_excerpt = excluded.transcript_excerpt,
                    transcript_hash = excluded.transcript_hash,
                    summary_json = excluded.summary_json,
                    engine = excluded.engine,
                    summarized_at = excluded.summarized_at
                """,
                (
                    row["video_id"],
                    row["url"],
                    row["title"],
                    row["channel_title"],
                    row["published_at"],
                    row["duration"],
                    row["caption_language"],
                    row["transcript_excerpt"],
                    row["transcript_hash"],
                    row["summary_json"],
                    row["engine"],
                    row["summarized_at"],
                ),
            )
        return self._youtube_summary_from_mapping(row)

    @staticmethod
    def _youtube_summary_from_row(row: sqlite3.Row) -> dict[str, Any]:
        return MarketNewsStore._youtube_summary_from_mapping(dict(row))

    @staticmethod
    def _youtube_summary_from_mapping(row: dict[str, Any]) -> dict[str, Any]:
        try:
            summary = json.loads(str(row.get("summary_json") or "{}"))
        except json.JSONDecodeError:
            summary = {}
        return {
            "video_id": row.get("video_id", ""),
            "url": row.get("url", ""),
            "metadata": {
                "title": row.get("title", ""),
                "channel_title": row.get("channel_title", ""),
                "published_at": row.get("published_at", ""),
                "duration": row.get("duration", ""),
            },
            "caption": {"language": row.get("caption_language", "")},
            "transcript_excerpt": row.get("transcript_excerpt", ""),
            "transcript_hash": row.get("transcript_hash", ""),
            "summary": summary,
            "engine": row.get("engine", ""),
            "summarized_at": row.get("summarized_at", 0),
        }

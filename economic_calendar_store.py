from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class EconomicCalendarStore:
    def __init__(self, path: Path, retention_days: int = 90) -> None:
        self.path = path
        self.retention_days = retention_days
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS economic_events (
                    id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    event_at TEXT NOT NULL,
                    event_ts INTEGER NOT NULL DEFAULT 0,
                    time_label TEXT NOT NULL,
                    country TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    name TEXT NOT NULL,
                    importance INTEGER NOT NULL DEFAULT 1,
                    actual TEXT NOT NULL,
                    forecast TEXT NOT NULL,
                    previous TEXT NOT NULL,
                    fetched_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_economic_events_time
                    ON economic_events(event_ts, event_at);
                CREATE TABLE IF NOT EXISTS economic_calendar_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def upsert(self, events: list[dict[str, Any]]) -> dict[str, int]:
        inserted = 0
        updated = 0
        fetched_at = int(time.time())
        with self._lock, self._connect() as connection:
            for event in events:
                exists = connection.execute(
                    "SELECT 1 FROM economic_events WHERE id = ?", (event["id"],)
                ).fetchone()
                connection.execute(
                    """
                    INSERT INTO economic_events (
                        id, provider, source_url, event_at, event_ts, time_label,
                        country, currency, name, importance, actual, forecast,
                        previous, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        source_url = excluded.source_url,
                        event_at = excluded.event_at,
                        event_ts = excluded.event_ts,
                        time_label = excluded.time_label,
                        country = excluded.country,
                        currency = excluded.currency,
                        name = excluded.name,
                        importance = excluded.importance,
                        actual = excluded.actual,
                        forecast = excluded.forecast,
                        previous = excluded.previous,
                        fetched_at = excluded.fetched_at
                    """,
                    (
                        event["id"], event["provider"], event["source_url"],
                        event["event_at"], int(event.get("timestamp") or 0), event["time"],
                        event["country"], event["currency"], event["name"],
                        int(event["importance"]), event["actual"], event["forecast"],
                        event["previous"], fetched_at,
                    ),
                )
                inserted += int(not exists)
                updated += int(bool(exists))
        return {"inserted": inserted, "updated": updated}

    def set_status(self, result: dict[str, Any]) -> None:
        values = {
            "last_attempt_at": str(result.get("fetched_at") or int(time.time())),
            "last_ok": json.dumps(bool(result.get("ok"))),
            "last_error": str(result.get("error") or ""),
            "provider": str(result.get("provider") or "tapchiphowall"),
            "source_url": str(
                result.get("source_url") or "https://tapchiphowall.com/economic-calendar"
            ),
        }
        if result.get("ok"):
            values["last_success_at"] = values["last_attempt_at"]
        with self._lock, self._connect() as connection:
            for key, value in values.items():
                connection.execute(
                    "INSERT INTO economic_calendar_meta(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )

    def prune(self, now: int | None = None) -> int:
        cutoff = int(now or time.time()) - self.retention_days * 86400
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM economic_events WHERE event_ts > 0 AND event_ts < ?", (cutoff,)
            )
            return cursor.rowcount

    def remove_other_providers(self, provider: str) -> int:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM economic_events WHERE provider <> ?", (provider,)
            )
            return cursor.rowcount

    def snapshot(self, limit: int = 1000) -> dict[str, Any]:
        safe_limit = max(1, min(int(limit), 2000))
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM economic_events ORDER BY event_ts, event_at LIMIT ?", (safe_limit,)
            ).fetchall()
            meta = {
                row["key"]: row["value"]
                for row in connection.execute("SELECT key, value FROM economic_calendar_meta")
            }
        events = []
        for row in rows:
            event = dict(row)
            event["timestamp"] = event.pop("event_ts")
            event["time"] = event.pop("time_label")
            event.pop("fetched_at", None)
            events.append(event)
        return {
            "events": events,
            "provider": meta.get("provider", "tapchiphowall"),
            "source_url": meta.get(
                "source_url", "https://tapchiphowall.com/economic-calendar"
            ),
            "status": {
                "ok": meta.get("last_ok") == "true",
                "error": meta.get("last_error", ""),
                "last_attempt_at": int(meta.get("last_attempt_at", "0")),
                "last_success_at": int(meta.get("last_success_at", "0")),
            },
        }

"""Tin nóng — tapchiphowall.com/market-updates. Dữ liệu DÙNG CHUNG, không theo
account (giống market_service.list_news, xem hot_news_repo).

`list_recent()` luôn đọc cache, không bao giờ gọi provider trong đường
request — khác `market_service.refresh_news` (chỉ gọi khi người dùng bấm
nút), việc gọi ra ngoài ở đây do poll NỀN đảm nhiệm: `poll_once()` chạy trong
vòng lặp asyncio ở app/main.py lifespan, cứ HOT_NEWS_POLL_INTERVAL_SECONDS
giây một lần — tin nóng cần luôn sẵn tin mới nhất trong DB cho MỌI người xem,
không đợi ai đó chủ động bấm làm mới.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from app.core.i18n import iso_utc
from app.db.connection import transaction
from app.repositories import hot_news_repo


def list_recent(conn: sqlite3.Connection, limit: int) -> list[dict]:
    return [dict(r) for r in hot_news_repo.list_recent(conn, limit)]


async def poll_once(conn: sqlite3.Connection, provider, *, now: datetime, retention_days: int) -> int:
    """Gọi provider, lưu tin mới, dọn tin quá hạn lưu trữ — chạy trong một
    transaction. Trả số tin MỚI vừa thêm (0 nếu không có tin mới hoặc nguồn
    lỗi — provider.fetch() tự nuốt lỗi mạng/parse, xem HotNewsProvider)."""
    items = await provider.fetch()
    with transaction(conn):
        inserted = hot_news_repo.upsert_many(conn, items, iso_utc(now))
        before = iso_utc(now - timedelta(days=retention_days))
        hot_news_repo.delete_expired(conn, before)
    return inserted

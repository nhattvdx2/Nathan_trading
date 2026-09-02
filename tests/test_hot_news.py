"""Tin nóng — parser tapchiphowall.com, poll nền (dedup/dọn quá hạn), và
GET /market/hot-news (đọc cache). Không có endpoint nào kích hoạt poll_once()
(chỉ vòng lặp nền ở app/main.py gọi) nên khác đa số test trong repo (chỉ gọi
qua HTTP, xem tests/conftest.py) — parser và poll_once() được test trực tiếp
vì không có đường HTTP nào khác chạm tới chúng."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.db.connection import connect, transaction
from app.providers.hot_news import parse_market_updates
from app.repositories import hot_news_repo
from app.services import hot_news_service
from tests.fakes import FakeHotNewsProvider


def test_parse_market_updates_extracts_articles_in_order():
    html = """
    <div name="post-list" class="posts-list">
      <article data-post-id="a1" class="post-item">
        <div class="post-body"><p class="post-text">Tin thứ nhất
          <a href="/stock/AAPL" class="ticker-nav-link">AAPL</a> có diễn biến mới.</p></div>
        <div class="post-footer"><span class="post-source">
          <time datetime="2026-08-31T21:09:00+00:00">31 phút trước</time></span></div>
      </article>
      <article data-post-id="a2" class="post-item">
        <div class="post-body"><p class="post-text">Tin thứ hai.</p></div>
        <div class="post-footer"><span class="post-source">
          <time datetime="2026-08-31T20:17:38+00:00">1 giờ trước</time></span></div>
      </article>
    </div>
    """
    items = parse_market_updates(html)
    assert [i["id"] for i in items] == ["a1", "a2"]
    assert items[0]["text"] == "Tin thứ nhất AAPL có diễn biến mới."
    assert items[0]["published_at"] == "2026-08-31T21:09:00Z"
    assert items[0]["source"] == "tapchiphowall.com"
    assert items[1]["published_at"] == "2026-08-31T20:17:38Z"


def test_parse_market_updates_skips_article_missing_time():
    html = """
    <article data-post-id="a1" class="post-item">
      <p class="post-text">Thiếu giờ đăng, không lấy được.</p>
    </article>
    """
    assert parse_market_updates(html) == []


def test_parse_market_updates_skips_article_missing_text():
    html = """
    <article data-post-id="a1" class="post-item">
      <p class="post-text"></p>
      <time datetime="2026-08-31T21:09:00+00:00">31 phút trước</time>
    </article>
    """
    assert parse_market_updates(html) == []


def test_poll_once_dedupes_by_source_id(db_path, seeded):
    conn = connect(db_path)
    provider = FakeHotNewsProvider(items=[
        {"id": "a1", "text": "Tin 1", "source": "tapchiphowall.com", "published_at": "2026-08-31T21:09:00Z"},
        {"id": "a2", "text": "Tin 2", "source": "tapchiphowall.com", "published_at": "2026-08-31T20:17:38Z"},
    ])
    now = datetime(2026, 8, 31, 21, 10, tzinfo=timezone.utc)

    inserted_1 = asyncio.run(hot_news_service.poll_once(conn, provider, now=now, retention_days=7))
    assert inserted_1 == 2
    assert provider.calls == 1

    # Lượt poll sau: "a1" lặp lại (không đổi), "a3" mới thật sự.
    provider.items = [
        {"id": "a1", "text": "Tin 1", "source": "tapchiphowall.com", "published_at": "2026-08-31T21:09:00Z"},
        {"id": "a3", "text": "Tin 3", "source": "tapchiphowall.com", "published_at": "2026-08-31T21:15:00Z"},
    ]
    inserted_2 = asyncio.run(hot_news_service.poll_once(conn, provider, now=now, retention_days=7))
    assert inserted_2 == 1

    rows = hot_news_service.list_recent(conn, 10)
    assert [r["id"] for r in rows] == ["a3", "a1", "a2"]  # mới → cũ theo published_at
    conn.close()


def test_poll_once_deletes_articles_past_retention(db_path, seeded):
    conn = connect(db_path)
    provider = FakeHotNewsProvider(items=[
        {"id": "old", "text": "Tin cũ", "source": "tapchiphowall.com", "published_at": "2026-08-01T00:00:00Z"},
        {"id": "new", "text": "Tin mới", "source": "tapchiphowall.com", "published_at": "2026-08-30T00:00:00Z"},
    ])
    now = datetime(2026, 8, 31, 0, 0, tzinfo=timezone.utc)  # retention 7 ngày -> mốc 2026-08-24

    asyncio.run(hot_news_service.poll_once(conn, provider, now=now, retention_days=7))
    rows = hot_news_service.list_recent(conn, 10)
    assert [r["id"] for r in rows] == ["new"]
    conn.close()


def test_poll_once_provider_failure_is_noop(db_path, seeded):
    """HotNewsProvider.fetch() thật tự nuốt lỗi mạng và trả [] — poll_once()
    với danh sách rỗng không được ném lỗi, không xoá dữ liệu đang có."""
    conn = connect(db_path)
    with transaction(conn):
        hot_news_repo.upsert_many(
            conn,
            [{"id": "keep", "text": "Giữ nguyên", "source": "tapchiphowall.com",
              "published_at": "2026-08-31T00:00:00Z"}],
            "2026-08-31T00:00:00Z",
        )
    provider = FakeHotNewsProvider(items=[])
    now = datetime(2026, 8, 31, 1, 0, tzinfo=timezone.utc)
    inserted = asyncio.run(hot_news_service.poll_once(conn, provider, now=now, retention_days=7))
    assert inserted == 0
    rows = hot_news_service.list_recent(conn, 10)
    assert [r["id"] for r in rows] == ["keep"]
    conn.close()


def test_hot_news_endpoint_reads_cache_newest_first(auth, db_path):
    conn = connect(db_path)
    with transaction(conn):
        hot_news_repo.upsert_many(
            conn,
            [
                {"id": "n1", "text": "Tin cũ hơn", "source": "tapchiphowall.com",
                 "published_at": "2026-08-31T20:00:00Z"},
                {"id": "n2", "text": "Tin mới nhất", "source": "tapchiphowall.com",
                 "published_at": "2026-08-31T21:00:00Z"},
            ],
            "2026-08-31T21:01:00Z",
        )
    conn.close()

    resp = auth.get("/api/v1/market/hot-news")
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert [i["id"] for i in items] == ["n2", "n1"]
    assert items[0]["text"] == "Tin mới nhất"
    assert items[0]["publishedAt"] == "2026-08-31T21:00:00Z"
    assert items[0]["source"] == "tapchiphowall.com"


def test_hot_news_endpoint_empty_when_no_data(auth):
    resp = auth.get("/api/v1/market/hot-news")
    assert resp.status_code == 200
    assert resp.json()["items"] == []


def test_hot_news_endpoint_respects_limit(auth, db_path):
    conn = connect(db_path)
    with transaction(conn):
        hot_news_repo.upsert_many(
            conn,
            [
                {"id": f"n{i}", "text": f"Tin {i}", "source": "tapchiphowall.com",
                 "published_at": f"2026-08-31T{10 + i}:00:00Z"}
                for i in range(5)
            ],
            "2026-08-31T21:00:00Z",
        )
    conn.close()

    resp = auth.get("/api/v1/market/hot-news", params={"limit": 3})
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 3

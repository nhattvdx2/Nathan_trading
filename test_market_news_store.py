import tempfile
import time
import unittest
from pathlib import Path

from market_news_store import MarketNewsStore


def article(article_id="news-1", url="https://example.com/news-1", timestamp=None, title="Market update"):
    published_ts = int(timestamp or time.time())
    return {
        "id": article_id,
        "source": "Federal Reserve",
        "source_key": "fed",
        "logo": "FED",
        "official": True,
        "url": url,
        "published_at": "2026-06-21T08:30:00+00:00",
        "timestamp": published_ts,
        "market": "forex",
        "title": title,
        "summary": "Official market update",
        "assets": ["USD"],
        "sentiment": "neutral",
        "sentiment_score": 0,
        "impact": 8,
        "topics": ["Monetary Policy"],
        "watchlist": True,
    }


class MarketNewsStoreTests(unittest.TestCase):
    def test_articles_persist_across_store_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "market_news.sqlite3"
            first = MarketNewsStore(path)
            self.assertEqual({"inserted": 1, "updated": 0}, first.upsert_articles([article()]))

            reopened = MarketNewsStore(path)
            snapshot = reopened.snapshot()
            self.assertEqual(1, snapshot["storage"]["total"])
            self.assertEqual("news-1", snapshot["articles"][0]["id"])
            self.assertEqual(["USD"], snapshot["articles"][0]["assets"])

    def test_duplicate_url_updates_existing_article_and_preserves_saved(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MarketNewsStore(Path(directory) / "market_news.sqlite3")
            store.upsert_articles([article()])
            store.set_saved("news-1", True)
            result = store.upsert_articles([
                article(article_id="different-id", title="Updated market headline")
            ])
            snapshot = store.snapshot()
            self.assertEqual({"inserted": 0, "updated": 1}, result)
            self.assertEqual(1, snapshot["storage"]["total"])
            self.assertEqual("Updated market headline", snapshot["articles"][0]["title"])
            self.assertTrue(snapshot["articles"][0]["saved"])

    def test_prune_keeps_saved_articles(self):
        with tempfile.TemporaryDirectory() as directory:
            now = int(time.time())
            old = now - 100 * 86400
            store = MarketNewsStore(Path(directory) / "market_news.sqlite3", retention_days=90)
            store.upsert_articles([
                article("saved-old", "https://example.com/saved", old),
                article("expired-old", "https://example.com/expired", old),
            ])
            store.set_saved("saved-old", True)
            self.assertEqual(1, store.prune(now=now))
            snapshot = store.snapshot()
            self.assertEqual(["saved-old"], [item["id"] for item in snapshot["articles"]])

    def test_snapshot_always_includes_saved_articles_outside_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            now = int(time.time())
            store = MarketNewsStore(Path(directory) / "market_news.sqlite3")
            store.upsert_articles([
                article("older-saved", "https://example.com/older", now - 3600),
                article("newest", "https://example.com/newest", now),
            ])
            store.set_saved("older-saved", True)
            snapshot = store.snapshot(limit=1)
            self.assertEqual(
                {"newest", "older-saved"},
                {item["id"] for item in snapshot["articles"]},
            )

    def test_translation_is_cached_and_returned_in_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MarketNewsStore(Path(directory) / "market_news.sqlite3")
            store.upsert_articles([article()])
            store.save_translations(
                "vi",
                {"news-1": {"title": "Cập nhật thị trường", "summary": "Thông báo chính thức"}},
            )
            snapshot = store.snapshot()
            self.assertEqual(
                "Cập nhật thị trường", snapshot["articles"][0]["translations"]["vi"]["title"]
            )

    def test_translation_cache_is_invalidated_when_source_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MarketNewsStore(Path(directory) / "market_news.sqlite3")
            store.upsert_articles([article()])
            store.save_translations(
                "vi", {"news-1": {"title": "Bản dịch cũ", "summary": "Mô tả cũ"}}
            )
            store.upsert_articles([article(title="Changed original headline")])
            self.assertEqual({}, store.get_translations(["news-1"], "vi"))

    def test_translation_cache_is_scoped_to_translation_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "market_news.sqlite3"
            first = MarketNewsStore(path, translation_engine="deepseek:model-a:v1")
            first.upsert_articles([article()])
            first.save_translations(
                "vi", {"news-1": {"title": "Bản dịch A", "summary": "Nội dung A"}}
            )
            second = MarketNewsStore(path, translation_engine="deepseek:model-b:v1")
            self.assertEqual({}, second.get_translations(["news-1"], "vi"))

    def test_youtube_summary_cache_is_scoped_to_transcript_and_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MarketNewsStore(Path(directory) / "market_news.sqlite3")
            metadata = {"title": "Market video", "channel_title": "News"}
            summary = {
                "summary": "Tóm tắt video",
                "key_points": ["Ý chính"],
                "market_impact": "Theo dõi USD",
            }
            store.save_youtube_summary("IrCjZt-BaJM", "hash-a", "engine-a", metadata, summary)
            cached = store.get_youtube_summary("IrCjZt-BaJM", "hash-a", "engine-a")
            self.assertEqual(summary, cached["summary"])
            self.assertEqual(metadata, cached["metadata"])
            self.assertIsNone(store.get_youtube_summary("IrCjZt-BaJM", "hash-b", "engine-a"))
            self.assertIsNone(store.get_youtube_summary("IrCjZt-BaJM", "hash-a", "engine-b"))


if __name__ == "__main__":
    unittest.main()

import tempfile
import unittest
from pathlib import Path

from market_news_store import MarketNewsStore
from youtube_summary import YouTubeSummaryService, parse_youtube_video_id, transcript_hash


class YouTubeSummaryTests(unittest.TestCase):
    def test_parse_common_youtube_links(self):
        cases = {
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ": "dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ?t=12": "dQw4w9WgXcQ",
            "https://www.youtube.com/live/dQw4w9WgXcQ": "dQw4w9WgXcQ",
            "https://www.youtube.com/shorts/dQw4w9WgXcQ": "dQw4w9WgXcQ",
            "dQw4w9WgXcQ": "dQw4w9WgXcQ",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(expected, parse_youtube_video_id(value))

    def test_rejects_invalid_youtube_link(self):
        with self.assertRaises(ValueError):
            parse_youtube_video_id("https://example.com/watch?v=dQw4w9WgXcQ")

    def test_parse_summary_normalizes_shape(self):
        result = YouTubeSummaryService._parse_summary(
            """```json
            {
              "summary": "Fed giữ giọng thận trọng.",
              "key_points": ["USD biến động", "Vàng chờ dữ liệu CPI"],
              "market_impact": "Trung lập trong ngắn hạn",
              "assets": ["USD", "XAUUSD"],
              "sentiment": "mixed",
              "risk_notes": ["Transcript không nêu số liệu cụ thể"]
            }
            ```"""
        )
        self.assertEqual("neutral", result["sentiment"])
        self.assertEqual(["USD", "XAUUSD"], result["assets"])

    def test_parse_watch_caption_tracks(self):
        html = """
        <script>
        var ytInitialPlayerResponse = {
          "captions": {
            "playerCaptionsTracklistRenderer": {
              "captionTracks": [{
                "baseUrl": "https://www.youtube.com/api/timedtext?v=IrCjZt-BaJM\\u0026lang=en",
                "languageCode": "en",
                "kind": "asr",
                "name": {"simpleText": "Tiếng Anh"}
              }]
            }
          }
        };
        </script>
        """
        tracks = YouTubeSummaryService._caption_tracks_from_watch_html(html)
        self.assertEqual(1, len(tracks))
        self.assertEqual("en", tracks[0]["lang_code"])
        self.assertEqual("asr", tracks[0]["kind"])
        self.assertIn("&lang=en", tracks[0]["base_url"])

    def test_transcript_url_uses_caption_base_url(self):
        url = YouTubeSummaryService._transcript_url(
            "IrCjZt-BaJM",
            {"base_url": "https://www.youtube.com/api/timedtext?v=IrCjZt-BaJM&lang=en"},
            "json3",
        )
        self.assertEqual(
            "https://www.youtube.com/api/timedtext?v=IrCjZt-BaJM&lang=en&fmt=json3",
            url,
        )

    def test_parse_srv3_transcript_payload(self):
        payload = b"""<?xml version="1.0" encoding="utf-8" ?>
        <timedtext><body><p><s>So,</s><s> you</s><s> want</s></p></body></timedtext>
        """
        self.assertEqual("So, you want", YouTubeSummaryService._parse_transcript_payload(payload))

    def test_store_youtube_summary_cache_by_hash_and_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MarketNewsStore(Path(directory) / "market_news.sqlite3")
            transcript = {
                "video_id": "dQw4w9WgXcQ",
                "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "metadata": {"title": "Market update", "channel_title": "Desk"},
                "caption": {"language": "en"},
                "transcript": "Fed speakers discussed inflation and rates.",
                "transcript_hash": transcript_hash("Fed speakers discussed inflation and rates."),
            }
            summary = {
                "summary": "Fed bàn về lạm phát và lãi suất.",
                "key_points": ["Lãi suất", "Lạm phát"],
                "market_impact": "Có thể ảnh hưởng USD",
                "assets": ["USD"],
                "sentiment": "neutral",
                "risk_notes": [],
            }
            saved = store.save_youtube_summary(transcript, summary, "engine-a")
            other = store.save_youtube_summary(
                transcript,
                {**summary, "summary": "Bản tóm tắt bằng engine khác."},
                "engine-b",
            )
            cached = store.get_youtube_summary(
                "dQw4w9WgXcQ", transcript["transcript_hash"], "engine-a"
            )
            self.assertEqual(saved["summary"], cached["summary"])
            self.assertEqual(
                other["summary"],
                store.get_youtube_summary("dQw4w9WgXcQ", transcript["transcript_hash"], "engine-b")[
                    "summary"
                ],
            )


if __name__ == "__main__":
    unittest.main()

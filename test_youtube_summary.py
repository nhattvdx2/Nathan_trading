import tempfile
import unittest
from unittest.mock import patch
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
        <timedtext><body><p t="1000" d="2500"><s>So,</s><s> you</s><s> want</s></p></body></timedtext>
        """
        self.assertEqual("So, you want", YouTubeSummaryService._parse_transcript_payload(payload))
        self.assertEqual(
            [{"start": 1.0, "end": 3.5, "text": "So, you want"}],
            YouTubeSummaryService._parse_srv3_segments(payload),
        )

    def test_select_ytdlp_subtitle_prefers_requested_manual_language(self):
        info = {
            "subtitles": {
                "en": [{"ext": "vtt", "url": "https://example.com/en.vtt"}],
                "vi": [{"ext": "json3", "url": "https://example.com/vi.json3"}],
            },
            "automatic_captions": {
                "vi": [{"ext": "vtt", "url": "https://example.com/vi-auto.vtt"}],
            },
        }
        track = YouTubeSummaryService._select_ytdlp_subtitle(info, "vi")
        self.assertEqual("vi", track["language"])
        self.assertEqual("manual", track["kind"])
        self.assertEqual("json3", track["ext"])

    def test_ytdlp_cookiefile_option_uses_environment(self):
        with patch.dict("os.environ", {"YTDLP_COOKIES_FILE": "/tmp/youtube-cookies.txt"}):
            service = YouTubeSummaryService()
        options = {}
        service._apply_ytdlp_cookies(options)
        self.assertEqual("/tmp/youtube-cookies.txt", options["cookiefile"])

    def test_parse_vtt_segments(self):
        content = """WEBVTT

00:00:01.000 --> 00:00:03.500
Hello <b>market</b>

00:00:04.000 --> 00:00:06.000
Gold moved higher
"""
        segments = YouTubeSummaryService._parse_vtt_segments(content)
        self.assertEqual(
            [{"start": 1.0, "end": 3.5, "text": "Hello market"}, {"start": 4.0, "end": 6.0, "text": "Gold moved higher"}],
            segments,
        )

    def test_parse_json3_subtitle_segments(self):
        payload = b"""{"events":[{"tStartMs":1000,"dDurationMs":2200,"segs":[{"utf8":"Gold "},{"utf8":"rallied"}]}]}"""
        parsed = YouTubeSummaryService._parse_subtitle_payload(payload, "json3")
        self.assertEqual("Gold rallied", parsed["transcript"])
        self.assertEqual([{"start": 1.0, "end": 3.2, "text": "Gold rallied"}], parsed["segments"])

    def test_parse_funasr_sentence_info(self):
        parsed = YouTubeSummaryService._parse_funasr_result(
            [{"sentence_info": [{"start": 500, "end": 1200, "sentence": "Xin chào", "spk": 0}]}]
        )
        self.assertEqual("Xin chào", parsed["transcript"])
        self.assertEqual([{"start": 0.5, "end": 1.2, "text": "Xin chào", "speaker": 0}], parsed["segments"])

    def test_transcribe_audio_file_normalizes_response(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "sample.wav"
            audio.write_bytes(b"fake")
            service = YouTubeSummaryService()
            service._run_funasr = lambda path, language: [  # type: ignore[method-assign]
                {"sentence_info": [{"start": 0, "end": 900, "sentence": "Gold moved higher"}]}
            ]
            result = service.transcribe_audio_file(audio, "en", "sample.wav")
            self.assertEqual("audio_upload", result["source"])
            self.assertEqual("Gold moved higher", result["transcript"])
            self.assertEqual([{"start": 0.0, "end": 0.9, "text": "Gold moved higher", "speaker": None}], result["transcript_segments"])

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

import json
import os
import unittest
from io import BytesIO
from unittest.mock import patch

from youtube_summary import YouTubeSummaryService, extract_video_id


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return self.payload


class YouTubeSummaryTests(unittest.TestCase):
    def test_extract_video_id_from_supported_urls(self):
        self.assertEqual("IrCjZt-BaJM", extract_video_id("IrCjZt-BaJM"))
        self.assertEqual("IrCjZt-BaJM", extract_video_id("https://youtu.be/IrCjZt-BaJM?t=10"))
        self.assertEqual("IrCjZt-BaJM", extract_video_id("https://www.youtube.com/watch?v=IrCjZt-BaJM"))
        self.assertEqual("IrCjZt-BaJM", extract_video_id("youtube.com/live/IrCjZt-BaJM"))
        self.assertEqual("IrCjZt-BaJM", extract_video_id("https://youtube.com/shorts/IrCjZt-BaJM"))

    def test_rejects_invalid_video_id(self):
        with self.assertRaisesRegex(ValueError, "YouTube"):
            extract_video_id("https://example.com/watch?v=IrCjZt-BaJM")

    def test_parses_json3_transcript_payload(self):
        payload = json.dumps(
            {
                "events": [
                    {"segs": [{"utf8": "Gold "}, {"utf8": "moves higher"}]},
                    {"segs": [{"utf8": " after CPI."}]},
                ]
            }
        ).encode()
        self.assertEqual(
            "Gold moves higher after CPI.",
            YouTubeSummaryService._parse_transcript_payload(payload),
        )

    def test_parses_legacy_xml_transcript_payload(self):
        payload = b"<transcript><text>Gold &amp; USD</text><text>market update</text></transcript>"
        self.assertEqual(
            "Gold & USD market update",
            YouTubeSummaryService._parse_transcript_payload(payload),
        )

    def test_extracts_caption_tracks_from_watch_player_response(self):
        html = """
        <script>
        var ytInitialPlayerResponse = {"captions":{"playerCaptionsTracklistRenderer":{"captionTracks":[
          {"baseUrl":"https://www.youtube.com/api/timedtext?v=abc&lang=en","languageCode":"en","kind":"asr"},
          {"baseUrl":"https://www.youtube.com/api/timedtext?v=abc&lang=vi","languageCode":"vi"}
        ]}}};
        </script>
        """
        player_response = YouTubeSummaryService._extract_player_response(html)
        tracks = player_response["captions"]["playerCaptionsTracklistRenderer"]["captionTracks"]
        self.assertEqual("en", tracks[0]["languageCode"])
        self.assertEqual("vi", tracks[1]["languageCode"])

    def test_parse_summary_normalizes_optional_fields(self):
        summary = YouTubeSummaryService._parse_summary(
            json.dumps(
                {
                    "summary": "Fed comments are broadly neutral.",
                    "key_points": ["Rates unchanged"],
                    "market_impact": "USD neutral",
                    "assets": ["USD", "XAUUSD"],
                    "sentiment": "mixed",
                    "risks": ["Transcript may be incomplete"],
                }
            )
        )
        self.assertEqual("neutral", summary["sentiment"])
        self.assertEqual(["USD", "XAUUSD"], summary["assets"])

    @patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-key"})
    @patch("youtube_summary.urlopen")
    def test_summarize_transcript_calls_deepseek(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeResponse(
            json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "summary": "Tin tức tác động nhẹ tới USD.",
                                        "key_points": ["USD biến động nhẹ"],
                                        "market_impact": "Theo dõi USD và vàng",
                                        "assets": ["USD", "XAUUSD"],
                                        "sentiment": "neutral",
                                        "risks": [],
                                    },
                                    ensure_ascii=False,
                                )
                            }
                        }
                    ]
                }
            ).encode()
        )
        service = YouTubeSummaryService(timeout=20)
        result = service.summarize_transcript(
            "The dollar and gold moved after the data.",
            {"title": "Market update", "url": "https://www.youtube.com/watch?v=IrCjZt-BaJM"},
        )
        self.assertEqual("Tin tức tác động nhẹ tới USD.", result["summary"])
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual("Bearer test-key", request.headers["Authorization"])
        payload = json.loads(request.data)
        self.assertEqual("deepseek-v4-pro", payload["model"])
        self.assertEqual({"type": "json_object"}, payload["response_format"])


if __name__ == "__main__":
    unittest.main()

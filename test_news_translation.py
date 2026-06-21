import json
import os
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from news_translation import NewsTranslationService


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "translations": [
                                        {
                                            "id": "news-1",
                                            "title": "Tiêu đề",
                                            "summary": "Tóm tắt & nội dung",
                                        }
                                    ]
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            }
        ).encode()


class NewsTranslationServiceTests(unittest.TestCase):
    @patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-key"})
    @patch("news_translation.urlopen", return_value=FakeResponse())
    def test_translates_title_and_summary(self, mocked_urlopen):
        service = NewsTranslationService()
        result = service.translate_articles(
            [{"id": "news-1", "title": "Headline", "summary": "Summary"}]
        )
        self.assertEqual("Tiêu đề", result["news-1"]["title"])
        self.assertEqual("Tóm tắt & nội dung", result["news-1"]["summary"])
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual("Bearer test-key", request.headers["Authorization"])
        payload = json.loads(request.data)
        self.assertEqual("deepseek-v4-pro", payload["model"])
        self.assertEqual(0, payload["temperature"])
        self.assertEqual({"type": "disabled"}, payload["thinking"])
        self.assertEqual(8192, payload["max_tokens"])
        self.assertEqual({"type": "json_object"}, payload["response_format"])

    @patch.dict(os.environ, {}, clear=True)
    def test_requires_api_key_only_when_translation_is_needed(self):
        service = NewsTranslationService()
        self.assertEqual({}, service.translate_articles([]))
        with self.assertRaisesRegex(RuntimeError, "DEEPSEEK_API_KEY"):
            service.translate_articles([{"id": "news-1", "title": "A", "summary": "B"}])

    def test_rejects_incomplete_model_response(self):
        with self.assertRaisesRegex(RuntimeError, "thiếu bản dịch"):
            NewsTranslationService._parse_response('{"translations": []}', {"news-1"})

    def test_http_error_includes_safe_provider_message(self):
        error = HTTPError(
            "https://api.deepseek.com/chat/completions",
            402,
            "Payment Required",
            {},
            BytesIO(b'{"error":{"message":"Insufficient Balance"}}'),
        )
        self.assertEqual(
            "DeepSeek API trả về HTTP 402: Insufficient Balance",
            str(NewsTranslationService._http_error(error)),
        )

    @patch.dict(os.environ, {"DEEPSEEK_TIMEOUT_SECONDS": "180"})
    def test_timeout_can_be_configured_and_is_bounded(self):
        self.assertEqual(180, NewsTranslationService().timeout)
        with patch.dict(os.environ, {"DEEPSEEK_TIMEOUT_SECONDS": "999"}):
            self.assertEqual(300, NewsTranslationService().timeout)


if __name__ == "__main__":
    unittest.main()

import json
import os
import unittest
from unittest.mock import patch

from news_translation import NewsTranslationService


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return json.dumps(
            {
                "data": {
                    "translations": [
                        {"translatedText": "Tiêu đề"},
                        {"translatedText": "Tóm tắt &amp; nội dung"},
                    ]
                }
            }
        ).encode()


class NewsTranslationServiceTests(unittest.TestCase):
    @patch.dict(os.environ, {"GOOGLE_TRANSLATE_API_KEY": "test-key"})
    @patch("news_translation.urlopen", return_value=FakeResponse())
    def test_translates_title_and_summary(self, mocked_urlopen):
        service = NewsTranslationService()
        result = service.translate_articles(
            [{"id": "news-1", "title": "Headline", "summary": "Summary"}]
        )
        self.assertEqual("Tiêu đề", result["news-1"]["title"])
        self.assertEqual("Tóm tắt & nội dung", result["news-1"]["summary"])
        request = mocked_urlopen.call_args.args[0]
        self.assertIn("test-key", request.full_url)

    @patch.dict(os.environ, {}, clear=True)
    def test_requires_api_key_only_when_translation_is_needed(self):
        service = NewsTranslationService()
        self.assertEqual({}, service.translate_articles([]))
        with self.assertRaisesRegex(RuntimeError, "GOOGLE_TRANSLATE_API_KEY"):
            service.translate_articles([{"id": "news-1", "title": "A", "summary": "B"}])


if __name__ == "__main__":
    unittest.main()

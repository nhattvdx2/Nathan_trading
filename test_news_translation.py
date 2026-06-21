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
    @patch.dict(os.environ, {"CEREBRAS_API_KEY": "test-key"})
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
        self.assertEqual("gpt-oss-120b", payload["model"])
        self.assertEqual(0, payload["temperature"])
        self.assertEqual("low", payload["reasoning_effort"])
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        schema = payload["response_format"]["json_schema"]["schema"]
        self.assertFalse(schema["additionalProperties"])

    @patch.dict(os.environ, {}, clear=True)
    def test_requires_api_key_only_when_translation_is_needed(self):
        service = NewsTranslationService()
        self.assertEqual({}, service.translate_articles([]))
        with self.assertRaisesRegex(RuntimeError, "CEREBRAS_API_KEY"):
            service.translate_articles([{"id": "news-1", "title": "A", "summary": "B"}])

    def test_rejects_incomplete_model_response(self):
        with self.assertRaisesRegex(RuntimeError, "thiếu bản dịch"):
            NewsTranslationService._parse_response('{"translations": []}', {"news-1"})


if __name__ == "__main__":
    unittest.main()

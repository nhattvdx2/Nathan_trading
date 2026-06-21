from __future__ import annotations

import json
import os
import re
from typing import Any
from urllib.request import Request, urlopen


CEREBRAS_CHAT_URL = "https://api.cerebras.ai/v1/chat/completions"
TRANSLATION_PROMPT_VERSION = "v2"
_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class NewsTranslationService:
    def __init__(self, timeout: float = 45.0) -> None:
        self.api_key = os.environ.get("CEREBRAS_API_KEY", "").strip()
        self.model = os.environ.get("CEREBRAS_TRANSLATION_MODEL", "gpt-oss-120b").strip()
        self.api_url = os.environ.get("CEREBRAS_API_URL", CEREBRAS_CHAT_URL).strip()
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def cache_key(self) -> str:
        return f"cerebras:{self.model}:{TRANSLATION_PROMPT_VERSION}"

    @staticmethod
    def _parse_response(content: str, expected_ids: set[str]) -> dict[str, dict[str, str]]:
        cleaned = _JSON_FENCE_RE.sub("", content.strip())
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as error:
            raise RuntimeError("Cerebras trả về bản dịch không đúng định dạng JSON") from error
        rows = payload.get("translations") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise RuntimeError("Cerebras không trả về danh sách translations")
        translations: dict[str, dict[str, str]] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            article_id = str(row.get("id") or "")
            title = row.get("title")
            summary = row.get("summary")
            if article_id in expected_ids and isinstance(title, str) and isinstance(summary, str):
                translations[article_id] = {"title": title.strip(), "summary": summary.strip()}
        if set(translations) != expected_ids:
            raise RuntimeError("Cerebras trả về thiếu bản dịch cho một số bản tin")
        return translations

    def translate_articles(
        self, articles: list[dict[str, Any]], target_language: str = "vi"
    ) -> dict[str, dict[str, str]]:
        if target_language != "vi":
            raise ValueError("Hiện chỉ hỗ trợ dịch sang tiếng Việt")
        if not articles:
            return {}
        if not self.configured:
            raise RuntimeError("Chưa cấu hình CEREBRAS_API_KEY")

        translations: dict[str, dict[str, str]] = {}
        # Small batches make JSON validation and retry behavior predictable while
        # keeping the prompt comfortably inside the model context window.
        for offset in range(0, len(articles), 20):
            batch = articles[offset : offset + 20]
            input_rows = [
                {
                    "id": str(article["id"]),
                    "title": str(article.get("title") or ""),
                    "summary": str(article.get("summary") or ""),
                }
                for article in batch
            ]
            payload = json.dumps(
                {
                    "model": self.model,
                    "stream": False,
                    "temperature": 0,
                    "reasoning_effort": "low",
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "news_translations",
                            "strict": True,
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "translations": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "id": {"type": "string"},
                                                "title": {"type": "string"},
                                                "summary": {"type": "string"},
                                            },
                                            "required": ["id", "title", "summary"],
                                            "additionalProperties": False,
                                        },
                                    }
                                },
                                "required": ["translations"],
                                "additionalProperties": False,
                            },
                        },
                    },
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Bạn là biên dịch viên tin tức tài chính Anh-Việt. Dịch chính xác title và "
                                "summary sang tiếng Việt tự nhiên; giữ nguyên ticker, tên riêng, số liệu, đơn vị "
                                "và sắc thái. Không thêm, suy đoán hay tóm tắt thông tin. Chỉ trả về JSON hợp lệ "
                                'dạng {"translations":[{"id":"...","title":"...","summary":"..."}]}; '
                                "giữ nguyên id và đủ mọi phần tử đầu vào."
                            ),
                        },
                        {
                            "role": "user",
                            "content": json.dumps({"articles": input_rows}, ensure_ascii=False),
                        },
                    ],
                },
                ensure_ascii=False,
            ).encode("utf-8")
            request = Request(
                self.api_url,
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                method="POST",
            )
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    result = json.loads(response.read())
            except Exception as error:
                raise RuntimeError(f"Không thể dịch tin bằng Cerebras: {error}") from error
            try:
                content = result["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as error:
                message = result.get("error", {}).get("message") if isinstance(result, dict) else None
                raise RuntimeError(message or "Cerebras trả về phản hồi không hợp lệ") from error
            expected_ids = {row["id"] for row in input_rows}
            translations.update(self._parse_response(str(content), expected_ids))
        return translations

from __future__ import annotations

import json
import os
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEEPSEEK_CHAT_URL = "https://api.deepseek.com/chat/completions"
TRANSLATION_PROMPT_VERSION = "v3"
_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class NewsTranslationService:
    def __init__(self, timeout: float | None = None) -> None:
        self.api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        self.model = os.environ.get("DEEPSEEK_TRANSLATION_MODEL", "deepseek-v4-pro").strip()
        self.api_url = os.environ.get("DEEPSEEK_API_URL", DEEPSEEK_CHAT_URL).strip()
        if timeout is None:
            try:
                timeout = float(os.environ.get("DEEPSEEK_TIMEOUT_SECONDS", "120"))
            except ValueError:
                timeout = 120.0
        self.timeout = max(10.0, min(float(timeout), 300.0))

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def cache_key(self) -> str:
        return f"deepseek:{self.model}:{TRANSLATION_PROMPT_VERSION}"

    @staticmethod
    def _parse_response(content: str, expected_ids: set[str]) -> dict[str, dict[str, str]]:
        cleaned = _JSON_FENCE_RE.sub("", content.strip())
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as error:
            raise RuntimeError("DeepSeek trả về bản dịch không đúng định dạng JSON") from error
        rows = payload.get("translations") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise RuntimeError("DeepSeek không trả về danh sách translations")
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
            raise RuntimeError("DeepSeek trả về thiếu bản dịch cho một số bản tin")
        return translations

    @staticmethod
    def _http_error(error: HTTPError) -> RuntimeError:
        message = ""
        try:
            payload = json.loads(error.read().decode("utf-8", errors="replace"))
            if isinstance(payload, dict):
                details = payload.get("error", payload)
                if isinstance(details, dict):
                    message = str(details.get("message") or details.get("type") or "")
                elif isinstance(details, str):
                    message = details
        except (json.JSONDecodeError, OSError):
            pass
        suffix = f": {message}" if message else ""
        return RuntimeError(f"DeepSeek API trả về HTTP {error.code}{suffix}")

    def translate_articles(
        self, articles: list[dict[str, Any]], target_language: str = "vi"
    ) -> dict[str, dict[str, str]]:
        if target_language != "vi":
            raise ValueError("Hiện chỉ hỗ trợ dịch sang tiếng Việt")
        if not articles:
            return {}
        if not self.configured:
            raise RuntimeError("Chưa cấu hình DEEPSEEK_API_KEY")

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
                    "thinking": {"type": "disabled"},
                    "max_tokens": 8192,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Bạn là biên dịch viên tin tức tài chính Anh-Việt. Dịch chính xác title và "
                                "summary sang tiếng Việt tự nhiên; giữ nguyên ticker, tên riêng, số liệu, đơn vị "
                                "và sắc thái. Không thêm, suy đoán hay tóm tắt thông tin. Chỉ trả về json hợp lệ "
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
            except HTTPError as error:
                raise self._http_error(error) from error
            except (URLError, TimeoutError, OSError) as error:
                raise RuntimeError(f"Không thể kết nối DeepSeek API: {error}") from error
            except json.JSONDecodeError as error:
                raise RuntimeError("DeepSeek API trả về phản hồi không phải JSON") from error
            try:
                content = result["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as error:
                message = result.get("error", {}).get("message") if isinstance(result, dict) else None
                raise RuntimeError(message or "DeepSeek trả về phản hồi không hợp lệ") from error
            expected_ids = {row["id"] for row in input_rows}
            translations.update(self._parse_response(str(content), expected_ids))
        return translations

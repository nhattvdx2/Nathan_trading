from __future__ import annotations

import html
import json
import os
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


GOOGLE_TRANSLATE_URL = "https://translation.googleapis.com/language/translate/v2"


class NewsTranslationService:
    def __init__(self, timeout: float = 15.0) -> None:
        self.api_key = os.environ.get("GOOGLE_TRANSLATE_API_KEY", "").strip()
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def translate_articles(
        self, articles: list[dict[str, Any]], target_language: str = "vi"
    ) -> dict[str, dict[str, str]]:
        if target_language != "vi":
            raise ValueError("Hiện chỉ hỗ trợ dịch sang tiếng Việt")
        if not articles:
            return {}
        if not self.configured:
            raise RuntimeError("Chưa cấu hình GOOGLE_TRANSLATE_API_KEY")

        translations: dict[str, dict[str, str]] = {}
        # Google Translation v2 supports multiple q values. Keep each request small
        # enough for predictable latency and API limits (2 strings per article).
        for offset in range(0, len(articles), 50):
            batch = articles[offset : offset + 50]
            values = [
                text
                for article in batch
                for text in (str(article.get("title") or ""), str(article.get("summary") or ""))
            ]
            payload = json.dumps(
                {"q": values, "source": "en", "target": target_language, "format": "text"}
            ).encode("utf-8")
            request = Request(
                f"{GOOGLE_TRANSLATE_URL}?{urlencode({'key': self.api_key})}",
                data=payload,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method="POST",
            )
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    result = json.loads(response.read())
            except Exception as error:
                raise RuntimeError(f"Không thể dịch tin: {error}") from error

            rows = result.get("data", {}).get("translations", [])
            if len(rows) != len(values):
                raise RuntimeError("Google Translation trả về dữ liệu không đầy đủ")
            for index, article in enumerate(batch):
                translations[str(article["id"])] = {
                    "title": html.unescape(str(rows[index * 2].get("translatedText") or "")),
                    "summary": html.unescape(str(rows[index * 2 + 1].get("translatedText") or "")),
                }
        return translations

"""Provider dịch — chuyển từ news_translation.py cũ.

Dùng chung một endpoint chat completions với providers/ai.py. Dịch một cặp
title/summary mỗi lần gọi — đơn giản hơn dịch theo lô của bản cũ, phù hợp với
khối lượng nhỏ (tin tức + sự kiện lịch mỗi ngày).
"""

from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

_LANG_NAME = {"vi": "Vietnamese", "en": "English"}


class TranslationProvider:
    def __init__(self, *, api_key: str, api_url: str, model: str, timeout: float = 20.0) -> None:
        self.api_key = api_key
        self.api_url = api_url
        self.model = model
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def translate(self, title: str, summary: str, target_locale: str) -> dict[str, str]:
        if not self.configured:
            raise RuntimeError("translation provider not configured")

        target_name = _LANG_NAME.get(target_locale, target_locale)
        payload = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            f"You are a financial news translator. Translate title and summary into "
                            f"natural {target_name}; keep tickers, proper nouns, numbers and units "
                            f"unchanged. Do not add or infer information. Reply with valid JSON only, "
                            f'shaped {{"title":"...","summary":"..."}}.'
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps({"title": title, "summary": summary}, ensure_ascii=False),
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
            raise RuntimeError(f"translation API returned HTTP {error.code}") from error
        except (URLError, TimeoutError, OSError) as error:
            raise RuntimeError(f"could not reach translation API: {error}") from error

        content = result["choices"][0]["message"]["content"]
        cleaned = _JSON_FENCE_RE.sub("", str(content).strip())
        parsed = json.loads(cleaned)
        return {"title": str(parsed["title"]).strip(), "summary": str(parsed.get("summary", "")).strip(), "model": self.model}

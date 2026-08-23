"""Provider phân tích AI — dùng cho khối "AI phân tích thị trường" (scope
market, người dùng bấm Làm mới) và cho guidance ở /overview (scope strategy,
tự sinh một lần mỗi ngày). Cùng endpoint chat completions với translation.py.
"""

from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

_VERDICTS = {"match", "partial_match", "mismatch", "no_data"}


class AiProvider:
    def __init__(
        self, *, api_key: str, api_url: str, model: str, timeout: float = 20.0, guidance_timeout: float = 5.0
    ) -> None:
        self.api_key = api_key
        self.api_url = api_url
        self.model = model
        self.timeout = timeout
        self.guidance_timeout = guidance_timeout

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _chat(self, system: str, user_payload: dict, timeout: float) -> dict:
        if not self.configured:
            raise RuntimeError("ai provider not configured")
        payload = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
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
            with urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read())
        except HTTPError as error:
            raise RuntimeError(f"ai API returned HTTP {error.code}") from error
        except (URLError, TimeoutError, OSError) as error:
            raise RuntimeError(f"could not reach ai API: {error}") from error
        content = result["choices"][0]["message"]["content"]
        cleaned = _JSON_FENCE_RE.sub("", str(content).strip())
        return json.loads(cleaned)

    def analyse_market(self, *, account_id: str, locale: str) -> dict:
        lang_name = "Vietnamese" if locale == "vi" else "English"
        system = (
            f"You are a trading analyst. Compare recent market news against the account's "
            f"open positions and active plan. Reply in {lang_name} with valid JSON shaped "
            '{"verdict":"match|partial_match|mismatch|no_data","summary":"...",'
            '"impacts":[{"articleId":"...","sentiment":"positive|negative|neutral","title":"...","note":"..."}]}.'
        )
        result = self._chat(system, {"accountId": account_id}, self.timeout)
        verdict = result.get("verdict")
        if verdict not in _VERDICTS:
            verdict = "no_data"
        return {
            "verdict": verdict,
            "summary": str(result.get("summary", "")),
            "impacts": result.get("impacts", []),
            "model": self.model,
        }

    def guidance(self, *, active_plan: dict, locale: str) -> dict:
        lang_name = "Vietnamese" if locale == "vi" else "English"
        system = (
            f"You are a trading coach. Given the active plan and its progress, write two short "
            f"paragraphs of execution guidance in {lang_name}: what to do with the current trade, "
            f'and what to do after it closes. Reply with valid JSON shaped {{"current":"...","after":"..."}}.'
        )
        result = self._chat(system, {"plan": active_plan}, self.guidance_timeout)
        return {
            "current": str(result.get("current", "")),
            "after": str(result.get("after", "")),
            "model": self.model,
        }

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen


DEEPSEEK_CHAT_URL = "https://api.deepseek.com/chat/completions"
SUMMARY_PROMPT_VERSION = "v1"
_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")


def extract_video_id(value: str) -> str:
    raw = (value or "").strip()
    if _VIDEO_ID_RE.match(raw):
        return raw
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = parsed.netloc.lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/", 1)[0]
        if _VIDEO_ID_RE.match(candidate):
            return candidate
    if host.endswith("youtube.com"):
        query_id = parse_qs(parsed.query).get("v", [""])[0]
        if _VIDEO_ID_RE.match(query_id):
            return query_id
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[0] in {"live", "shorts", "embed"} and _VIDEO_ID_RE.match(parts[1]):
            return parts[1]
    raise ValueError("Link YouTube không hợp lệ")


def _clean_text(value: str) -> str:
    return _SPACE_RE.sub(" ", html.unescape(value or "")).strip()


def _transcript_hash(transcript: str) -> str:
    return hashlib.sha256(transcript.encode("utf-8")).hexdigest()


class YouTubeSummaryService:
    def __init__(self, timeout: float | None = None) -> None:
        self.youtube_api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
        self.deepseek_api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        self.model = os.environ.get(
            "DEEPSEEK_SUMMARY_MODEL",
            os.environ.get("DEEPSEEK_TRANSLATION_MODEL", "deepseek-v4-pro"),
        ).strip()
        self.api_url = os.environ.get("DEEPSEEK_API_URL", DEEPSEEK_CHAT_URL).strip()
        self.user_agent = os.environ.get(
            "MARKET_NEWS_USER_AGENT",
            "auto-trade-dashboard/1.0 nhattvdx2@users.noreply.github.com",
        )
        if timeout is None:
            try:
                timeout = float(os.environ.get("YOUTUBE_SUMMARY_TIMEOUT_SECONDS", "120"))
            except ValueError:
                timeout = 120.0
        self.timeout = max(10.0, min(float(timeout), 300.0))

    @property
    def configured(self) -> bool:
        return bool(self.deepseek_api_key)

    @property
    def cache_key(self) -> str:
        return f"deepseek:{self.model}:youtube-summary:{SUMMARY_PROMPT_VERSION}"

    def summarize_url(self, url: str, store: Any) -> dict[str, Any]:
        video_id = extract_video_id(url)
        metadata = self.fetch_metadata(video_id)
        transcript = self.get_transcript(video_id)
        digest = _transcript_hash(transcript)
        cached = store.get_youtube_summary(video_id, digest, self.cache_key)
        if cached:
            return {
                "video_id": video_id,
                "metadata": {**metadata, **cached.get("metadata", {})},
                "summary": cached["summary"],
                "transcript": {"hash": digest, "characters": len(transcript)},
                "cached": True,
                "provider": "deepseek",
                "model": self.model,
            }
        summary = self.summarize_transcript(transcript, metadata)
        store.save_youtube_summary(video_id, digest, self.cache_key, metadata, summary)
        return {
            "video_id": video_id,
            "metadata": metadata,
            "summary": summary,
            "transcript": {"hash": digest, "characters": len(transcript)},
            "cached": False,
            "provider": "deepseek",
            "model": self.model,
        }

    def fetch_metadata(self, video_id: str) -> dict[str, Any]:
        metadata: dict[str, Any] = {
            "video_id": video_id,
            "title": "",
            "channel_title": "",
            "duration": "",
            "published_at": "",
            "url": f"https://www.youtube.com/watch?v={video_id}",
        }
        if not self.youtube_api_key:
            return metadata
        params = urlencode(
            {
                "part": "snippet,contentDetails",
                "id": video_id,
                "key": self.youtube_api_key,
            }
        )
        request = Request(
            f"https://www.googleapis.com/youtube/v3/videos?{params}",
            headers={"Accept": "application/json", "User-Agent": self.user_agent},
        )
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                payload = json.loads(response.read())
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
            return metadata
        items = payload.get("items") if isinstance(payload, dict) else None
        if not items:
            return metadata
        item = items[0]
        snippet = item.get("snippet") or {}
        details = item.get("contentDetails") or {}
        metadata.update(
            {
                "title": str(snippet.get("title") or ""),
                "channel_title": str(snippet.get("channelTitle") or ""),
                "published_at": str(snippet.get("publishedAt") or ""),
                "duration": str(details.get("duration") or ""),
            }
        )
        return metadata

    def get_transcript(self, video_id: str) -> str:
        tracks = self._list_caption_tracks(video_id)
        if not tracks:
            tracks = self._watch_caption_tracks(video_id)
        preferred = self._preferred_tracks(tracks)
        for track in preferred:
            transcript = self._fetch_track(video_id, track)
            if transcript:
                return transcript
        for language in ("vi", "en"):
            transcript = self._fetch_track(video_id, {"lang_code": language, "name": "", "kind": ""})
            if transcript:
                return transcript
        raise RuntimeError("Video không có transcript công khai để đọc")

    def _list_caption_tracks(self, video_id: str) -> list[dict[str, str]]:
        params = urlencode({"type": "list", "v": video_id})
        request = Request(
            f"https://www.youtube.com/api/timedtext?{params}",
            headers={"Accept": "application/xml,text/xml", "User-Agent": self.user_agent},
        )
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                payload = response.read()
        except (HTTPError, URLError, TimeoutError, OSError):
            return []
        try:
            root = ET.fromstring(payload)
        except ET.ParseError:
            return []
        tracks = []
        for track in root.findall(".//track"):
            lang_code = str(track.attrib.get("lang_code") or "")
            if not lang_code:
                continue
            tracks.append(
                {
                    "lang_code": lang_code,
                    "name": str(track.attrib.get("name") or ""),
                    "kind": str(track.attrib.get("kind") or ""),
                }
            )
        return tracks

    def _watch_caption_tracks(self, video_id: str) -> list[dict[str, str]]:
        request = Request(
            f"https://www.youtube.com/watch?v={video_id}",
            headers={
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-US,en;q=0.9,vi;q=0.8",
                "User-Agent": self.user_agent,
            },
        )
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                html_payload = response.read().decode("utf-8", errors="replace")
        except (HTTPError, URLError, TimeoutError, OSError):
            return []
        player_response = self._extract_player_response(html_payload)
        captions = (
            player_response.get("captions", {})
            .get("playerCaptionsTracklistRenderer", {})
            .get("captionTracks", [])
        )
        tracks = []
        for track in captions if isinstance(captions, list) else []:
            if not isinstance(track, dict):
                continue
            base_url = str(track.get("baseUrl") or "")
            lang_code = str(track.get("languageCode") or "")
            if not base_url or not lang_code:
                continue
            tracks.append(
                {
                    "lang_code": lang_code,
                    "name": "",
                    "kind": "asr" if track.get("kind") == "asr" else "",
                    "base_url": base_url,
                }
            )
        return tracks

    @staticmethod
    def _extract_player_response(html_payload: str) -> dict[str, Any]:
        marker = "ytInitialPlayerResponse = "
        start = html_payload.find(marker)
        if start == -1:
            marker = "ytInitialPlayerResponse="
            start = html_payload.find(marker)
        if start == -1:
            return {}
        start += len(marker)
        while start < len(html_payload) and html_payload[start].isspace():
            start += 1
        if start >= len(html_payload) or html_payload[start] != "{":
            return {}
        depth = 0
        in_string = False
        escaped = False
        for index in range(start, len(html_payload)):
            char = html_payload[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    try:
                        value = json.loads(html_payload[start : index + 1])
                    except json.JSONDecodeError:
                        return {}
                    return value if isinstance(value, dict) else {}
        return {}

    @staticmethod
    def _preferred_tracks(tracks: list[dict[str, str]]) -> list[dict[str, str]]:
        def score(track: dict[str, str]) -> tuple[int, int]:
            language = track.get("lang_code", "")
            manual = 0 if track.get("kind") == "asr" else -1
            if language.startswith("vi"):
                return (0, manual)
            if language.startswith("en"):
                return (1, manual)
            return (2, manual)

        return sorted(tracks, key=score)

    def _fetch_track(self, video_id: str, track: dict[str, str]) -> str:
        base_url = track.get("base_url")
        if base_url:
            separator = "&" if "?" in base_url else "?"
            url = f"{base_url}{separator}{urlencode({'fmt': 'json3'})}"
        else:
            params = {
                "fmt": "json3",
                "v": video_id,
                "lang": track.get("lang_code") or "en",
            }
            if track.get("name"):
                params["name"] = track["name"]
            if track.get("kind"):
                params["kind"] = track["kind"]
            url = f"https://www.youtube.com/api/timedtext?{urlencode(params)}"
        request = Request(
            url,
            headers={"Accept": "application/json,text/xml", "User-Agent": self.user_agent},
        )
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                payload = response.read()
        except (HTTPError, URLError, TimeoutError, OSError):
            return ""
        return self._parse_transcript_payload(payload)

    @staticmethod
    def _parse_transcript_payload(payload: bytes) -> str:
        if not payload:
            return ""
        try:
            data = json.loads(payload)
            chunks = []
            for event in data.get("events") or []:
                for segment in event.get("segs") or []:
                    text = segment.get("utf8")
                    if isinstance(text, str):
                        chunks.append(text)
            return _clean_text(" ".join(chunks))
        except (json.JSONDecodeError, AttributeError):
            pass
        try:
            root = ET.fromstring(payload)
        except ET.ParseError:
            return ""
        return _clean_text(" ".join(node.text or "" for node in root.findall(".//text")))

    def summarize_transcript(self, transcript: str, metadata: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Chưa cấu hình DEEPSEEK_API_KEY")
        compact = transcript[:45000]
        prompt_payload = {
            "video": {
                "title": metadata.get("title") or "",
                "channel_title": metadata.get("channel_title") or "",
                "url": metadata.get("url") or "",
            },
            "transcript": compact,
        }
        payload = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "temperature": 0,
                "thinking": {"type": "disabled"},
                "max_tokens": 4096,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Bạn là chuyên gia phân tích tin tức tài chính cho trader. "
                            "Đọc transcript video YouTube và trả về JSON hợp lệ gồm các khóa: "
                            "summary (chuỗi tiếng Việt 3-5 câu), key_points (mảng 3-7 ý), "
                            "market_impact (chuỗi), assets (mảng ticker/tài sản liên quan), "
                            "sentiment (positive|neutral|negative), risks (mảng lưu ý rủi ro). "
                            "Không bịa số liệu ngoài transcript; nếu thiếu dữ kiện hãy nói rõ."
                        ),
                    },
                    {"role": "user", "content": json.dumps(prompt_payload, ensure_ascii=False)},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = Request(
            self.api_url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.deepseek_api_key}",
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
        return self._parse_summary(str(content))

    @staticmethod
    def _parse_summary(content: str) -> dict[str, Any]:
        cleaned = _JSON_FENCE_RE.sub("", content.strip())
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as error:
            raise RuntimeError("DeepSeek trả về tóm tắt không đúng định dạng JSON") from error
        if not isinstance(payload, dict):
            raise RuntimeError("DeepSeek trả về tóm tắt không hợp lệ")
        summary = str(payload.get("summary") or "").strip()
        if not summary:
            raise RuntimeError("DeepSeek trả về tóm tắt rỗng")
        key_points = payload.get("key_points") if isinstance(payload.get("key_points"), list) else []
        assets = payload.get("assets") if isinstance(payload.get("assets"), list) else []
        risks = payload.get("risks") if isinstance(payload.get("risks"), list) else []
        sentiment = str(payload.get("sentiment") or "neutral").strip().lower()
        if sentiment not in {"positive", "neutral", "negative"}:
            sentiment = "neutral"
        return {
            "summary": summary,
            "key_points": [str(item).strip() for item in key_points if str(item).strip()][:8],
            "market_impact": str(payload.get("market_impact") or "").strip(),
            "assets": [str(item).strip() for item in assets if str(item).strip()][:12],
            "sentiment": sentiment,
            "risks": [str(item).strip() for item in risks if str(item).strip()][:8],
        }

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

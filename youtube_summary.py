from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen


DEEPSEEK_CHAT_URL = "https://api.deepseek.com/chat/completions"
YOUTUBE_SUMMARY_PROMPT_VERSION = "v1"
YOUTUBE_TIMED_TEXT_URL = "https://www.youtube.com/api/timedtext"
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
YOUTUBE_WATCH_URL = "https://www.youtube.com/watch"
_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_SPACE_RE = re.compile(r"\s+")
_PLAYER_RESPONSE_RE = re.compile(r"ytInitialPlayerResponse\s*=\s*")


def parse_youtube_video_id(value: str) -> str:
    raw = str(value or "").strip()
    if _VIDEO_ID_RE.fullmatch(raw):
        return raw
    parsed = urlparse(raw)
    host = parsed.netloc.lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        parts = [part for part in parsed.path.split("/") if part]
        query = parse_qs(parsed.query)
        candidate = query.get("v", [""])[0]
        if not candidate and parts and parts[0] in {"embed", "shorts", "live"} and len(parts) > 1:
            candidate = parts[1]
    else:
        candidate = ""
    if not _VIDEO_ID_RE.fullmatch(candidate):
        raise ValueError("Link YouTube không hợp lệ")
    return candidate


def transcript_hash(transcript: str) -> str:
    normalized = _SPACE_RE.sub(" ", transcript.strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _clean_text(value: str) -> str:
    return _SPACE_RE.sub(" ", html.unescape(value or "").replace("\n", " ")).strip()


class YouTubeSummaryService:
    def __init__(self, timeout: float | None = None) -> None:
        self.youtube_api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
        self.deepseek_api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        self.model = os.environ.get(
            "DEEPSEEK_SUMMARY_MODEL",
            os.environ.get("DEEPSEEK_TRANSLATION_MODEL", "deepseek-v4-pro"),
        ).strip()
        self.api_url = os.environ.get("DEEPSEEK_API_URL", DEEPSEEK_CHAT_URL).strip()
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
        return f"deepseek:{self.model}:youtube-summary:{YOUTUBE_SUMMARY_PROMPT_VERSION}"

    def get_transcript(self, url: str) -> dict[str, Any]:
        video_id = parse_youtube_video_id(url)
        metadata = self._fetch_metadata(video_id)
        tracks = self._list_caption_tracks(video_id)
        if not tracks:
            raise RuntimeError("Video này không có transcript công khai khả dụng")
        track = self._choose_caption_track(tracks)
        transcript = self._download_transcript(video_id, track)
        if not transcript:
            raise RuntimeError("Không đọc được nội dung transcript của video")
        return {
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "metadata": metadata,
            "caption": {
                "language": track.get("lang_code", ""),
                "name": track.get("name", ""),
                "kind": track.get("kind", ""),
            },
            "transcript": transcript,
            "transcript_hash": transcript_hash(transcript),
            "fetched_at": int(time.time()),
        }

    def summarize_transcript(self, transcript: dict[str, Any], target_language: str = "vi") -> dict[str, Any]:
        if target_language != "vi":
            raise ValueError("Hiện chỉ hỗ trợ tóm tắt tiếng Việt")
        if not self.configured:
            raise RuntimeError("Chưa cấu hình DEEPSEEK_API_KEY")
        text = str(transcript.get("transcript") or "")
        if len(text) < 80:
            raise RuntimeError("Transcript quá ngắn để tóm tắt")
        clipped = text[:45000]
        metadata = transcript.get("metadata") if isinstance(transcript.get("metadata"), dict) else {}
        payload = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "temperature": 0.1,
                "thinking": {"type": "disabled"},
                "max_tokens": 4096,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Bạn là analyst tin tức tài chính. Tóm tắt transcript YouTube sang tiếng Việt, "
                            "chỉ dùng thông tin có trong transcript/metadata, không suy đoán. Giữ nguyên số liệu, "
                            "ticker, tên riêng. Trả về JSON hợp lệ dạng "
                            '{"summary":"...","key_points":["..."],"market_impact":"...",'
                            '"assets":["..."],"sentiment":"positive|neutral|negative","risk_notes":["..."]}.'
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "video": {
                                    "title": metadata.get("title", ""),
                                    "channel": metadata.get("channel_title", ""),
                                    "published_at": metadata.get("published_at", ""),
                                },
                                "transcript": clipped,
                            },
                            ensure_ascii=False,
                        ),
                    },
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
            raise self._http_error(error, "DeepSeek") from error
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

    def _fetch_metadata(self, video_id: str) -> dict[str, str]:
        if not self.youtube_api_key:
            return {}
        query = urlencode(
            {
                "part": "snippet,contentDetails",
                "id": video_id,
                "key": self.youtube_api_key,
            }
        )
        request = Request(f"{YOUTUBE_VIDEOS_URL}?{query}", headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                data = json.loads(response.read())
        except HTTPError as error:
            raise self._http_error(error, "YouTube Data API") from error
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Không thể đọc metadata YouTube: {error}") from error
        items = data.get("items") if isinstance(data, dict) else None
        if not items:
            return {}
        item = items[0]
        snippet = item.get("snippet") or {}
        content = item.get("contentDetails") or {}
        return {
            "title": str(snippet.get("title") or ""),
            "channel_title": str(snippet.get("channelTitle") or ""),
            "published_at": str(snippet.get("publishedAt") or ""),
            "duration": str(content.get("duration") or ""),
        }

    def _list_caption_tracks(self, video_id: str) -> list[dict[str, str]]:
        tracks = self._list_player_caption_tracks(video_id)
        if tracks:
            return tracks
        tracks = self._list_watch_caption_tracks(video_id)
        if tracks:
            return tracks
        query = urlencode({"type": "list", "v": video_id})
        request = Request(f"{YOUTUBE_TIMED_TEXT_URL}?{query}", headers={"Accept": "application/xml"})
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                payload = response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            raise RuntimeError(f"Không thể đọc danh sách transcript YouTube: {error}") from error
        if not payload.strip():
            return []
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as error:
            raise RuntimeError("YouTube trả về danh sách transcript không hợp lệ") from error
        tracks: list[dict[str, str]] = []
        for node in root.findall("track"):
            tracks.append(
                {
                    "lang_code": str(node.attrib.get("lang_code") or ""),
                    "name": str(node.attrib.get("name") or ""),
                    "kind": str(node.attrib.get("kind") or ""),
                }
            )
        return tracks

    def _list_player_caption_tracks(self, video_id: str) -> list[dict[str, str]]:
        payload = json.dumps(
            {
                "context": {
                    "client": {
                        "clientName": "ANDROID",
                        "clientVersion": "20.10.38",
                        "hl": "en",
                        "gl": "US",
                    }
                },
                "videoId": video_id,
            }
        ).encode("utf-8")
        request = Request(
            "https://www.youtube.com/youtubei/v1/player",
            data=payload,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                data = json.loads(response.read())
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
            return []
        renderer = (
            data.get("captions", {}).get("playerCaptionsTracklistRenderer", {})
            if isinstance(data, dict)
            else {}
        )
        caption_tracks = renderer.get("captionTracks", []) if isinstance(renderer, dict) else []
        return self._caption_tracks_from_nodes(caption_tracks)

    def _list_watch_caption_tracks(self, video_id: str) -> list[dict[str, str]]:
        query = urlencode({"v": video_id})
        request = Request(
            f"{YOUTUBE_WATCH_URL}?{query}",
            headers={
                "Accept": "text/html",
                "Accept-Language": "vi,en-US;q=0.9,en;q=0.8",
                "User-Agent": "Mozilla/5.0",
            },
        )
        try:
            with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                html_text = response.read().decode("utf-8", errors="replace")
        except (HTTPError, URLError, TimeoutError, OSError):
            return []
        return self._caption_tracks_from_watch_html(html_text)

    @staticmethod
    def _caption_tracks_from_watch_html(html_text: str) -> list[dict[str, str]]:
        match = _PLAYER_RESPONSE_RE.search(html_text or "")
        if not match:
            return []
        decoder = json.JSONDecoder()
        try:
            payload, _ = decoder.raw_decode(html_text[match.end() :])
        except json.JSONDecodeError:
            return []
        renderer = (
            payload.get("captions", {})
            .get("playerCaptionsTracklistRenderer", {})
            if isinstance(payload, dict)
            else {}
        )
        caption_tracks = renderer.get("captionTracks", []) if isinstance(renderer, dict) else []
        return YouTubeSummaryService._caption_tracks_from_nodes(caption_tracks)

    @staticmethod
    def _caption_tracks_from_nodes(caption_tracks: Any) -> list[dict[str, str]]:
        tracks: list[dict[str, str]] = []
        for node in caption_tracks:
            if not isinstance(node, dict):
                continue
            name = node.get("name") if isinstance(node.get("name"), dict) else {}
            simple_name = str(name.get("simpleText") or "")
            if not simple_name and isinstance(name.get("runs"), list):
                simple_name = "".join(
                    str(item.get("text") or "") for item in name["runs"] if isinstance(item, dict)
                )
            tracks.append(
                {
                    "lang_code": str(node.get("languageCode") or ""),
                    "name": simple_name,
                    "kind": str(node.get("kind") or ""),
                    "base_url": str(node.get("baseUrl") or ""),
                }
            )
        return tracks

    @staticmethod
    def _choose_caption_track(tracks: list[dict[str, str]]) -> dict[str, str]:
        languages = ("vi", "en", "en-US", "en-GB")
        for language in languages:
            for track in tracks:
                if track.get("lang_code") == language:
                    return track
        for track in tracks:
            if not track.get("kind"):
                return track
        return tracks[0]

    def _download_transcript(self, video_id: str, track: dict[str, str]) -> str:
        last_error: Exception | None = None
        for transcript_url in self._transcript_urls(video_id, track):
            request = Request(
                transcript_url,
                headers={"Accept": "application/json, application/xml", "User-Agent": "Mozilla/5.0"},
            )
            try:
                with urlopen(request, timeout=min(self.timeout, 45.0)) as response:
                    payload = response.read()
            except (HTTPError, URLError, TimeoutError, OSError) as error:
                last_error = error
                continue
            text = self._parse_transcript_payload(payload)
            if text:
                return text
        if last_error:
            raise RuntimeError(f"Không thể tải transcript YouTube: {last_error}") from last_error
        raise RuntimeError("Không đọc được nội dung transcript của video")

    @staticmethod
    def _parse_transcript_payload(payload: bytes) -> str:
        if not payload.strip():
            return ""
        try:
            data = json.loads(payload)
            chunks = []
            for event in data.get("events", []):
                text = "".join(seg.get("utf8", "") for seg in event.get("segs", []))
                cleaned = _clean_text(text)
                if cleaned:
                    chunks.append(cleaned)
            return _clean_text(" ".join(chunks))
        except (json.JSONDecodeError, AttributeError):
            pass
        try:
            root = ET.fromstring(payload)
        except ET.ParseError:
            return ""
        chunks = [node.text or "" for node in root.findall(".//text")]
        if not chunks:
            chunks = [node.text or "" for node in root.findall(".//s")]
        return _clean_text(" ".join(chunks))

    @staticmethod
    def _transcript_urls(video_id: str, track: dict[str, str]) -> list[str]:
        urls = []
        base_url = track.get("base_url")
        if base_url and "fmt=" in urlparse(base_url).query:
            urls.append(base_url)
        urls.append(YouTubeSummaryService._transcript_url(video_id, track, "json3"))
        urls.append(YouTubeSummaryService._transcript_url(video_id, track, "srv3"))
        return list(dict.fromkeys(urls))

    @staticmethod
    def _transcript_url(video_id: str, track: dict[str, str], fmt: str) -> str:
        base_url = track.get("base_url")
        if base_url:
            parsed = urlparse(base_url)
            query = dict(parse_qsl(parsed.query))
            query["fmt"] = fmt
            return urlunparse(
                (parsed.scheme, parsed.netloc, parsed.path, "", urlencode(query), "")
            )
        query = {
            "v": video_id,
            "lang": track.get("lang_code", ""),
            "fmt": fmt,
        }
        if track.get("name"):
            query["name"] = track["name"]
        if track.get("kind"):
            query["kind"] = track["kind"]
        return f"{YOUTUBE_TIMED_TEXT_URL}?{urlencode(query)}"

    @staticmethod
    def _parse_summary(content: str) -> dict[str, Any]:
        cleaned = _JSON_FENCE_RE.sub("", content.strip())
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as error:
            raise RuntimeError("DeepSeek trả về tóm tắt không đúng định dạng JSON") from error
        if not isinstance(payload, dict):
            raise RuntimeError("DeepSeek không trả về object tóm tắt")
        sentiment = str(payload.get("sentiment") or "neutral")
        if sentiment not in {"positive", "neutral", "negative"}:
            sentiment = "neutral"
        return {
            "summary": str(payload.get("summary") or "").strip(),
            "key_points": [str(item).strip() for item in payload.get("key_points", []) if str(item).strip()][:8],
            "market_impact": str(payload.get("market_impact") or "").strip(),
            "assets": [str(item).strip() for item in payload.get("assets", []) if str(item).strip()][:12],
            "sentiment": sentiment,
            "risk_notes": [str(item).strip() for item in payload.get("risk_notes", []) if str(item).strip()][:6],
        }

    @staticmethod
    def _http_error(error: HTTPError, provider: str) -> RuntimeError:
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
        return RuntimeError(f"{provider} trả về HTTP {error.code}{suffix}")

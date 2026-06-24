from __future__ import annotations

import hashlib
import html
import importlib
import importlib.util
import json
import os
import re
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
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
_VTT_TIMESTAMP_RE = re.compile(
    r"(?P<start>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})\s+-->\s+"
    r"(?P<end>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})"
)
_WORD_RE = re.compile(r"[A-Za-zÀ-ỹ0-9][A-Za-zÀ-ỹ0-9_+-]{2,}")
_KEYWORD_STOPWORDS = {
    "the",
    "and",
    "for",
    "that",
    "this",
    "with",
    "from",
    "you",
    "your",
    "are",
    "was",
    "were",
    "have",
    "has",
    "but",
    "not",
    "they",
    "their",
    "there",
    "what",
    "when",
    "where",
    "how",
    "why",
    "can",
    "will",
    "would",
    "could",
    "should",
    "một",
    "các",
    "cho",
    "của",
    "với",
    "trong",
    "được",
    "không",
    "này",
    "những",
    "người",
    "video",
    "youtube",
}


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


def _vtt_seconds(value: str) -> float:
    normalized = value.replace(",", ".")
    parts = normalized.split(":")
    seconds = float(parts[-1])
    minutes = int(parts[-2]) if len(parts) >= 2 else 0
    hours = int(parts[-3]) if len(parts) >= 3 else 0
    return hours * 3600 + minutes * 60 + seconds


class YouTubeSummaryService:
    def __init__(self, timeout: float | None = None) -> None:
        self.youtube_api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
        self.deepseek_api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        self.ytdlp_cookies_file = os.environ.get("YTDLP_COOKIES_FILE", "").strip()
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

    def get_video_content(self, url: str, language: str = "auto") -> dict[str, Any]:
        requested_language = self._normalize_language(language)
        video_id = parse_youtube_video_id(url)
        metadata = self._fetch_metadata(video_id)
        subtitle = self._get_subtitle_with_ytdlp(url, requested_language)
        if subtitle:
            transcript = subtitle
        else:
            transcript = self._get_public_caption_transcript(video_id, metadata, requested_language)
        if not transcript:
            transcript = self._transcribe_audio_with_funasr(url, requested_language)
        text = str(transcript.get("transcript") or "")
        if not text:
            raise RuntimeError("Không đọc được nội dung video")
        summary = self.summarize_video_content(transcript, target_language=self._summary_language(requested_language))
        return {
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "metadata": {**metadata, **(transcript.get("metadata") if isinstance(transcript.get("metadata"), dict) else {})},
            "language": transcript.get("language") or requested_language,
            "source": transcript.get("source", ""),
            "caption": transcript.get("caption", {}),
            "transcript": text,
            "transcript_excerpt": text[:5000],
            "transcript_segments": transcript.get("transcript_segments", []),
            "summary": summary.get("summary", ""),
            "keywords": summary.get("keywords", []),
            "summary_provider": summary.get("provider", "local"),
            "configured": self.configured,
            "provider": "funasr" if transcript.get("source") == "audio_asr" else "yt-dlp",
            "model": transcript.get("model", ""),
            "fetched_at": int(time.time()),
        }

    def transcribe_audio_file(
        self, audio_path: str | Path, language: str = "auto", title: str = ""
    ) -> dict[str, Any]:
        requested_language = self._normalize_language(language)
        path = Path(audio_path)
        if not path.is_file():
            raise RuntimeError("Không tìm thấy file audio")
        result = self._run_funasr(path, requested_language)
        parsed = self._parse_funasr_result(result)
        text = parsed["transcript"]
        if not text:
            raise RuntimeError("FunASR không trả về transcript")
        summary = self.summarize_video_content(
            {
                "metadata": {"title": title or path.name, "channel_title": "Local audio"},
                "source": "audio_upload",
                "transcript": text,
            },
            target_language=self._summary_language(requested_language),
        )
        return {
            "video_id": "",
            "url": "",
            "metadata": {"title": title or path.name, "channel_title": "Local audio"},
            "language": requested_language,
            "source": "audio_upload",
            "caption": {"language": requested_language, "name": "FunASR", "kind": "audio_upload"},
            "transcript": text,
            "transcript_excerpt": text[:5000],
            "transcript_segments": parsed["segments"],
            "summary": summary.get("summary", ""),
            "keywords": summary.get("keywords", []),
            "summary_provider": summary.get("provider", "local"),
            "configured": self.configured,
            "provider": "funasr",
            "model": os.environ.get("FUNASR_MODEL", "iic/SenseVoiceSmall").strip(),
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

    def summarize_video_content(self, transcript: dict[str, Any], target_language: str = "vi") -> dict[str, Any]:
        text = str(transcript.get("transcript") or "")
        if len(text) < 80 or not self.configured:
            return {
                "summary": self._local_summary(text),
                "keywords": self._extract_keywords(text),
                "provider": "local",
            }
        clipped = text[:45000]
        language_name = "tiếng Anh" if target_language == "en" else "tiếng Việt"
        metadata = transcript.get("metadata") if isinstance(transcript.get("metadata"), dict) else {}
        payload = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "temperature": 0.1,
                "thinking": {"type": "disabled"},
                "max_tokens": 2048,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            f"Tóm tắt transcript YouTube bằng {language_name}. Chỉ dùng thông tin trong transcript, "
                            "không suy đoán. Trả về JSON hợp lệ dạng "
                            '{"summary":"...","keywords":["..."]}. Keywords là 5-12 cụm từ quan trọng.'
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "video": {
                                    "title": metadata.get("title", ""),
                                    "channel": metadata.get("channel_title", ""),
                                    "source": transcript.get("source", ""),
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
            content = result["choices"][0]["message"]["content"]
            payload = json.loads(_JSON_FENCE_RE.sub("", str(content).strip()))
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError, KeyError, IndexError, TypeError):
            return {
                "summary": self._local_summary(text),
                "keywords": self._extract_keywords(text),
                "provider": "local",
            }
        keywords = payload.get("keywords", []) if isinstance(payload, dict) else []
        return {
            "summary": str(payload.get("summary") or "").strip() or self._local_summary(text),
            "keywords": [str(item).strip() for item in keywords if str(item).strip()][:12],
            "provider": "deepseek",
        }

    @staticmethod
    def _normalize_language(language: str) -> str:
        value = str(language or "auto").strip().lower()
        return value if value in {"auto", "vi", "en"} else "auto"

    @staticmethod
    def _summary_language(language: str) -> str:
        return "en" if language == "en" else "vi"

    def _get_subtitle_with_ytdlp(self, url: str, language: str) -> dict[str, Any] | None:
        ytdlp = self._load_ytdlp()
        if not ytdlp:
            return None
        options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
        }
        self._apply_ytdlp_cookies(options)
        try:
            with ytdlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception:
            return None
        track = self._select_ytdlp_subtitle(info, language)
        if not track:
            return None
        request = Request(
            track["url"],
            headers={"Accept": "application/json, text/vtt, text/plain", "User-Agent": "Mozilla/5.0"},
        )
        try:
            with urlopen(request, timeout=min(self.timeout, 45.0)) as response:
                payload = response.read()
        except (HTTPError, URLError, TimeoutError, OSError):
            return None
        parsed = self._parse_subtitle_payload(payload, track.get("ext", ""))
        text = parsed["transcript"]
        if not text:
            return None
        return {
            "metadata": self._metadata_from_ytdlp(info),
            "language": track.get("language", ""),
            "source": "subtitle" if track.get("kind") == "manual" else "youtube_asr",
            "caption": {
                "language": track.get("language", ""),
                "name": track.get("name", ""),
                "kind": track.get("kind", ""),
                "ext": track.get("ext", ""),
            },
            "transcript": text,
            "transcript_segments": parsed["segments"],
        }

    def _get_public_caption_transcript(
        self, video_id: str, metadata: dict[str, str], language: str
    ) -> dict[str, Any] | None:
        try:
            tracks = self._list_caption_tracks(video_id)
        except RuntimeError:
            return None
        if not tracks:
            return None
        track = self._choose_caption_track_for_language(tracks, language)
        try:
            parsed = self._download_transcript_with_segments(video_id, track)
        except RuntimeError:
            return None
        transcript = parsed["transcript"]
        if not transcript:
            return None
        source = "youtube_asr" if track.get("kind") == "asr" else "subtitle"
        return {
            "metadata": metadata,
            "language": track.get("lang_code", ""),
            "source": source,
            "caption": {
                "language": track.get("lang_code", ""),
                "name": track.get("name", ""),
                "kind": track.get("kind", ""),
            },
            "transcript": transcript,
            "transcript_segments": parsed["segments"],
        }

    def _transcribe_audio_with_funasr(self, url: str, language: str) -> dict[str, Any]:
        ytdlp = self._load_ytdlp()
        if not ytdlp:
            raise RuntimeError("Video không có subtitle khả dụng. Cần cài yt-dlp để tải audio: pip install yt-dlp")
        automodel = self._load_funasr_automodel()
        if not automodel:
            raise RuntimeError(
                "Video không có subtitle khả dụng. Cần cài FunASR để nhận dạng audio: "
                "pip install torch torchaudio funasr"
            )
        with tempfile.TemporaryDirectory(prefix="youtube-asr-") as directory:
            output = str(Path(directory) / "%(id)s.%(ext)s")
            options = {
                "format": "bestaudio/best",
                "outtmpl": output,
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
            }
            self._apply_ytdlp_cookies(options)
            try:
                with ytdlp.YoutubeDL(options) as ydl:
                    info = ydl.extract_info(url, download=True)
                    audio_path = Path(ydl.prepare_filename(info))
            except Exception as error:
                raise RuntimeError(f"Không thể tải audio YouTube bằng yt-dlp: {error}") from error
            if not audio_path.exists():
                matches = list(Path(directory).glob("*"))
                audio_path = matches[0] if matches else audio_path
            result = self._run_funasr(audio_path, language)
        parsed = self._parse_funasr_result(result)
        if not parsed["transcript"]:
            raise RuntimeError("FunASR không trả về transcript")
        model_name = os.environ.get("FUNASR_MODEL", "iic/SenseVoiceSmall").strip()
        return {
            "metadata": self._metadata_from_ytdlp(info),
            "language": language,
            "source": "audio_asr",
            "caption": {"language": language, "name": "FunASR", "kind": "audio_asr"},
            "transcript": parsed["transcript"],
            "transcript_segments": parsed["segments"],
            "model": model_name,
        }

    def _run_funasr(self, audio_path: Path, language: str) -> Any:
        automodel = self._load_funasr_automodel()
        if not automodel:
            raise RuntimeError("Cần cài FunASR để nhận dạng audio: pip install torch torchaudio funasr")
        model_name = os.environ.get("FUNASR_MODEL", "iic/SenseVoiceSmall").strip()
        device = os.environ.get("FUNASR_DEVICE", "cpu").strip()
        try:
            model = automodel(
                model=model_name,
                vad_model=os.environ.get("FUNASR_VAD_MODEL", "fsmn-vad").strip() or None,
                device=device,
            )
            kwargs: dict[str, Any] = {"input": str(audio_path), "batch_size_s": 300}
            if language in {"vi", "en"}:
                kwargs["language"] = language
            return model.generate(**kwargs)
        except Exception as error:
            raise RuntimeError(f"FunASR không nhận dạng được audio: {error}") from error

    @staticmethod
    def _load_ytdlp() -> Any | None:
        if importlib.util.find_spec("yt_dlp") is None:
            return None
        return importlib.import_module("yt_dlp")

    @staticmethod
    def _load_funasr_automodel() -> Any | None:
        if importlib.util.find_spec("funasr") is None:
            return None
        module = importlib.import_module("funasr")
        return getattr(module, "AutoModel", None)

    def _apply_ytdlp_cookies(self, options: dict[str, Any]) -> None:
        if self.ytdlp_cookies_file:
            options["cookiefile"] = self.ytdlp_cookies_file

    @staticmethod
    def _metadata_from_ytdlp(info: dict[str, Any]) -> dict[str, str]:
        if not isinstance(info, dict):
            return {}
        return {
            "title": str(info.get("title") or ""),
            "channel_title": str(info.get("channel") or info.get("uploader") or ""),
            "published_at": str(info.get("upload_date") or ""),
            "duration": str(info.get("duration_string") or info.get("duration") or ""),
        }

    @staticmethod
    def _select_ytdlp_subtitle(info: dict[str, Any], language: str) -> dict[str, str] | None:
        manual = info.get("subtitles") if isinstance(info, dict) else None
        automatic = info.get("automatic_captions") if isinstance(info, dict) else None
        candidates: list[dict[str, str]] = []
        for kind, tracks_by_language in (("manual", manual), ("automatic", automatic)):
            if not isinstance(tracks_by_language, dict):
                continue
            for track_language, tracks in tracks_by_language.items():
                if not isinstance(tracks, list):
                    continue
                for track in tracks:
                    if not isinstance(track, dict) or not track.get("url"):
                        continue
                    candidates.append(
                        {
                            "language": str(track_language),
                            "kind": kind,
                            "ext": str(track.get("ext") or ""),
                            "url": str(track.get("url") or ""),
                            "name": str(track.get("name") or ""),
                        }
                    )
        if not candidates:
            return None
        language_order = ["vi", "en"] if language == "auto" else [language]
        ext_order = ["json3", "srv3", "vtt", "ttml", "srt"]
        for preferred_language in language_order:
            for preferred_kind in ("manual", "automatic"):
                for preferred_ext in ext_order:
                    for candidate in candidates:
                        if (
                            candidate["language"].lower().startswith(preferred_language)
                            and candidate["kind"] == preferred_kind
                            and candidate["ext"].lower() == preferred_ext
                        ):
                            return candidate
                for candidate in candidates:
                    if candidate["language"].lower().startswith(preferred_language) and candidate["kind"] == preferred_kind:
                        return candidate
        return candidates[0]

    @staticmethod
    def _choose_caption_track_for_language(tracks: list[dict[str, str]], language: str) -> dict[str, str]:
        if language in {"vi", "en"}:
            for track in tracks:
                if str(track.get("lang_code") or "").lower().startswith(language):
                    return track
        return YouTubeSummaryService._choose_caption_track(tracks)

    @staticmethod
    def _parse_subtitle_payload(payload: bytes, ext: str = "") -> dict[str, Any]:
        text = YouTubeSummaryService._parse_transcript_payload(payload)
        segments: list[dict[str, Any]] = []
        lowered_ext = (ext or "").lower()
        if lowered_ext == "json3" or payload.lstrip().startswith(b"{"):
            segments = YouTubeSummaryService._parse_json3_segments(payload)
        elif lowered_ext == "srv3" or b"<timedtext" in payload[:200]:
            segments = YouTubeSummaryService._parse_srv3_segments(payload)
        elif lowered_ext in {"vtt", "srt"} or b"-->" in payload[:500]:
            segments = YouTubeSummaryService._parse_vtt_segments(payload.decode("utf-8", errors="replace"))
            if not text:
                text = _clean_text(" ".join(segment["text"] for segment in segments))
        return {"transcript": text, "segments": segments}

    @staticmethod
    def _parse_json3_segments(payload: bytes) -> list[dict[str, Any]]:
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            return []
        segments = []
        for event in data.get("events", []):
            text = _clean_text("".join(seg.get("utf8", "") for seg in event.get("segs", [])))
            if not text:
                continue
            start_ms = int(event.get("tStartMs") or 0)
            duration_ms = int(event.get("dDurationMs") or 0)
            segments.append(
                {
                    "start": round(start_ms / 1000, 3),
                    "end": round((start_ms + duration_ms) / 1000, 3) if duration_ms else None,
                    "text": text,
                }
            )
        return segments

    @staticmethod
    def _parse_srv3_segments(payload: bytes) -> list[dict[str, Any]]:
        try:
            root = ET.fromstring(payload)
        except ET.ParseError:
            return []
        segments = []
        for paragraph in root.findall(".//p"):
            text = _clean_text(" ".join(node.text or "" for node in paragraph.findall(".//s")))
            if not text:
                text = _clean_text(paragraph.text or "")
            if not text:
                continue
            try:
                start_ms = int(paragraph.attrib.get("t") or 0)
            except ValueError:
                start_ms = 0
            try:
                duration_ms = int(paragraph.attrib.get("d") or 0)
            except ValueError:
                duration_ms = 0
            segments.append(
                {
                    "start": round(start_ms / 1000, 3),
                    "end": round((start_ms + duration_ms) / 1000, 3) if duration_ms else None,
                    "text": text,
                }
            )
        return segments

    @staticmethod
    def _parse_vtt_segments(content: str) -> list[dict[str, Any]]:
        segments = []
        blocks = re.split(r"\n\s*\n", content.replace("\r\n", "\n"))
        for block in blocks:
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            timestamp_index = next((index for index, line in enumerate(lines) if "-->" in line), -1)
            if timestamp_index < 0:
                continue
            match = _VTT_TIMESTAMP_RE.search(lines[timestamp_index])
            if not match:
                continue
            text = _clean_text(" ".join(line for line in lines[timestamp_index + 1 :] if not line.startswith(("NOTE", "STYLE"))))
            text = re.sub(r"<[^>]+>", "", text)
            if text:
                segments.append(
                    {
                        "start": round(_vtt_seconds(match.group("start")), 3),
                        "end": round(_vtt_seconds(match.group("end")), 3),
                        "text": _clean_text(text),
                    }
                )
        return segments

    @staticmethod
    def _parse_funasr_result(result: Any) -> dict[str, Any]:
        items = result if isinstance(result, list) else [result]
        segments: list[dict[str, Any]] = []
        full_text = []
        for item in items:
            if not isinstance(item, dict):
                continue
            sentence_info = item.get("sentence_info")
            if isinstance(sentence_info, list):
                for sentence in sentence_info:
                    if not isinstance(sentence, dict):
                        continue
                    text = _clean_text(str(sentence.get("sentence") or sentence.get("text") or ""))
                    if not text:
                        continue
                    start = sentence.get("start")
                    end = sentence.get("end")
                    segments.append(
                        {
                            "start": round(float(start) / 1000, 3) if start is not None else None,
                            "end": round(float(end) / 1000, 3) if end is not None else None,
                            "text": text,
                            "speaker": sentence.get("spk"),
                        }
                    )
                    full_text.append(text)
            text = _clean_text(str(item.get("text") or ""))
            if text and not full_text:
                full_text.append(text)
        return {"transcript": _clean_text(" ".join(full_text)), "segments": segments}

    @staticmethod
    def _local_summary(text: str) -> str:
        cleaned = _clean_text(text)
        if not cleaned:
            return ""
        sentences = re.split(r"(?<=[.!?。！？])\s+", cleaned)
        return _clean_text(" ".join(sentences[:3]))[:900]

    @staticmethod
    def _extract_keywords(text: str) -> list[str]:
        counts: dict[str, int] = {}
        for word in _WORD_RE.findall(text.lower()):
            if word in _KEYWORD_STOPWORDS or word.isdigit():
                continue
            counts[word] = counts.get(word, 0) + 1
        return [word for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:12]]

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
        return self._download_transcript_with_segments(video_id, track)["transcript"]

    def _download_transcript_with_segments(self, video_id: str, track: dict[str, str]) -> dict[str, Any]:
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
            fmt = dict(parse_qsl(urlparse(transcript_url).query)).get("fmt", "")
            parsed = self._parse_subtitle_payload(payload, fmt)
            if parsed["transcript"]:
                return parsed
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

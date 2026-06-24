from __future__ import annotations

import argparse
import base64
import cgi
import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import shutil
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from economic_calendar import TapChiPhoWallCalendarProvider
from economic_calendar_store import EconomicCalendarStore
from market_news import MarketNewsService
from market_news_store import MarketNewsStore
from news_translation import NewsTranslationService
from trading_plan_store import TradingPlanStore
from trading_journal_store import TradingJournalStore
from vps_monitor import allowed_scan_roots, quick_check, scan_directory
from youtube_summary import YouTubeSummaryService


PROJECT_DIR = Path(__file__).resolve().parent
WEB_DIR = PROJECT_DIR / "web"
MAX_BODY_SIZE = 1_000_000
MAX_UPLOAD_SIZE = int(os.environ.get("DASHBOARD_MAX_UPLOAD_SIZE", str(250 * 1024 * 1024)))
SCAN_LOCK = threading.Lock()
NEWS_REFRESH_LOCK = threading.Lock()
NEWS_TRANSLATION_LOCK = threading.Lock()
ECONOMIC_CALENDAR_LOCK = threading.Lock()
YOUTUBE_SUMMARY_LOCK = threading.Lock()


class DashboardApp:
    def __init__(self) -> None:
        plan_path = Path(os.environ.get("TRADING_PLAN_FILE", PROJECT_DIR / "state" / "trading_plans.json"))
        self.plans = TradingPlanStore(plan_path)
        journal_path = Path(os.environ.get("TRADING_JOURNAL_FILE", PROJECT_DIR / "state" / "trading_journal.json"))
        self.journal = TradingJournalStore(journal_path)
        self.scan_roots = allowed_scan_roots(PROJECT_DIR)
        self.username = os.environ.get("DASHBOARD_USERNAME", "")
        self.password = os.environ.get("DASHBOARD_PASSWORD", "")
        self.csrf_token = secrets.token_urlsafe(24)
        self.market_news = MarketNewsService()
        self.news_translation = NewsTranslationService()
        self.youtube_summary = YouTubeSummaryService()
        news_path = Path(os.environ.get("MARKET_NEWS_DB", PROJECT_DIR / "state" / "market_news.sqlite3"))
        self.market_news_store = MarketNewsStore(
            news_path,
            retention_days=int(os.environ.get("MARKET_NEWS_RETENTION_DAYS", "90")),
            translation_engine=self.news_translation.cache_key,
        )
        self.economic_calendar = TapChiPhoWallCalendarProvider()
        self.economic_calendar_store = EconomicCalendarStore(
            news_path, retention_days=int(os.environ.get("MARKET_NEWS_RETENTION_DAYS", "90"))
        )

    @property
    def authentication_enabled(self) -> bool:
        return bool(self.username and self.password)


APP = DashboardApp()


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "TradingDashboard/1.0"

    def log_message(self, format: str, *args: object) -> None:
        super().log_message(format, *args)

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: https:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'",
        )
        self.send_header("Cache-Control", "no-store")

    def _json(self, value: Any, status: int = HTTPStatus.OK) -> None:
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(payload)

    def _download(self, filename: str, content: str, content_type: str) -> None:
        payload = content.encode("utf-8-sig")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(payload)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(payload)

    def _error(self, message: str, status: int = HTTPStatus.BAD_REQUEST) -> None:
        self._json({"error": message}, status)

    def _authorized(self) -> bool:
        if not APP.authentication_enabled:
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(header[6:], validate=True).decode("utf-8")
            username, password = raw.split(":", 1)
        except (ValueError, UnicodeDecodeError):
            return False
        return hmac.compare_digest(username, APP.username) and hmac.compare_digest(password, APP.password)

    def _require_auth(self) -> bool:
        if self._authorized():
            return True
        self.send_response(HTTPStatus.UNAUTHORIZED)
        self.send_header("WWW-Authenticate", 'Basic realm="Trading dashboard", charset="UTF-8"')
        self._security_headers()
        self.end_headers()
        return False

    def _require_write_guard(self) -> bool:
        if not self._require_csrf_token():
            return False
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if content_type != "application/json":
            self._error("Content-Type phải là application/json", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return False
        return True

    def _require_csrf_token(self) -> bool:
        if self.headers.get("X-Dashboard-Token") != APP.csrf_token:
            self._error("Yêu cầu không hợp lệ", HTTPStatus.FORBIDDEN)
            return False
        return True

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Content-Length không hợp lệ") from error
        if length <= 0 or length > MAX_BODY_SIZE:
            raise ValueError("Kích thước request không hợp lệ")
        try:
            value = json.loads(self.rfile.read(length))
        except json.JSONDecodeError as error:
            raise ValueError("JSON không hợp lệ") from error
        if not isinstance(value, dict):
            raise ValueError("Nội dung request phải là object")
        return value

    def _read_audio_upload(self) -> tuple[Path, str, str]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Content-Length không hợp lệ") from error
        if length <= 0 or length > MAX_UPLOAD_SIZE:
            raise ValueError("Kích thước file upload không hợp lệ")
        content_type = self.headers.get("Content-Type", "")
        if not content_type.startswith("multipart/form-data"):
            raise ValueError("Content-Type phải là multipart/form-data")
        form = cgi.FieldStorage(
            fp=self.rfile,
            headers=self.headers,
            environ={
                "REQUEST_METHOD": "POST",
                "CONTENT_TYPE": content_type,
                "CONTENT_LENGTH": str(length),
            },
        )
        file_item = form["audio"] if "audio" in form else None
        if isinstance(file_item, list):
            file_item = file_item[0] if file_item else None
        if file_item is None or not getattr(file_item, "file", None):
            raise ValueError("Vui lòng chọn file audio")
        filename = Path(str(getattr(file_item, "filename", "") or "audio")).name
        suffix = Path(filename).suffix[:16]
        language = str(form.getfirst("language", "auto") or "auto")
        temporary = tempfile.NamedTemporaryFile(prefix="audio-upload-", suffix=suffix, delete=False)
        temporary_path = Path(temporary.name)
        try:
            with temporary:
                shutil.copyfileobj(file_item.file, temporary)
        except OSError as error:
            temporary_path.unlink(missing_ok=True)
            raise RuntimeError(f"Không lưu được file upload: {error}") from error
        return temporary_path, filename, language

    def _serve_static(self, request_path: str) -> None:
        relative = "index.html" if request_path in ("", "/") else unquote(request_path.lstrip("/"))
        target = (WEB_DIR / relative).resolve()
        if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
            self._error("Không tìm thấy", HTTPStatus.NOT_FOUND)
            return
        if not target.is_file():
            target = WEB_DIR / "index.html"
        try:
            payload = target.read_bytes()
        except OSError:
            self._error("Không tìm thấy", HTTPStatus.NOT_FOUND)
            return
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8" if content_type.startswith("text/") else content_type)
        self.send_header("Content-Length", str(len(payload)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        if not self._require_auth():
            return
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        try:
            if path == "/api/config":
                self._json(
                    {
                        "csrf_token": APP.csrf_token,
                        "scan_roots": [str(item) for item in APP.scan_roots],
                        "authentication_enabled": APP.authentication_enabled,
                    }
                )
            elif path == "/api/plans":
                self._json({"plans": APP.plans.list()})
            elif path == "/api/trading/settings":
                self._json(APP.journal.get_settings())
            elif path == "/api/trading/levels":
                self._json({"levels": APP.journal.get_levels()})
            elif path == "/api/trading/daily-plans":
                self._json({"daily_plans": APP.journal.list_daily_plans()})
            elif path == "/api/trading/trades":
                self._json(APP.journal.list_trades())
            elif path == "/api/trading/trades.csv":
                self._download("trading-history.csv", APP.journal.export_trades_csv(), "text/csv")
            elif path == "/api/trading/cash-flows":
                self._json({"cash_flows": APP.journal.list_cash_flows()})
            elif path == "/api/market/news":
                query = parse_qs(parsed_url.query)
                limit = int(query.get("limit", ["500"])[0])
                self._json(APP.market_news_store.snapshot(limit=limit))
            elif path == "/api/market/calendar":
                query = parse_qs(parsed_url.query)
                limit = int(query.get("limit", ["1000"])[0])
                self._json(APP.economic_calendar_store.snapshot(limit=limit))
            elif path.startswith("/api/plans/"):
                plan_id = path.removeprefix("/api/plans/")
                plan = APP.plans.get(plan_id)
                self._json(plan) if plan else self._error("Không tìm thấy kế hoạch", HTTPStatus.NOT_FOUND)
            elif path.startswith("/api/"):
                self._error("Không tìm thấy API", HTTPStatus.NOT_FOUND)
            else:
                self._serve_static(path)
        except ValueError as error:
            self._error(str(error))
        except RuntimeError as error:
            self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_HEAD(self) -> None:
        if not self._require_auth():
            return
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
            self._security_headers()
            self.end_headers()
            return
        relative = "index.html" if path in ("", "/") else unquote(path.lstrip("/"))
        target = (WEB_DIR / relative).resolve()
        if (WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve()) or not target.is_file():
            target = WEB_DIR / "index.html"
        try:
            size = target.stat().st_size
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8" if content_type.startswith("text/") else content_type)
        self.send_header("Content-Length", str(size))
        self._security_headers()
        self.end_headers()

    def do_POST(self) -> None:
        if not self._require_auth():
            return
        path = urlparse(self.path).path
        try:
            if path == "/api/market/news/audio/transcript":
                if not self._require_csrf_token():
                    return
                if not YOUTUBE_SUMMARY_LOCK.acquire(blocking=False):
                    self._error("Một lượt nhận dạng audio đang chạy", HTTPStatus.CONFLICT)
                    return
                temporary_path: Path | None = None
                try:
                    temporary_path, filename, language = self._read_audio_upload()
                    self._json(APP.youtube_summary.transcribe_audio_file(temporary_path, language, filename))
                finally:
                    if temporary_path:
                        temporary_path.unlink(missing_ok=True)
                    YOUTUBE_SUMMARY_LOCK.release()
                return
            if not self._require_write_guard():
                return
            payload = self._read_json()
            if path == "/api/market/calendar/refresh":
                if not ECONOMIC_CALENDAR_LOCK.acquire(blocking=False):
                    self._error("Một lượt cập nhật lịch kinh tế đang chạy", HTTPStatus.CONFLICT)
                    return
                try:
                    result = APP.economic_calendar.fetch()
                    stored = APP.economic_calendar_store.upsert(result["events"])
                    replaced = (
                        APP.economic_calendar_store.remove_other_providers(result["provider"])
                        if result["ok"]
                        else 0
                    )
                    APP.economic_calendar_store.set_status(result)
                    removed = APP.economic_calendar_store.prune()
                    snapshot = APP.economic_calendar_store.snapshot()
                    snapshot["refresh"] = {
                        **stored,
                        "removed": removed,
                        "replaced_provider_events": replaced,
                    }
                    self._json(snapshot)
                finally:
                    ECONOMIC_CALENDAR_LOCK.release()
            elif path == "/api/market/news/translate":
                language = str(payload.get("language") or "")
                article_ids = payload.get("article_ids")
                if language != "vi":
                    raise ValueError("Ngôn ngữ dịch không được hỗ trợ")
                if not isinstance(article_ids, list) or not article_ids:
                    raise ValueError("article_ids phải là danh sách không rỗng")
                if len(article_ids) > 500 or any(not isinstance(item, str) for item in article_ids):
                    raise ValueError("Mỗi lượt chỉ được dịch tối đa 500 bản tin")
                article_ids = list(dict.fromkeys(article_ids))
                cached = APP.market_news_store.get_translations(article_ids, language)
                missing_ids = [item for item in article_ids if item not in cached]
                translated: dict[str, dict[str, str]] = {}
                if missing_ids:
                    if not NEWS_TRANSLATION_LOCK.acquire(blocking=False):
                        self._error("Một lượt dịch tin đang chạy", HTTPStatus.CONFLICT)
                        return
                    try:
                        articles = APP.market_news_store.get_articles(missing_ids)
                        for offset in range(0, len(articles), 20):
                            batch = APP.news_translation.translate_articles(
                                articles[offset : offset + 20], language
                            )
                            # Persist each successful batch immediately. If a later
                            # DeepSeek call fails, the completed work is still cached.
                            APP.market_news_store.save_translations(language, batch)
                            translated.update(batch)
                    finally:
                        NEWS_TRANSLATION_LOCK.release()
                self._json(
                    {
                        "language": language,
                        "translations": {**cached, **translated},
                        "cached": len(cached),
                        "translated": len(translated),
                        "configured": APP.news_translation.configured,
                        "provider": "deepseek",
                        "model": APP.news_translation.model,
                    }
                )
            elif path == "/api/market/news/youtube/transcript":
                url = str(payload.get("url") or "")
                if not url:
                    raise ValueError("Vui lòng nhập link YouTube")
                transcript = APP.youtube_summary.get_transcript(url)
                self._json(
                    {
                        **transcript,
                        "transcript_excerpt": transcript["transcript"][:5000],
                        "transcript": transcript["transcript"],
                    }
                )
            elif path == "/api/market/news/youtube/summary":
                url = str(payload.get("url") or "")
                if not url:
                    raise ValueError("Vui lòng nhập link YouTube")
                if not YOUTUBE_SUMMARY_LOCK.acquire(blocking=False):
                    self._error("Một lượt tóm tắt YouTube đang chạy", HTTPStatus.CONFLICT)
                    return
                try:
                    transcript = APP.youtube_summary.get_transcript(url)
                    cached = APP.market_news_store.get_youtube_summary(
                        transcript["video_id"],
                        transcript["transcript_hash"],
                        APP.youtube_summary.cache_key,
                    )
                    if cached:
                        cached["cached"] = True
                        cached["configured"] = APP.youtube_summary.configured
                        cached["provider"] = "deepseek"
                        cached["model"] = APP.youtube_summary.model
                        self._json(cached)
                        return
                    summary = APP.youtube_summary.summarize_transcript(transcript)
                    stored = APP.market_news_store.save_youtube_summary(
                        transcript, summary, APP.youtube_summary.cache_key
                    )
                    stored["cached"] = False
                    stored["configured"] = APP.youtube_summary.configured
                    stored["provider"] = "deepseek"
                    stored["model"] = APP.youtube_summary.model
                    self._json(stored)
                finally:
                    YOUTUBE_SUMMARY_LOCK.release()
            elif path == "/api/market/news/youtube/content":
                url = str(payload.get("url") or "")
                language = str(payload.get("language") or "auto")
                if not url:
                    raise ValueError("Vui lòng nhập link YouTube")
                if not YOUTUBE_SUMMARY_LOCK.acquire(blocking=False):
                    self._error("Một lượt lấy nội dung YouTube đang chạy", HTTPStatus.CONFLICT)
                    return
                try:
                    self._json(APP.youtube_summary.get_video_content(url, language))
                finally:
                    YOUTUBE_SUMMARY_LOCK.release()
            elif path == "/api/market/news/refresh":
                if not NEWS_REFRESH_LOCK.acquire(blocking=False):
                    self._error("Một lượt lấy tin đang chạy", HTTPStatus.CONFLICT)
                    return
                try:
                    result = APP.market_news.get_news(force_refresh=True)
                    stored = APP.market_news_store.upsert_articles(result["articles"])
                    APP.market_news_store.set_refresh_metadata(result["sources"], result["fetched_at"])
                    removed = APP.market_news_store.prune()
                    snapshot = APP.market_news_store.snapshot()
                    snapshot["refresh"] = {**stored, "removed": removed}
                    self._json(snapshot)
                finally:
                    NEWS_REFRESH_LOCK.release()
            elif path == "/api/system/quick":
                self._json(quick_check("/"))
            elif path == "/api/system/directories":
                requested = Path(str(payload.get("path", "")))
                if not SCAN_LOCK.acquire(blocking=False):
                    self._error("Một lượt phân tích dung lượng đang chạy", HTTPStatus.CONFLICT)
                    return
                try:
                    self._json(scan_directory(requested, APP.scan_roots))
                finally:
                    SCAN_LOCK.release()
            elif path == "/api/plans":
                self._json(APP.plans.create(payload), HTTPStatus.CREATED)
            elif path == "/api/trading/trades":
                self._json(APP.journal.create_trade(payload), HTTPStatus.CREATED)
            elif path == "/api/trading/trades/import-csv":
                self._json(APP.journal.import_trades_csv(str(payload.get("csv", ""))))
            elif path == "/api/trading/cash-flows":
                self._json(APP.journal.create_cash_flow(payload), HTTPStatus.CREATED)
            elif path.startswith("/api/plans/") and path.endswith("/duplicate"):
                plan_id = path.removeprefix("/api/plans/").removesuffix("/duplicate")
                plan = APP.plans.duplicate(plan_id)
                self._json(plan, HTTPStatus.CREATED) if plan else self._error("Không tìm thấy kế hoạch", HTTPStatus.NOT_FOUND)
            else:
                self._error("Không tìm thấy API", HTTPStatus.NOT_FOUND)
        except ValueError as error:
            self._error(str(error))
        except RuntimeError as error:
            self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_PUT(self) -> None:
        if not self._require_auth() or not self._require_write_guard():
            return
        path = urlparse(self.path).path
        if path.startswith("/api/market/news/") and path.endswith("/saved"):
            try:
                article_id = path.removeprefix("/api/market/news/").removesuffix("/saved")
                payload = self._read_json()
                if not isinstance(payload.get("saved"), bool):
                    raise ValueError("saved phải là boolean")
                article = APP.market_news_store.set_saved(article_id, payload["saved"])
                self._json(article) if article else self._error("Không tìm thấy bản tin", HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error))
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path == "/api/trading/settings":
            try:
                self._json(APP.journal.update_settings(self._read_json()))
            except ValueError as error:
                self._error(str(error))
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path == "/api/trading/levels":
            try:
                payload = self._read_json()
                self._json({"levels": APP.journal.update_levels(payload.get("levels"))})
            except ValueError as error:
                self._error(str(error))
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path == "/api/trading/daily-plans":
            try:
                self._json(APP.journal.set_daily_plan(self._read_json()))
            except ValueError as error:
                self._error(str(error))
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path.startswith("/api/trading/trades/"):
            try:
                trade_id = path.removeprefix("/api/trading/trades/")
                trade = APP.journal.update_trade(trade_id, self._read_json())
                self._json(trade) if trade else self._error("Không tìm thấy lệnh", HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error))
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path.startswith("/api/trading/cash-flows/"):
            try:
                cash_flow_id = path.removeprefix("/api/trading/cash-flows/")
                item = APP.journal.update_cash_flow(cash_flow_id, self._read_json())
                self._json(item) if item else self._error("Không tìm thấy giao dịch nạp/rút", HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error))
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if not path.startswith("/api/plans/"):
            self._error("Không tìm thấy API", HTTPStatus.NOT_FOUND)
            return
        try:
            plan_id = path.removeprefix("/api/plans/")
            plan = APP.plans.update(plan_id, self._read_json())
            self._json(plan) if plan else self._error("Không tìm thấy kế hoạch", HTTPStatus.NOT_FOUND)
        except ValueError as error:
            self._error(str(error))
        except RuntimeError as error:
            self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self) -> None:
        if not self._require_auth():
            return
        if self.headers.get("X-Dashboard-Token") != APP.csrf_token:
            self._error("Yêu cầu không hợp lệ", HTTPStatus.FORBIDDEN)
            return
        path = urlparse(self.path).path
        if path == "/api/trading/trades":
            try:
                self._json({"deleted": APP.journal.delete_all_trades()})
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path.startswith("/api/trading/trades/"):
            try:
                deleted = APP.journal.delete_trade(path.removeprefix("/api/trading/trades/"))
                self._json({"deleted": True}) if deleted else self._error("Không tìm thấy lệnh", HTTPStatus.NOT_FOUND)
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path.startswith("/api/trading/cash-flows/"):
            try:
                deleted = APP.journal.delete_cash_flow(path.removeprefix("/api/trading/cash-flows/"))
                self._json({"deleted": True}) if deleted else self._error("Không tìm thấy giao dịch nạp/rút", HTTPStatus.NOT_FOUND)
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path.startswith("/api/trading/daily-plans/"):
            try:
                deleted = APP.journal.delete_daily_plan(path.removeprefix("/api/trading/daily-plans/"))
                self._json({"deleted": True}) if deleted else self._error("Không tìm thấy kế hoạch ngày", HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error))
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if not path.startswith("/api/plans/"):
            self._error("Không tìm thấy API", HTTPStatus.NOT_FOUND)
            return
        try:
            deleted = APP.plans.delete(path.removeprefix("/api/plans/"))
            self._json({"deleted": True}) if deleted else self._error("Không tìm thấy kế hoạch", HTTPStatus.NOT_FOUND)
        except RuntimeError as error:
            self._error(str(error), HTTPStatus.INTERNAL_SERVER_ERROR)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Web dashboard quản lý VPS và trading plan")
    parser.add_argument("--host", default=os.environ.get("DASHBOARD_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("DASHBOARD_PORT", "8080")))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if ":" in APP.username:
        raise SystemExit("DASHBOARD_USERNAME không được chứa dấu hai chấm.")
    if args.host not in {"127.0.0.1", "localhost", "::1"} and not APP.authentication_enabled:
        raise SystemExit(
            "Từ chối mở dashboard ra mạng khi chưa cấu hình DASHBOARD_USERNAME và DASHBOARD_PASSWORD."
        )
    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"Dashboard đang chạy tại http://{args.host}:{args.port}")
    print("Nhấn Ctrl+C để dừng.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

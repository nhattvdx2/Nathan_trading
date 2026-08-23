"""Provider tin tức — chuyển từ market_news.py cũ.

Nguồn RSS chạy không cần khoá; Alpha Vantage cần ALPHA_VANTAGE_API_KEY. Thiếu
khoá thì nguồn đó tự tắt, không ném lỗi lúc khởi động. Một nguồn hỏng bị bỏ
qua, không làm hỏng cả lần làm mới — chỉ khi MỌI nguồn hỏng mới báo lỗi.
"""

from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"
USER_AGENT = "meridian-journal/1.0 (+https://github.com/nhatdx)"

RSS_FEEDS = {
    "fed": {"name": "Federal Reserve", "url": "https://www.federalreserve.gov/feeds/press_all.xml"},
    "sec": {"name": "Securities and Exchange Commission", "url": "https://www.sec.gov/news/pressreleases.rss"},
    "bls": {"name": "Bureau of Labor Statistics", "url": "https://www.bls.gov/feed/bls_latest.rss"},
    "ecb": {"name": "European Central Bank", "url": "https://www.ecb.europa.eu/rss/press.html"},
}

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")
_ATOM = "{http://www.w3.org/2005/Atom}"


def _clean_text(value: Any, limit: int = 900) -> str:
    text = html.unescape(_TAG_RE.sub(" ", str(value or "")))
    return _SPACE_RE.sub(" ", text).strip()[:limit]


def _parse_datetime(value: str) -> datetime:
    raw = (value or "").strip()
    if not raw:
        return datetime.now(timezone.utc)
    try:
        parsed = parsedate_to_datetime(raw)
        return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).astimezone(timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def _article_id(source_key: str, url: str, title: str) -> str:
    digest = hashlib.sha256(f"{source_key}|{url}|{title}".encode("utf-8")).hexdigest()[:24]
    return f"n_{digest}"


def _http_get(url: str, timeout: float) -> bytes:
    request = Request(
        url,
        headers={
            "Accept": "application/json, application/rss+xml, application/xml, text/xml",
            "User-Agent": USER_AGENT,
        },
    )
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def parse_rss(payload: bytes, source_key: str, source_name: str, limit: int = 20) -> list[dict[str, Any]]:
    root = ET.fromstring(payload)
    entries = root.findall(".//item") or root.findall(f".//{_ATOM}entry")
    articles = []
    for entry in entries[:limit]:
        def value(*names: str) -> str:
            for name in names:
                node = entry.find(name)
                if node is not None and node.text:
                    return node.text
            return ""

        title = _clean_text(value("title", f"{_ATOM}title"), 400)
        summary = _clean_text(value("description", "summary", f"{_ATOM}summary"))
        link = value("link")
        if not link:
            atom_link = entry.find(f"{_ATOM}link")
            link = atom_link.attrib.get("href", "") if atom_link is not None else ""
        published = _parse_datetime(value("pubDate", "date", f"{_ATOM}published", f"{_ATOM}updated"))
        if not title or not link:
            continue
        articles.append(
            {
                "id": _article_id(source_key, link, title),
                "source": source_name,
                "source_lang": "en",
                "title": title,
                "summary": summary or f"Official statement from {source_name}.",
                "url": link,
                "published_at": published.isoformat().replace("+00:00", "Z"),
                "sentiment": None,
            }
        )
    return articles


def parse_alpha_vantage(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("Error Message") or payload.get("Note") or payload.get("Information"):
        raise RuntimeError(str(payload.get("Error Message") or payload.get("Note") or payload.get("Information")))
    articles = []
    for item in payload.get("feed", []):
        title = _clean_text(item.get("title"), 400)
        url = str(item.get("url") or "")
        if not title or not url:
            continue
        published = _parse_datetime(str(item.get("time_published") or ""))
        score = float(item.get("overall_sentiment_score") or 0)
        sentiment = "positive" if score >= 0.15 else "negative" if score <= -0.15 else "neutral"
        articles.append(
            {
                "id": _article_id("alpha_vantage", url, title),
                "source": _clean_text(item.get("source"), 100) or "Alpha Vantage",
                "source_lang": "en",
                "title": title,
                "summary": _clean_text(item.get("summary")) or "No summary available.",
                "url": url,
                "published_at": published.isoformat().replace("+00:00", "Z"),
                "sentiment": sentiment,
            }
        )
    return articles


class NewsProvider:
    def __init__(self, *, alpha_vantage_api_key: str = "", timeout: float = 15.0) -> None:
        self.api_key = alpha_vantage_api_key
        self.timeout = timeout

    def _fetch_rss(self, source_key: str, source: dict[str, str]) -> list[dict[str, Any]]:
        payload = _http_get(source["url"], self.timeout)
        return parse_rss(payload, source_key, source["name"])

    def _fetch_alpha_vantage(self) -> list[dict[str, Any]]:
        if not self.api_key:
            return []
        query = urlencode({
            "function": "NEWS_SENTIMENT",
            "topics": "financial_markets,economy_macro",
            "apikey": self.api_key,
        })
        payload = _http_get(f"{ALPHA_VANTAGE_URL}?{query}", self.timeout)
        import json

        return parse_alpha_vantage(json.loads(payload))

    def fetch(self) -> tuple[list[dict[str, Any]], bool]:
        """Trả (articles, any_source_ok). Mỗi nguồn hỏng bị bỏ qua độc lập."""
        tasks: dict[str, Any] = {}
        if self.api_key:
            tasks["alpha_vantage"] = self._fetch_alpha_vantage
        for key, source in RSS_FEEDS.items():
            tasks[key] = lambda s=source, k=key: self._fetch_rss(k, s)

        articles: list[dict[str, Any]] = []
        any_ok = False
        with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
            futures = {executor.submit(fn): key for key, fn in tasks.items()}
            for future in as_completed(futures):
                try:
                    result = future.result()
                    articles.extend(result)
                    any_ok = True
                except (URLError, TimeoutError, OSError, ET.ParseError, RuntimeError, ValueError):
                    continue
        return articles, any_ok

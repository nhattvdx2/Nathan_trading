from __future__ import annotations

import hashlib
import html
import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"
RSS_FEEDS = {
    "fed": {
        "name": "Federal Reserve",
        "logo": "FED",
        "url": "https://www.federalreserve.gov/feeds/press_all.xml",
    },
    "sec": {
        "name": "Securities and Exchange Commission",
        "logo": "SEC",
        "url": "https://www.sec.gov/news/pressreleases.rss",
    },
    "bls": {
        "name": "Bureau of Labor Statistics",
        "logo": "BLS",
        "url": "https://www.bls.gov/feed/bls_latest.rss",
    },
    "ecb": {
        "name": "European Central Bank",
        "logo": "ECB",
        "url": "https://www.ecb.europa.eu/rss/press.html",
    },
}

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")
_ASSET_RULES = {
    "XAUUSD": ("gold", "xau", "bullion"),
    "BTC": ("bitcoin", "btc", "crypto"),
    "ETH": ("ethereum", "ether", "eth"),
    "EURUSD": ("euro", "eurusd", "ecb"),
    "USD": ("dollar", "usd", "federal reserve", "inflation", "interest rate"),
    "OIL": ("oil", "crude", "petroleum", "opec"),
    "NASDAQ": ("nasdaq", "technology stocks", "tech stocks"),
    "SP500": ("s&p 500", "s&p500", "us stocks", "equities"),
}


def _clean_text(value: Any, limit: int = 900) -> str:
    text = html.unescape(_TAG_RE.sub(" ", str(value or "")))
    return _SPACE_RE.sub(" ", text).strip()[:limit]


def _parse_datetime(value: str) -> datetime:
    raw = (value or "").strip()
    if not raw:
        return datetime.now(timezone.utc)
    for format_string in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(raw, format_string).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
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


def _age_label(published: datetime) -> str:
    seconds = max(0, int((datetime.now(timezone.utc) - published).total_seconds()))
    if seconds < 60:
        return "Vừa xong"
    if seconds < 3600:
        return f"{seconds // 60} phút trước"
    if seconds < 86400:
        return f"{seconds // 3600} giờ trước"
    return f"{seconds // 86400} ngày trước"


def _article_id(source_key: str, url: str, title: str) -> str:
    digest = hashlib.sha256(f"{source_key}|{url}|{title}".encode("utf-8")).hexdigest()[:18]
    return f"{source_key}-{digest}"


def _assets_for(text: str) -> list[str]:
    haystack = text.lower()
    return [asset for asset, needles in _ASSET_RULES.items() if any(needle in haystack for needle in needles)]


def _market_for(assets: list[str], text: str) -> str:
    if any(asset in {"BTC", "ETH"} for asset in assets):
        return "crypto"
    if any(asset in {"XAUUSD", "OIL"} for asset in assets):
        return "commodity"
    if any(asset in {"NASDAQ", "SP500"} for asset in assets):
        return "stock"
    if any(asset in {"USD", "EURUSD"} for asset in assets):
        return "forex"
    lowered = text.lower()
    return "stock" if any(word in lowered for word in ("company", "securities", "investor")) else "forex"


def _rss_impact(source_key: str, text: str) -> int:
    lowered = text.lower()
    high_terms = ("interest rate", "monetary policy", "fomc", "inflation", "employment situation", "cpi", "emergency")
    medium_terms = ("enforcement", "rule", "regulation", "economic", "labor", "market")
    if any(term in lowered for term in high_terms):
        return 9 if source_key in {"fed", "bls", "ecb"} else 8
    if any(term in lowered for term in medium_terms):
        return 7
    return 5 if source_key in {"fed", "ecb"} else 4


def _http_get(url: str, user_agent: str, timeout: float) -> bytes:
    request = Request(url, headers={"Accept": "application/json, application/rss+xml, application/xml, text/xml", "User-Agent": user_agent})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def parse_rss(payload: bytes, source_key: str, source: dict[str, str], limit: int = 20) -> list[dict[str, Any]]:
    root = ET.fromstring(payload)
    entries = root.findall(".//item")
    if not entries:
        entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")
    articles = []
    for entry in entries[:limit]:
        def value(*names: str) -> str:
            for name in names:
                node = entry.find(name)
                if node is not None and node.text:
                    return node.text
            return ""

        title = _clean_text(value("title", "{http://www.w3.org/2005/Atom}title"), 400)
        summary = _clean_text(value("description", "summary", "{http://www.w3.org/2005/Atom}summary", "{http://purl.org/rss/1.0/modules/content/}encoded"))
        link = value("link")
        if not link:
            atom_link = entry.find("{http://www.w3.org/2005/Atom}link")
            link = atom_link.attrib.get("href", "") if atom_link is not None else ""
        published = _parse_datetime(value("pubDate", "date", "{http://www.w3.org/2005/Atom}published", "{http://www.w3.org/2005/Atom}updated", "{http://purl.org/dc/elements/1.1/}date"))
        if not title:
            continue
        combined = f"{title} {summary}"
        assets = _assets_for(combined)
        articles.append({
            "id": _article_id(source_key, link, title),
            "source": source["name"],
            "source_key": source_key,
            "logo": source["logo"],
            "official": True,
            "url": link,
            "published_at": published.isoformat(),
            "timestamp": int(published.timestamp()),
            "age": _age_label(published),
            "market": _market_for(assets, combined),
            "title": title,
            "summary": summary or "Thông báo chính thức từ " + source["name"],
            "assets": assets,
            "sentiment": "neutral",
            "sentiment_score": 0.0,
            "impact": _rss_impact(source_key, combined),
            "topics": [],
            "watchlist": bool(assets),
        })
    return articles


def parse_alpha_vantage(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("Error Message"):
        raise RuntimeError(str(payload["Error Message"]))
    if payload.get("Note") or payload.get("Information"):
        raise RuntimeError(str(payload.get("Note") or payload.get("Information")))
    articles = []
    for item in payload.get("feed", []):
        title = _clean_text(item.get("title"), 400)
        url = str(item.get("url") or "")
        published = _parse_datetime(str(item.get("time_published") or ""))
        ticker_rows = item.get("ticker_sentiment") or []
        assets = []
        relevance_scores = []
        for row in ticker_rows:
            ticker = str(row.get("ticker") or "").upper()
            ticker = ticker.removeprefix("CRYPTO:").removeprefix("FOREX:")
            aliases = {"GOLD": "XAUUSD", "XAU": "XAUUSD", "WTI": "OIL", "SPY": "SP500", "QQQ": "NASDAQ"}
            ticker = aliases.get(ticker, ticker)
            if ticker and ticker not in assets:
                assets.append(ticker)
            try:
                relevance_scores.append(float(row.get("relevance_score", 0)))
            except (TypeError, ValueError):
                pass
        score = float(item.get("overall_sentiment_score") or 0)
        sentiment = "positive" if score >= 0.15 else "negative" if score <= -0.15 else "neutral"
        relevance = max(relevance_scores, default=0.35)
        impact = max(3, min(9, round(4 + relevance * 4 + min(abs(score), 0.5) * 2)))
        topics = [str(row.get("topic")) for row in item.get("topics") or [] if row.get("topic")]
        combined = f"{title} {item.get('summary', '')} {' '.join(assets)}"
        market = _market_for(assets, combined)
        articles.append({
            "id": _article_id("alpha_vantage", url, title),
            "source": _clean_text(item.get("source"), 100) or "Alpha Vantage",
            "source_key": "alpha_vantage",
            "logo": "AV",
            "official": False,
            "url": url,
            "published_at": published.isoformat(),
            "timestamp": int(published.timestamp()),
            "age": _age_label(published),
            "market": market,
            "title": title,
            "summary": _clean_text(item.get("summary")) or "Không có mô tả.",
            "assets": assets[:8],
            "sentiment": sentiment,
            "sentiment_score": score,
            "impact": impact,
            "topics": topics,
            "watchlist": bool(set(assets) & {"XAUUSD", "BTC", "ETH", "EURUSD", "USD", "NASDAQ", "SP500", "OIL"}),
        })
    return articles


class MarketNewsService:
    def __init__(self, cache_seconds: int = 300, timeout: float = 8.0) -> None:
        self.cache_seconds = cache_seconds
        self.timeout = timeout
        self.api_key = os.environ.get("ALPHA_VANTAGE_API_KEY", "").strip()
        self.user_agent = os.environ.get(
            "MARKET_NEWS_USER_AGENT",
            "auto-trade-dashboard/1.0 nhattvdx2@users.noreply.github.com",
        )
        self._cache: dict[str, Any] | None = None
        self._cached_at = 0.0
        self._lock = threading.Lock()

    def _fetch_rss(self, source_key: str, source: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        try:
            payload = _http_get(source["url"], self.user_agent, self.timeout)
            articles = parse_rss(payload, source_key, source)
            return articles, {"configured": True, "ok": True, "count": len(articles), "error": ""}
        except Exception as error:
            return [], {"configured": True, "ok": False, "count": 0, "error": str(error)[:240]}

    def _fetch_alpha_vantage(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if not self.api_key:
            return [], {"configured": False, "ok": False, "count": 0, "error": "Chưa cấu hình ALPHA_VANTAGE_API_KEY"}
        parameters = urlencode({"function": "NEWS_SENTIMENT", "sort": "LATEST", "limit": "50", "apikey": self.api_key})
        try:
            payload = json.loads(_http_get(f"{ALPHA_VANTAGE_URL}?{parameters}", self.user_agent, self.timeout))
            articles = parse_alpha_vantage(payload)
            return articles, {"configured": True, "ok": True, "count": len(articles), "error": ""}
        except Exception as error:
            return [], {"configured": True, "ok": False, "count": 0, "error": str(error)[:240]}

    def get_news(self, force_refresh: bool = False) -> dict[str, Any]:
        with self._lock:
            now = time.monotonic()
            if self._cache is not None and not force_refresh and now - self._cached_at < self.cache_seconds:
                return {**self._cache, "cached": True}

            tasks = {}
            with ThreadPoolExecutor(max_workers=5) as executor:
                tasks[executor.submit(self._fetch_alpha_vantage)] = "alpha_vantage"
                for source_key, source in RSS_FEEDS.items():
                    tasks[executor.submit(self._fetch_rss, source_key, source)] = source_key
                articles: list[dict[str, Any]] = []
                statuses: dict[str, Any] = {}
                for future in as_completed(tasks):
                    source_key = tasks[future]
                    source_articles, status = future.result()
                    articles.extend(source_articles)
                    statuses[source_key] = status

            unique: dict[str, dict[str, Any]] = {}
            for article in articles:
                key = article["url"] or article["title"].lower()
                if key not in unique or article["timestamp"] > unique[key]["timestamp"]:
                    unique[key] = article
            normalized = sorted(unique.values(), key=lambda item: item["timestamp"], reverse=True)
            result = {
                "articles": normalized,
                "sources": statuses,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "cached": False,
            }
            self._cache = result
            self._cached_at = now
            return result

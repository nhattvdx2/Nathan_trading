from __future__ import annotations

import hashlib
import html
import os
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


INVESTING_CALENDAR_URL = "https://www.investing.com/economic-calendar"
_SPACE_RE = re.compile(r"\s+")


def _clean(value: str) -> str:
    return _SPACE_RE.sub(" ", html.unescape(value or "")).strip()


class _InvestingCalendarParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.events: list[dict[str, Any]] = []
        self.row: dict[str, Any] | None = None
        self.cell_classes: set[str] = set()
        self.cell_text: list[str] = []
        self.link = ""
        self.country = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        classes = set(values.get("class", "").split())
        if tag == "tr" and (
            values.get("id", "").startswith("eventRowId_") or "js-event-item" in classes
        ):
            self.row = {
                "source_id": values.get("id", ""),
                "source_datetime": values.get("data-event-datetime", ""),
                "cells": {},
                "importance": 0,
            }
            self.link = ""
            self.country = ""
        elif self.row is not None and tag == "td":
            self.cell_classes = classes
            self.cell_text = []
        elif self.row is not None and tag == "a" and "event" in self.cell_classes:
            self.link = values.get("href", "")
        elif self.row is not None and tag == "span" and "flagCur" in self.cell_classes:
            self.country = values.get("title", self.country)
        elif self.row is not None and tag == "i" and "sentiment" in self.cell_classes:
            if any("FullBullishIcon" in item for item in classes):
                self.row["importance"] += 1

    def handle_data(self, data: str) -> None:
        if self.row is not None and self.cell_classes:
            self.cell_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.row is None:
            return
        if tag == "td" and self.cell_classes:
            text = _clean(" ".join(self.cell_text))
            for key in ("time", "flagCur", "event", "act", "fore", "prev"):
                if key in self.cell_classes:
                    self.row["cells"][key] = text
            self.cell_classes = set()
            self.cell_text = []
        elif tag == "tr":
            cells = self.row["cells"]
            name = cells.get("event", "")
            if name:
                self.events.append(
                    {
                        **self.row,
                        "name": name,
                        "time": cells.get("time", ""),
                        "currency": cells.get("flagCur", ""),
                        "country": _clean(self.country),
                        "actual": cells.get("act", "") or "—",
                        "forecast": cells.get("fore", "") or "—",
                        "previous": cells.get("prev", "") or "—",
                        "url": self.link,
                    }
                )
            self.row = None
            self.cell_classes = set()


def parse_investing_calendar(payload: bytes, source_url: str = INVESTING_CALENDAR_URL) -> list[dict[str, Any]]:
    parser = _InvestingCalendarParser()
    parser.feed(payload.decode("utf-8", errors="replace"))
    events: list[dict[str, Any]] = []
    for raw in parser.events:
        source_datetime = raw.get("source_datetime", "")
        timestamp = 0
        if source_datetime:
            for pattern in ("%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
                try:
                    timestamp = int(
                        datetime.strptime(source_datetime, pattern)
                        .replace(tzinfo=timezone.utc)
                        .timestamp()
                    )
                    break
                except ValueError:
                    pass
        identity = raw.get("source_id") or f"{source_datetime}|{raw['name']}|{raw['country']}"
        event_id = "investing-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
        link = str(raw.get("url") or "")
        if link.startswith("/"):
            link = "https://www.investing.com" + link
        events.append(
            {
                "id": event_id,
                "provider": "investing",
                "source_url": link or source_url,
                "event_at": source_datetime,
                "timestamp": timestamp,
                "time": raw.get("time") or "—",
                "country": raw.get("country") or "—",
                "currency": raw.get("currency") or "—",
                "name": raw["name"],
                "importance": max(1, min(3, int(raw.get("importance") or 1))),
                "actual": raw["actual"],
                "forecast": raw["forecast"],
                "previous": raw["previous"],
            }
        )
    return events


class InvestingCalendarProvider:
    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout
        self.url = os.environ.get("INVESTING_CALENDAR_URL", INVESTING_CALENDAR_URL).strip()
        self.user_agent = os.environ.get(
            "MARKET_NEWS_USER_AGENT",
            "get-data-trading/1.0 nhattvdx2@users.noreply.github.com",
        )

    def fetch(self) -> dict[str, Any]:
        request = Request(
            self.url,
            headers={
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-US,en;q=0.9",
                "User-Agent": self.user_agent,
            },
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = response.read()
            events = parse_investing_calendar(payload, self.url)
            if not events:
                raise RuntimeError(
                    "Investing.com không cung cấp sự kiện trong HTML công khai "
                    "(có thể yêu cầu JavaScript hoặc Cloudflare)"
                )
            return {"ok": True, "events": events, "error": "", "fetched_at": int(time.time())}
        except HTTPError as error:
            message = (
                "Investing.com từ chối truy cập tự động (HTTP 403)"
                if error.code == 403
                else f"Investing.com trả về HTTP {error.code}"
            )
        except (URLError, TimeoutError, OSError) as error:
            message = f"Không thể kết nối Investing.com: {error}"
        except RuntimeError as error:
            message = str(error)
        return {"ok": False, "events": [], "error": message, "fetched_at": int(time.time())}

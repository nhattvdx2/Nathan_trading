from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


TAPCHI_CALENDAR_PAGE_URL = "https://tapchiphowall.com/economic-calendar"
TAPCHI_CALENDAR_API_URL = (
    "https://tapchiphowall.com/api/market-calendar/economic-calendar-week"
)
_IMPORTANCE = {"low": 1, "moderate": 2, "medium": 2, "high": 3}


def _display_value(value: Any) -> str:
    return "—" if value is None or value == "" else str(value)


def parse_tapchiphowall_calendar(payload: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for date_group in payload.get("dates") or []:
        try:
            local_date = datetime.strptime(str(date_group.get("date") or ""), "%A, %B %d, %Y")
            date_key = local_date.strftime("%Y-%m-%d")
        except ValueError:
            date_key = ""
        for raw in date_group.get("events") or []:
            event_id = str(raw.get("id") or "").strip()
            name = str(raw.get("event") or "").strip()
            if not event_id or not name:
                continue
            raw_datetime = str(raw.get("datetime") or "")
            timestamp = 0
            try:
                timestamp = int(
                    datetime.fromisoformat(raw_datetime.replace("Z", "+00:00"))
                    .astimezone(timezone.utc)
                    .timestamp()
                )
            except ValueError:
                pass
            time_label = str(raw.get("time") or "—")
            events.append(
                {
                    "id": f"tapchiphowall-{event_id}",
                    "provider": "tapchiphowall",
                    "source_url": TAPCHI_CALENDAR_PAGE_URL,
                    "event_at": f"{date_key} {time_label}:00" if date_key else raw_datetime,
                    "timestamp": timestamp,
                    "time": time_label,
                    "country": str(raw.get("country") or "—"),
                    "currency": str(raw.get("currency") or "—"),
                    "name": name,
                    "importance": _IMPORTANCE.get(str(raw.get("importance") or "").lower(), 1),
                    "actual": _display_value(raw.get("actual")),
                    "forecast": _display_value(raw.get("forecast")),
                    "previous": _display_value(raw.get("previous")),
                }
            )
    return events


class TapChiPhoWallCalendarProvider:
    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout
        self.api_url = os.environ.get(
            "ECONOMIC_CALENDAR_API_URL", TAPCHI_CALENDAR_API_URL
        ).strip()
        self.source_url = os.environ.get(
            "ECONOMIC_CALENDAR_SOURCE_URL", TAPCHI_CALENDAR_PAGE_URL
        ).strip()
        try:
            self.timezone_offset = int(os.environ.get("ECONOMIC_CALENDAR_TIMEZONE_OFFSET", "7"))
        except ValueError:
            self.timezone_offset = 7
        self.timezone_offset = max(-12, min(self.timezone_offset, 14))
        self.user_agent = os.environ.get(
            "MARKET_NEWS_USER_AGENT",
            "auto-trade-dashboard/1.0 nhattvdx2@users.noreply.github.com",
        )

    def fetch(self) -> dict[str, Any]:
        request_url = f"{self.api_url}?{urlencode({'tz': self.timezone_offset})}"
        request = Request(
            request_url,
            headers={
                "Accept": "application/json",
                "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
                "User-Agent": self.user_agent,
            },
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
            events = parse_tapchiphowall_calendar(payload)
            if not events:
                raise RuntimeError("API không trả về sự kiện kinh tế")
            return {
                "ok": True,
                "events": events,
                "error": "",
                "fetched_at": int(time.time()),
                "provider": "tapchiphowall",
                "source_url": self.source_url,
            }
        except HTTPError as error:
            message = f"Tạp Chí Phố Wall trả về HTTP {error.code}"
        except (URLError, TimeoutError, OSError) as error:
            message = f"Không thể kết nối Tạp Chí Phố Wall: {error}"
        except json.JSONDecodeError:
            message = "API Tạp Chí Phố Wall trả về dữ liệu không phải JSON"
        except RuntimeError as error:
            message = str(error)
        return {
            "ok": False,
            "events": [],
            "error": message,
            "fetched_at": int(time.time()),
            "provider": "tapchiphowall",
            "source_url": self.source_url,
        }

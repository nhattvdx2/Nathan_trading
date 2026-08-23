"""Provider lịch kinh tế — chuyển từ economic_calendar.py cũ.

Nguồn tapchiphowall trả tên sự kiện bằng tiếng Việt (khác tin tức, vốn tiếng
Anh) — xem ghi chú hướng dịch ở app/services/market_service.py.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

TAPCHI_CALENDAR_API_URL = "https://tapchiphowall.com/api/market-calendar/economic-calendar-week"
USER_AGENT = "meridian-journal/1.0 (+https://github.com/nhatdx)"
_IMPORTANCE = {"low": 1, "moderate": 2, "medium": 2, "high": 3}


def parse_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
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
            occurs_at = ""
            raw_datetime = str(raw.get("datetime") or "")
            try:
                occurs_at = (
                    datetime.fromisoformat(raw_datetime.replace("Z", "+00:00"))
                    .astimezone(timezone.utc)
                    .isoformat()
                    .replace("+00:00", "Z")
                )
            except ValueError:
                if date_key:
                    occurs_at = f"{date_key}T00:00:00Z"
            if not occurs_at:
                continue
            events.append(
                {
                    "id": f"tapchiphowall-{event_id}",
                    "source_key": f"tapchiphowall-{event_id}",
                    "occurs_at": occurs_at,
                    "country": str(raw.get("country") or "—"),
                    "rating": _IMPORTANCE.get(str(raw.get("importance") or "").lower(), 1),
                    "title": name,
                    "note": "",
                    "actual": raw.get("actual"),
                    "forecast": raw.get("forecast"),
                    "previous": raw.get("previous"),
                }
            )
    return events


class CalendarProvider:
    def __init__(self, *, api_url: str = TAPCHI_CALENDAR_API_URL, timeout: float = 15.0) -> None:
        self.api_url = api_url
        self.timeout = timeout

    def fetch(self) -> list[dict[str, Any]]:
        query = urlencode({"tz": 7})
        request = Request(
            f"{self.api_url}?{query}",
            headers={
                "Accept": "application/json",
                "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
                "User-Agent": USER_AGENT,
            },
        )
        with urlopen(request, timeout=self.timeout) as response:
            payload = json.loads(response.read())
        events = parse_events(payload)
        if not events:
            raise RuntimeError("calendar API returned no events")
        return events

import tempfile
import unittest
from pathlib import Path

from economic_calendar import parse_investing_calendar
from economic_calendar_store import EconomicCalendarStore


HTML = b"""
<table>
  <tr id="eventRowId_123" class="js-event-item" data-event-datetime="2026/06/22 19:30:00">
    <td class="time">19:30</td>
    <td class="flagCur"><span title="United States"></span> USD</td>
    <td class="sentiment"><i class="grayFullBullishIcon"></i><i class="grayFullBullishIcon"></i><i class="grayFullBullishIcon"></i></td>
    <td class="event"><a href="/economic-calendar/core-pce-price-index-905">Core PCE Price Index</a></td>
    <td class="bold act">2.7%</td><td class="fore">2.6%</td><td class="prev">2.8%</td>
  </tr>
</table>
"""


class EconomicCalendarTests(unittest.TestCase):
    def test_parser_normalizes_public_calendar_row(self):
        event = parse_investing_calendar(HTML)[0]
        self.assertEqual("investing-", event["id"][:10])
        self.assertEqual("United States", event["country"])
        self.assertEqual("USD", event["currency"])
        self.assertEqual("Core PCE Price Index", event["name"])
        self.assertEqual(3, event["importance"])
        self.assertEqual("2.7%", event["actual"])
        self.assertTrue(event["source_url"].startswith("https://www.investing.com/"))

    def test_store_persists_events_and_keeps_cache_after_failed_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            store = EconomicCalendarStore(Path(directory) / "calendar.sqlite3")
            events = parse_investing_calendar(HTML)
            self.assertEqual({"inserted": 1, "updated": 0}, store.upsert(events))
            store.set_status({"ok": True, "error": "", "fetched_at": 100})
            store.set_status({"ok": False, "error": "HTTP 403", "fetched_at": 200})
            snapshot = store.snapshot()
            self.assertEqual(1, len(snapshot["events"]))
            self.assertFalse(snapshot["status"]["ok"])
            self.assertEqual("HTTP 403", snapshot["status"]["error"])
            self.assertEqual(100, snapshot["status"]["last_success_at"])


if __name__ == "__main__":
    unittest.main()

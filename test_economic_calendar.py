import tempfile
import unittest
from pathlib import Path

from economic_calendar import parse_tapchiphowall_calendar
from economic_calendar_store import EconomicCalendarStore


PAYLOAD = {
    "dates": [
        {
            "date": "Monday, June 22, 2026",
            "timestamp": 1782115200,
            "events": [
                {
                    "id": "inv_551029",
                    "time": "08:00",
                    "datetime": "2026-06-22T01:00:00.000Z",
                    "country": "China",
                    "currency": "CNY",
                    "importance": "moderate",
                    "event": "PBoC Loan Prime Rate",
                    "actual": "3.00%",
                    "forecast": "3.00%",
                    "previous": "3.00%",
                }
            ],
        }
    ]
}


class EconomicCalendarTests(unittest.TestCase):
    def test_parser_normalizes_tapchiphowall_response(self):
        event = parse_tapchiphowall_calendar(PAYLOAD)[0]
        self.assertEqual("tapchiphowall-inv_551029", event["id"])
        self.assertEqual("China", event["country"])
        self.assertEqual("CNY", event["currency"])
        self.assertEqual("PBoC Loan Prime Rate", event["name"])
        self.assertEqual(2, event["importance"])
        self.assertEqual("3.00%", event["actual"])
        self.assertEqual("2026-06-22 08:00:00", event["event_at"])

    def test_store_persists_events_and_keeps_cache_after_failed_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            store = EconomicCalendarStore(Path(directory) / "calendar.sqlite3")
            events = parse_tapchiphowall_calendar(PAYLOAD)
            old_event = {**events[0], "id": "old-provider-event", "provider": "investing"}
            store.upsert([old_event])
            self.assertEqual({"inserted": 1, "updated": 0}, store.upsert(events))
            self.assertEqual(1, store.remove_other_providers("tapchiphowall"))
            store.set_status(
                {
                    "ok": True,
                    "error": "",
                    "fetched_at": 100,
                    "provider": "tapchiphowall",
                    "source_url": "https://tapchiphowall.com/economic-calendar",
                }
            )
            store.set_status(
                {
                    "ok": False,
                    "error": "HTTP 503",
                    "fetched_at": 200,
                    "provider": "tapchiphowall",
                    "source_url": "https://tapchiphowall.com/economic-calendar",
                }
            )
            snapshot = store.snapshot()
            self.assertEqual(1, len(snapshot["events"]))
            self.assertEqual("tapchiphowall", snapshot["provider"])
            self.assertFalse(snapshot["status"]["ok"])
            self.assertEqual("HTTP 503", snapshot["status"]["error"])
            self.assertEqual(100, snapshot["status"]["last_success_at"])


if __name__ == "__main__":
    unittest.main()

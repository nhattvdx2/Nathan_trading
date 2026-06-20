import json
import tempfile
import unittest
from pathlib import Path

from trading_plan_store import TradingPlanStore, normalize_plan


def plan_payload(title: str = "London breakout") -> dict:
    return {
        "title": title,
        "direction": "buy",
        "status": "waiting",
        "trend": "bullish",
        "analysis_timeframe": "4H",
        "entry_timeframe": "15M",
        "scenarios": [
            {
                "name": "Retest",
                "entry": 2350,
                "stop_loss": 2340,
                "take_profits": [2370, 2380],
            }
        ],
        "risk": {"account_balance": 10000, "risk_percent": 1, "contract_size": 100},
        "checklist": [{"label": "Đã kiểm tra tin?", "checked": True}],
        "result": {},
    }


class TradingPlanStoreTests(unittest.TestCase):
    def test_create_update_duplicate_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plans.json"
            store = TradingPlanStore(path)

            created = store.create(plan_payload())
            self.assertEqual("XAUUSD", created["symbol"])
            self.assertEqual(2350, created["scenarios"][0]["entry"])
            self.assertEqual(1, len(store.list()))

            payload = plan_payload("New York continuation")
            updated = store.update(created["id"], payload)
            self.assertIsNotNone(updated)
            self.assertEqual(created["created_at"], updated["created_at"])
            self.assertEqual("New York continuation", updated["title"])

            duplicate = store.duplicate(created["id"])
            self.assertIsNotNone(duplicate)
            self.assertNotEqual(created["id"], duplicate["id"])
            self.assertEqual("draft", duplicate["status"])
            self.assertEqual(2, len(store.list()))

            self.assertTrue(store.delete(created["id"]))
            self.assertFalse(store.delete("missing"))
            self.assertEqual(1, len(json.loads(path.read_text(encoding="utf-8"))))

    def test_rejects_invalid_values_and_missing_title(self) -> None:
        with self.assertRaisesRegex(ValueError, "Tên kế hoạch"):
            normalize_plan({})
        payload = plan_payload()
        payload["risk"]["risk_percent"] = 150
        with self.assertRaisesRegex(ValueError, "0–100"):
            normalize_plan(payload)

    def test_write_does_not_leave_temporary_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plans.json"
            TradingPlanStore(path).create(plan_payload())
            self.assertTrue(path.exists())
            self.assertFalse(path.with_suffix(".json.tmp").exists())


if __name__ == "__main__":
    unittest.main()

import tempfile
import unittest
import csv
import io
from pathlib import Path

from trading_journal_store import TradingJournalStore, enrich_trades, max_drawdown


def trade_payload(**overrides):
    payload = {
        "symbol": "XAU",
        "direction": "buy",
        "size": 0.01,
        "open_price": 2300,
        "opened_at": "2026-06-20T08:00",
        "closed_at": "2026-06-20T10:00",
        "close_price": 2310,
        "fee": 1,
        "note": "London session",
    }
    payload.update(overrides)
    return payload


class TradingJournalStoreTests(unittest.TestCase):
    def test_trade_accepts_negative_fee(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            trade = store.create_trade(trade_payload(fee=-2.5))
            self.assertEqual(-2.5, trade["fee"])

    def test_trading_stages_are_validated_and_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            stages = store.update_trading_stages([{
                "name": "P1", "cap_from": 0, "cap_to": 300,
                "steps": [{"name": "P1.1", "orders": [
                    {"size": 0.01, "take_profit": 30, "stop_loss": 5},
                    {"size": 0.01, "take_profit": 20, "stop_loss": 3},
                ]}],
            }])
            self.assertEqual(stages, TradingJournalStore(Path(directory) / "journal.json").get_trading_stages())
            self.assertEqual(50, stages[0]["steps"][0]["total_take_profit"])
            self.assertEqual(5, stages[0]["steps"][0]["max_stop_loss"])
            self.assertEqual(2, len(stages[0]["steps"][0]["orders"]))
            with self.assertRaises(ValueError):
                store.update_trading_stages([{
                    "name": "P2", "cap_from": 1000, "cap_to": 300,
                    "steps": [{"orders": [
                        {"size": 0.02, "take_profit": 60, "stop_loss": 10},
                        {"size": 0.02, "take_profit": 40, "stop_loss": 8},
                    ]}],
                }])

    def test_daily_profit_plan_supports_create_update_and_delete(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")

            created = store.set_daily_plan({
                "date": "2026-06-22",
                "max_drawdown": 10,
                "hourly_plans": [{
                    "start_time": "00:00",
                    "end_time": "08:00",
                    "target": 25.5,
                    "max_drawdown": 8,
                    "max_trades": 5,
                    "max_concurrent_trades": 2,
                    "hourly_trade_limit": 3,
                    "allow_pyramiding": True,
                    "strategy": "Follow London breakout",
                    "instruments": {"XAU": 0.02, "NAS100": 0.1, "SP500": 0.1},
                }],
            })
            self.assertEqual("2026-06-22", created["date"])
            self.assertEqual(10, created["max_drawdown"])
            self.assertEqual(25.5, created["hourly_plans"][0]["target"])
            self.assertEqual(8, created["hourly_plans"][0]["max_drawdown"])
            self.assertEqual(5, created["hourly_plans"][0]["max_trades"])
            self.assertEqual(2, created["hourly_plans"][0]["max_concurrent_trades"])
            self.assertEqual(3, created["hourly_plans"][0]["hourly_trade_limit"])
            self.assertTrue(created["hourly_plans"][0]["allow_pyramiding"])
            self.assertEqual("Follow London breakout", created["hourly_plans"][0]["strategy"])
            self.assertEqual(0.02, created["hourly_plans"][0]["instruments"]["XAU"])
            self.assertIn("id", created["hourly_plans"][0])
            self.assertEqual(created["hourly_plans"], store.list_daily_plans()["2026-06-22"]["hourly_plans"])

            store.set_daily_plan({
                "date": "2026-06-22",
                "max_drawdown": 12,
                "hourly_plans": [{
                    "start_time": "08:00",
                    "end_time": "16:00",
                    "target": 30,
                }],
            })
            plan = store.list_daily_plans()["2026-06-22"]
            self.assertEqual(12, plan["max_drawdown"])
            self.assertEqual(30, plan["hourly_plans"][0]["target"])
            self.assertTrue(store.delete_daily_plan("2026-06-22"))
            self.assertEqual({}, store.list_daily_plans())

    def test_hourly_plan_only_persists_selected_instruments(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            selected_only = store.set_daily_plan({
                "date": "2026-06-23",
                "hourly_plans": [{
                    "start_time": "08:00",
                    "end_time": "12:00",
                    "instruments": {"XAU": 0.02},
                }],
            })
            self.assertEqual(
                {"XAU": 0.02},
                selected_only["hourly_plans"][0]["instruments"],
            )

    def test_daily_profit_plan_rejects_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            with self.assertRaisesRegex(ValueError, "Ngày không hợp lệ"):
                store.set_daily_plan({
                    "date": "22-06-2026",
                    "max_drawdown": 5,
                    "hourly_plans": [{"target": 10}],
                })
            with self.assertRaisesRegex(ValueError, "khoảng"):
                store.set_daily_plan({
                    "date": "2026-06-22",
                    "max_drawdown": 5,
                    "hourly_plans": [{"target": -1}],
                })
            with self.assertRaisesRegex(ValueError, "số nguyên"):
                store.set_daily_plan({
                    "date": "2026-06-22",
                    "max_drawdown": 5,
                    "hourly_plans": [{"target": 10, "max_trades": 1.5}],
                })
            with self.assertRaisesRegex(ValueError, "một thời điểm"):
                store.set_daily_plan({
                    "date": "2026-06-22",
                    "max_drawdown": 5,
                    "hourly_plans": [{"target": 10, "max_concurrent_trades": 1.5}],
                })
            with self.assertRaisesRegex(ValueError, "trong 1h"):
                store.set_daily_plan({
                    "date": "2026-06-22",
                    "max_drawdown": 5,
                    "hourly_plans": [{"target": 10, "hourly_trade_limit": 1.5}],
                })

    def test_daily_profit_plan_reads_legacy_numeric_value(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.json"
            path.write_text('{"daily_plans":{"2026-06-22":25}}', encoding="utf-8")
            plan = TradingJournalStore(path).list_daily_plans()["2026-06-22"]
            self.assertEqual(25, plan["hourly_plans"][0]["target"])
            self.assertIsNone(plan["hourly_plans"][0]["max_drawdown"])
            self.assertIsNone(plan["hourly_plans"][0]["max_trades"])
            self.assertIsNone(plan["hourly_plans"][0]["max_concurrent_trades"])
            self.assertIsNone(plan["hourly_plans"][0]["hourly_trade_limit"])
            self.assertFalse(plan["hourly_plans"][0]["allow_pyramiding"])
            self.assertEqual("XAU", next(iter(plan["hourly_plans"][0]["instruments"].keys())))
            self.assertIsNone(plan["max_drawdown"])

    def test_buy_sell_pnl_cap_and_holding_time(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            store.update_settings({
                "initial_cap": 1000,
                "contract_sizes": {"XAU": 100, "NAS100": 10, "SP500": 10},
            })
            store.create_trade(trade_payload())
            store.create_trade(trade_payload(
                symbol="NAS100", direction="sell", size=0.1, open_price=20000,
                close_price=19990, opened_at="2026-06-20T11:00",
                closed_at="2026-06-20T12:30", fee=0, note="Short",
            ))
            result = store.list_trades()["trades"]
            chronological = sorted(result, key=lambda item: item["closed_at"])
            self.assertEqual(11, chronological[0]["pnl"])
            self.assertEqual(1011, chronological[0]["cap_after"])
            self.assertEqual(10, chronological[1]["pnl"])
            self.assertEqual(1021, chronological[1]["cap_after"])
            self.assertEqual(120, chronological[0]["holding_minutes"])
            self.assertEqual("Short", chronological[1]["note"])

    def test_contract_size_is_snapshotted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            created = store.create_trade(trade_payload())
            store.update_settings({
                "initial_cap": 0,
                "contract_sizes": {"XAU": 200, "NAS100": 10, "SP500": 10},
            })
            payload = trade_payload(note="Updated note")
            updated = store.update_trade(created["id"], payload)
            self.assertEqual(100, updated["contract_size"])
            self.assertEqual(11, store.list_trades()["trades"][0]["pnl"])

    def test_open_trade_has_no_derived_values(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            store.create_trade(trade_payload(closed_at="", close_price=None))
            trade = store.list_trades()["trades"][0]
            self.assertIsNone(trade["pnl"])
            self.assertIsNone(trade["cap_after"])
            self.assertIsNone(trade["holding_minutes"])

    def test_export_trades_csv_includes_trade_and_derived_values(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            store.update_settings({"initial_cap": 1000, "contract_sizes": {"XAU": 100, "NAS100": 10, "SP500": 10}})
            store.create_trade(trade_payload())

            rows = list(csv.DictReader(io.StringIO(store.export_trades_csv())))

            self.assertEqual(1, len(rows))
            self.assertNotIn("id", rows[0])
            self.assertEqual("XAU", rows[0]["symbol"])
            self.assertEqual(11, float(rows[0]["pnl"]))
            self.assertEqual(1011, float(rows[0]["cap_after"]))

    def test_import_trades_csv_creates_and_updates_by_id(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            first = store.create_trade(trade_payload())
            csv_content = (
                "id,opened_at,symbol,direction,size,open_price,closed_at,close_price,fee,note,pnl,cap_after,holding_minutes\n"
                f"{first['id']},2026-06-20T08:00,XAU,buy,0.01,2300,2026-06-20T10:00,2320,1,Updated ignored-derived,0,0,0\n"
                ",2026-06-21T08:00,NAS100,sell,0.1,20000,2026-06-21T09:00,19990,0,New short,,,\n"
            )

            result = store.import_trades_csv(csv_content)
            trades = store.list_trades()["trades"]

            self.assertEqual({"imported": 1, "updated": 1}, result)
            self.assertEqual(2, len(trades))
            updated = next(item for item in trades if item["id"] == first["id"])
            self.assertEqual(21, updated["pnl"])
            self.assertEqual("Updated ignored-derived", updated["note"])

    def test_import_trades_csv_does_not_require_id_column(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            csv_content = (
                "opened_at,symbol,direction,size,open_price,closed_at,close_price,fee,note\n"
                "2026-06-21T08:00,NAS100,sell,0.1,20000,2026-06-21T09:00,19990,0,Manual CSV\n"
            )

            result = store.import_trades_csv(csv_content)
            trades = store.list_trades()["trades"]

            self.assertEqual({"imported": 1, "updated": 0}, result)
            self.assertEqual(1, len(trades))
            self.assertEqual("NAS100", trades[0]["symbol"])
            self.assertEqual("Manual CSV", trades[0]["note"])

    def test_max_drawdown_uses_peak_to_following_trough(self):
        raw = []
        cap = 1000
        for index, pnl in enumerate((100, -50, -100, 200)):
            cap += pnl
            raw.append({
                "id": str(index), "closed_at": f"2026-06-20T1{index}:00",
                "created_at": str(index), "cap_after": cap,
            })
        result = max_drawdown(raw, 1000)
        self.assertEqual(150, result["amount"])
        self.assertAlmostEqual(13.6363636364, result["percent"])

    def test_levels_are_renumbered_and_keep_three_instruments(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            levels = store.update_levels([{"cap": 1000}, {"cap": 2000}])
            self.assertEqual([1, 2], [item["level"] for item in levels])
            self.assertEqual({"XAU", "NAS100", "SP500"}, set(levels[0]["p1"]["instruments"]))
            self.assertEqual(0.01, levels[0]["p1"]["instruments"]["XAU"]["size"])
            self.assertIsNone(levels[0]["p1"]["target_expect_from"])
            self.assertIsNone(levels[0]["p1"]["target_expect_to"])
            self.assertIsNone(levels[0]["p1"]["max_drawdown"])
            self.assertIsNone(levels[0]["p1"]["max_position"])

    def test_level_ids_from_client_are_preserved_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            levels = store.update_levels(
                [{"id": "level-a", "cap": 1000}, {"id": "level-a", "cap": 2000}]
            )
            self.assertEqual("level-a", levels[0]["id"])
            self.assertNotEqual("level-a", levels[1]["id"])

    def test_level_phase_keeps_target_and_max_drawdown(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            levels = store.update_levels([{"cap": 100, "p1": {"entry_start": "08:00", "entry_end": "12:00", "target_expect_from": 20, "target_expect_to": 30, "max_drawdown": 10, "max_position": 4}}])
            self.assertEqual(20, levels[0]["p1"]["target_expect_from"])
            self.assertEqual(30, levels[0]["p1"]["target_expect_to"])
            self.assertEqual(10, levels[0]["p1"]["max_drawdown"])
            self.assertEqual(4, levels[0]["p1"]["max_position"])
            self.assertEqual("08:00", levels[0]["p1"]["entry_start"])
            self.assertEqual("12:00", levels[0]["p1"]["entry_end"])

    def test_level_accepts_comma_decimal_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            levels = store.update_levels(
                [
                    {
                        "cap": "0",
                        "target_expect": "100",
                        "max_drawdown": "20",
                        "standard_size": "0,01",
                        "p1": {
                            "target_expect_from": "20",
                            "target_expect_to": "40",
                            "max_drawdown": "10",
                            "max_position": "5",
                            "instruments": {
                                "XAU": {
                                    "size": "0,01",
                                    "stop_loss_usd": "5",
                                    "take_profit_usd": "20",
                                },
                                "NAS100": {
                                    "size": "0,1",
                                    "stop_loss_usd": "3",
                                    "take_profit_usd": "10",
                                },
                                "SP500": {
                                    "size": "0,1",
                                    "stop_loss_usd": "3",
                                    "take_profit_usd": "10",
                                },
                            },
                        },
                    }
                ]
            )
            self.assertEqual(0.01, levels[0]["standard_size"])
            self.assertEqual(0.01, levels[0]["p1"]["instruments"]["XAU"]["size"])
            self.assertEqual(0.1, levels[0]["p1"]["instruments"]["NAS100"]["size"])

    def test_level_keeps_overall_target_drawdown_and_standard_size(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            level = store.update_levels([{
                "cap": 1000, "target_expect": 120, "max_drawdown": 50,
                "standard_size": 0.2,
            }])[0]
            self.assertEqual(120, level["target_expect"])
            self.assertEqual(50, level["max_drawdown"])
            self.assertEqual(0.2, level["standard_size"])

    def test_legacy_target_total_is_migrated_to_expect_range(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            level = store.update_levels([{"cap": 100, "p1": {"target_total": 25}}])[0]
            self.assertEqual(25, level["p1"]["target_expect_from"])
            self.assertEqual(25, level["p1"]["target_expect_to"])

    def test_level_rejects_fractional_max_position(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            with self.assertRaisesRegex(ValueError, "Max Position"):
                store.update_levels([{"cap": 100, "p1": {"max_position": 1.5}}])

    def test_delete_recalculates_cap(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            store.update_settings({"initial_cap": 1000, "contract_sizes": {"XAU": 100, "NAS100": 10, "SP500": 10}})
            first = store.create_trade(trade_payload())
            store.create_trade(trade_payload(opened_at="2026-06-20T11:00", closed_at="2026-06-20T12:00"))
            store.delete_trade(first["id"])
            self.assertEqual(1011, store.list_trades()["trades"][0]["cap_after"])

    def test_delete_all_trades_clears_history_and_returns_count(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            store.create_trade(trade_payload())
            store.create_trade(trade_payload(opened_at="2026-06-20T11:00", closed_at="2026-06-20T12:00"))

            self.assertEqual(2, store.delete_all_trades())

            result = store.list_trades()
            self.assertEqual([], result["trades"])
            self.assertEqual(0, store.delete_all_trades())

    def test_cash_flows_update_cap_and_support_crud(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TradingJournalStore(Path(directory) / "journal.json")
            store.update_settings({"initial_cap": 1000, "contract_sizes": {"XAU": 100, "NAS100": 10, "SP500": 10}})
            deposit = store.create_cash_flow({"occurred_at": "2026-06-20T09:00", "direction": "deposit", "amount": 200})
            withdrawal = store.create_cash_flow({"occurred_at": "2026-06-20T11:00", "direction": "withdraw", "amount": 50})
            store.create_trade(trade_payload())

            result = store.list_trades()
            self.assertEqual(1211, result["trades"][0]["cap_after"])
            self.assertEqual(1161, result["current_cap"])
            self.assertEqual(150, result["cash_flow_net"])

            updated = store.update_cash_flow(withdrawal["id"], {"occurred_at": "2026-06-20T11:00", "direction": "withdraw", "amount": 25})
            self.assertEqual(25, updated["amount"])
            self.assertEqual(1186, store.list_trades()["current_cap"])
            self.assertEqual(2, len(store.list_cash_flows()))

            self.assertTrue(store.delete_cash_flow(deposit["id"]))
            self.assertEqual(986, store.list_trades()["current_cap"])


if __name__ == "__main__":
    unittest.main()

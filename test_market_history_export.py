import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import market_history_export as exporter


def candle(timestamp: str, close: str) -> dict[str, str]:
    return {
        "timestamp": timestamp,
        "symbol": exporter.OANDA_SYMBOL,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": "1",
        "source": "OANDA",
    }


class IncrementalUpdateTests(unittest.TestCase):
    def test_update_merges_by_timestamp_and_writes_stable_filename(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory)
            output_path = output_dir / "OANDA_XAUUSD_1H.csv"
            exporter.export_csv_atomic(
                [candle("2026-06-18T10:00:00+00:00", "100")], output_path
            )
            downloaded = [
                candle("2026-06-18T10:00:00+00:00", "101"),
                candle("2026-06-18T11:00:00+00:00", "102"),
            ]

            with patch.object(exporter, "fetch_tradingview_bars", return_value=downloaded):
                exporter.update_timeframe("H1", output_dir, None)

            rows = exporter.read_existing_rows(output_path)
            self.assertEqual(2, len(rows))
            self.assertEqual("101", rows[0]["close"])
            self.assertEqual("2026-06-18T11:00:00+00:00", rows[-1]["timestamp"])
            self.assertFalse(output_path.with_suffix(".csv.tmp").exists())

    def test_invalid_columns_stop_update(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "OANDA_XAUUSD_D.csv"
            with output_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["time", "close"])
                writer.writerow(["2026-06-18T00:00:00+00:00", "100"])

            with self.assertRaisesRegex(RuntimeError, "Invalid CSV columns"):
                exporter.update_timeframe("D1", Path(directory), None)

    def test_non_utc_timestamp_stops_update(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "OANDA_XAUUSD_D.csv"
            row = candle("2026-06-18T00:00:00+07:00", "100")
            with output_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=exporter.CSV_COLUMNS)
                writer.writeheader()
                writer.writerow(row)

            with self.assertRaisesRegex(RuntimeError, "must use UTC"):
                exporter.update_timeframe("D1", Path(directory), None)

    def test_friendly_timeframe_aliases(self) -> None:
        self.assertEqual("D1", exporter.parse_timeframe("D"))
        self.assertEqual("H4", exporter.parse_timeframe("4H"))
        self.assertEqual("H1", exporter.parse_timeframe("1H"))
        self.assertEqual("M15", exporter.parse_timeframe("15M"))


if __name__ == "__main__":
    unittest.main()

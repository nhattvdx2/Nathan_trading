import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vps_monitor


class VpsMonitorTests(unittest.TestCase):
    def test_scan_rejects_path_outside_allowlist(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            allowed = Path(directory).resolve()
            with self.assertRaisesRegex(ValueError, "danh sách"):
                vps_monitor.scan_directory(Path("/"), [allowed])

    def test_scan_parses_and_sorts_du_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            output = f"100\t{root}/small\n900\t{root}/large\n1000\t{root}\n"
            completed = __import__("subprocess").CompletedProcess([], 0, output, "")
            with patch.object(vps_monitor, "_run", return_value=completed):
                result = vps_monitor.scan_directory(root, [root])
            self.assertEqual(1000 * 1024, result["total"])
            self.assertTrue(result["entries"][0]["path"].endswith("large"))

    def test_severity_thresholds(self) -> None:
        self.assertEqual("normal", vps_monitor._severity(69.9))
        self.assertEqual("warning", vps_monitor._severity(70))
        self.assertEqual("danger", vps_monitor._severity(85))

    def test_linux_cpu_percent_uses_requested_sample_window(self) -> None:
        snapshots = [
            "cpu  100 0 100 700 100 0 0 0 0 0\n",
            "cpu  130 0 120 750 100 0 0 0 0 0\n",
        ]
        with (
            patch.object(vps_monitor.Path, "read_text", side_effect=snapshots),
            patch.object(vps_monitor.time, "sleep") as sleep,
        ):
            percent = vps_monitor._linux_cpu_percent(30)

        sleep.assert_called_once_with(30)
        self.assertEqual(50.0, percent)

    def test_linux_cpu_percent_is_clamped_to_valid_range(self) -> None:
        snapshots = [
            "cpu  100 0 100 700 100 0 0 0 0 0\n",
            "cpu  120 0 110 690 100 0 0 0 0 0\n",
        ]
        with (
            patch.object(vps_monitor.Path, "read_text", side_effect=snapshots),
            patch.object(vps_monitor.time, "sleep"),
        ):
            self.assertEqual(100.0, vps_monitor._linux_cpu_percent(0))


if __name__ == "__main__":
    unittest.main()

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


if __name__ == "__main__":
    unittest.main()

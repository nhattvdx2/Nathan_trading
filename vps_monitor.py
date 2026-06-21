from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Iterable


COMMAND_TIMEOUT = 12
DIRECTORY_SCAN_TIMEOUT = 120
CPU_SAMPLE_SECONDS = 30


def _run(command: list[str], timeout: int = COMMAND_TIMEOUT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        check=False,
        text=True,
        timeout=timeout,
    )


def _percentage(used: int, total: int) -> float:
    return round((used / total * 100) if total else 0.0, 1)


def _severity(value: float) -> str:
    if value >= 85:
        return "danger"
    if value >= 70:
        return "warning"
    return "normal"


def _linux_cpu_percent(sample_seconds: float = CPU_SAMPLE_SECONDS) -> float | None:
    def read_cpu() -> tuple[int, int]:
        fields = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0].split()[1:]
        values = [int(value) for value in fields]
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        return sum(values), idle

    try:
        total_before, idle_before = read_cpu()
        time.sleep(sample_seconds)
        total_after, idle_after = read_cpu()
    except (OSError, ValueError, IndexError):
        return None
    total_delta = total_after - total_before
    if total_delta <= 0:
        return 0.0
    idle_delta = idle_after - idle_before
    percent = 100 * (1 - idle_delta / total_delta)
    return round(min(max(percent, 0.0), 100.0), 1)


def _mac_cpu_percent() -> float | None:
    try:
        result = _run(["top", "-l", "1", "-n", "0"])
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"CPU usage:\s*([\d.]+)% user,\s*([\d.]+)% sys", result.stdout)
    if not match:
        return None
    return round(float(match.group(1)) + float(match.group(2)), 1)


def _memory() -> dict[str, Any]:
    if platform.system() == "Linux":
        try:
            values: dict[str, int] = {}
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                name, raw = line.split(":", 1)
                values[name] = int(raw.strip().split()[0]) * 1024
            total = values.get("MemTotal", 0)
            available = values.get("MemAvailable", values.get("MemFree", 0))
            used = max(total - available, 0)
            swap_total = values.get("SwapTotal", 0)
            swap_free = values.get("SwapFree", 0)
            swap_used = max(swap_total - swap_free, 0)
            return {
                "total": total,
                "used": used,
                "available": available,
                "percent": _percentage(used, total),
                "severity": _severity(_percentage(used, total)),
                "swap_total": swap_total,
                "swap_used": swap_used,
                "swap_percent": _percentage(swap_used, swap_total),
            }
        except (OSError, ValueError):
            pass
    if platform.system() == "Darwin":
        try:
            total_result = _run(["sysctl", "-n", "hw.memsize"])
            vm_result = _run(["vm_stat"])
            total = int(total_result.stdout.strip())
            page_match = re.search(r"page size of (\d+) bytes", vm_result.stdout)
            page_size = int(page_match.group(1)) if page_match else 4096
            pages: dict[str, int] = {}
            for line in vm_result.stdout.splitlines():
                match = re.match(r"([^:]+):\s+(\d+)\.", line)
                if match:
                    pages[match.group(1)] = int(match.group(2))
            available_pages = (
                pages.get("Pages free", 0)
                + pages.get("Pages inactive", 0)
                + pages.get("Pages speculative", 0)
                + pages.get("Pages purgeable", 0)
            )
            available = min(available_pages * page_size, total)
            used = max(total - available, 0)
            percent = _percentage(used, total)
            swap_result = _run(["sysctl", "-n", "vm.swapusage"])
            swap_match = re.search(r"total = ([\d.]+)([MG])\s+used = ([\d.]+)([MG])", swap_result.stdout)
            swap_total = swap_used = 0
            if swap_match:
                multipliers = {"M": 1024**2, "G": 1024**3}
                swap_total = int(float(swap_match.group(1)) * multipliers[swap_match.group(2)])
                swap_used = int(float(swap_match.group(3)) * multipliers[swap_match.group(4)])
            return {
                "total": total,
                "used": used,
                "available": available,
                "percent": percent,
                "severity": _severity(percent),
                "swap_total": swap_total,
                "swap_used": swap_used,
                "swap_percent": _percentage(swap_used, swap_total),
            }
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return {
        "total": 0,
        "used": 0,
        "available": 0,
        "percent": 0.0,
        "severity": "unknown",
        "swap_total": 0,
        "swap_used": 0,
        "swap_percent": 0.0,
        "unavailable": True,
    }


def _uptime_seconds() -> float | None:
    if platform.system() == "Linux":
        try:
            return float(Path("/proc/uptime").read_text(encoding="utf-8").split()[0])
        except (OSError, ValueError, IndexError):
            return None
    try:
        result = _run(["sysctl", "-n", "kern.boottime"])
        match = re.search(r"sec\s*=\s*(\d+)", result.stdout)
        return max(time.time() - int(match.group(1)), 0) if match else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _processes(sort_key: str, limit: int = 10) -> list[dict[str, Any]]:
    try:
        result = _run(["ps", "-axo", "pid=,user=,%cpu=,%mem=,rss=,etime=,comm="])
    except (OSError, subprocess.TimeoutExpired):
        return []
    rows = []
    for line in result.stdout.splitlines():
        parts = line.strip().split(None, 6)
        if len(parts) != 7:
            continue
        try:
            rows.append(
                {
                    "pid": int(parts[0]),
                    "user": parts[1],
                    "cpu_percent": float(parts[2]),
                    "memory_percent": float(parts[3]),
                    "memory_bytes": int(parts[4]) * 1024,
                    "elapsed": parts[5],
                    "command": parts[6],
                }
            )
        except ValueError:
            continue
    rows.sort(key=lambda item: item[sort_key], reverse=True)
    return rows[:limit]


def _systemd_services() -> dict[str, Any]:
    if platform.system() != "Linux" or not shutil.which("systemctl"):
        return {"available": False, "reason": "systemd không khả dụng trên máy này", "services": []}
    try:
        result = _run(
            ["systemctl", "list-units", "--type=service", "--all", "--no-legend", "--no-pager", "--plain"]
        )
        if result.returncode != 0:
            reason = result.stderr.strip() or "Không thể đọc trạng thái systemd"
            return {"available": False, "reason": reason, "services": []}
        enabled_result = _run(
            ["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager"]
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"available": False, "reason": str(error), "services": []}

    enabled: dict[str, str] = {}
    for line in enabled_result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            enabled[parts[0]] = parts[1]

    services = []
    counts = {"active": 0, "inactive": 0, "failed": 0, "other": 0}
    for line in result.stdout.splitlines():
        clean = line.strip().lstrip("●").strip()
        parts = clean.split(None, 4)
        if len(parts) < 4:
            continue
        unit, load, active, sub = parts[:4]
        description = parts[4] if len(parts) == 5 else ""
        bucket = "failed" if active == "failed" or sub == "failed" else active
        counts[bucket if bucket in counts else "other"] += 1
        services.append(
            {
                "name": unit,
                "load": load,
                "active": active,
                "sub": sub,
                "enabled": enabled.get(unit, "unknown"),
                "description": description,
            }
        )
    services.sort(key=lambda item: (item["active"] != "failed", item["active"] != "activating", item["name"]))
    return {"available": True, "counts": counts, "services": services}


def _docker() -> dict[str, Any]:
    if not shutil.which("docker"):
        return {"available": False, "reason": "Docker chưa được cài đặt", "usage": [], "containers": []}
    try:
        info = _run(["docker", "info", "--format", "{{json .ServerVersion}}"])
        if info.returncode != 0:
            return {
                "available": False,
                "reason": info.stderr.strip() or "Không có quyền truy cập Docker daemon",
                "usage": [],
                "containers": [],
            }
        usage_result = _run(["docker", "system", "df", "--format", "{{json .}}"])
        containers_result = _run(
            ["docker", "ps", "-a", "--format", "{{json .}}"]
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"available": False, "reason": str(error), "usage": [], "containers": []}

    def json_lines(lines: Iterable[str]) -> list[dict[str, Any]]:
        values = []
        for line in lines:
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    values.append(value)
            except json.JSONDecodeError:
                continue
        return values

    containers = json_lines(containers_result.stdout.splitlines())
    running = sum(1 for item in containers if str(item.get("State", "")).lower() == "running")
    return {
        "available": True,
        "version": info.stdout.strip().strip('"'),
        "usage": json_lines(usage_result.stdout.splitlines()),
        "containers": containers,
        "counts": {"total": len(containers), "running": running, "stopped": len(containers) - running},
    }


def quick_check(disk_path: Path | str = "/") -> dict[str, Any]:
    disk = shutil.disk_usage(disk_path)
    disk_percent = _percentage(disk.used, disk.total)
    try:
        load_average = [round(value, 2) for value in os.getloadavg()]
    except (AttributeError, OSError):
        load_average = []
    cpu_percent = _linux_cpu_percent() if platform.system() == "Linux" else _mac_cpu_percent()
    cpu_value = cpu_percent if cpu_percent is not None else 0.0
    return {
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": {
            "hostname": platform.node(),
            "system": platform.system(),
            "release": platform.release(),
            "cpu_count": os.cpu_count() or 0,
            "uptime_seconds": _uptime_seconds(),
        },
        "cpu": {
            "percent": cpu_percent,
            "severity": _severity(cpu_value) if cpu_percent is not None else "unknown",
            "load_average": load_average,
        },
        "memory": _memory(),
        "disk": {
            "path": str(disk_path),
            "total": disk.total,
            "used": disk.used,
            "available": disk.free,
            "percent": disk_percent,
            "severity": _severity(disk_percent),
        },
        "top_cpu": _processes("cpu_percent"),
        "top_memory": _processes("memory_bytes"),
        "systemd": _systemd_services(),
        "docker": _docker(),
    }


def allowed_scan_roots(project_dir: Path) -> list[Path]:
    configured = os.environ.get("DASHBOARD_SCAN_ROOTS", "/,/var,/home,/opt")
    candidates = [Path(value.strip()).resolve() for value in configured.split(",") if value.strip()]
    candidates.append(project_dir.resolve())
    unique: list[Path] = []
    for candidate in candidates:
        if candidate.exists() and candidate not in unique:
            unique.append(candidate)
    return unique


def scan_directory(path: Path, allowed_roots: list[Path], limit: int = 20) -> dict[str, Any]:
    resolved = path.resolve()
    if resolved not in allowed_roots:
        raise ValueError("Thư mục không nằm trong danh sách được phép quét")
    if not resolved.is_dir():
        raise ValueError("Đường dẫn không phải là thư mục")
    try:
        result = _run(["du", "-x", "-k", "-d", "1", str(resolved)], timeout=DIRECTORY_SCAN_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Quét dung lượng quá thời gian cho phép") from error
    except OSError as error:
        raise RuntimeError(f"Không thể chạy công cụ du: {error}") from error
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.strip() or "Không thể phân tích dung lượng thư mục")
    entries = []
    total = 0
    for line in result.stdout.splitlines():
        raw_size, separator, raw_path = line.partition("\t")
        if not separator:
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            raw_size, raw_path = parts
        try:
            size = int(raw_size) * 1024
        except ValueError:
            continue
        if Path(raw_path).resolve() == resolved:
            total = size
        else:
            entries.append({"path": raw_path, "size": size})
    entries.sort(key=lambda item: item["size"], reverse=True)
    return {
        "scanned_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "path": str(resolved),
        "total": total,
        "entries": entries[:limit],
        "partial_errors": result.stderr.strip().splitlines()[:5],
    }

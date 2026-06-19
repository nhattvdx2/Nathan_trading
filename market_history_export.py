from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import os
import random
import socket
import ssl
import string
import struct
from json import JSONDecodeError
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


TRADINGVIEW_HOST = "data.tradingview.com"
TRADINGVIEW_PATH = "/socket.io/websocket"

TIMEFRAMES = {
    "M1": ("1", timedelta(minutes=1)),
    "M3": ("3", timedelta(minutes=3)),
    "M5": ("5", timedelta(minutes=5)),
    "M15": ("15", timedelta(minutes=15)),
    "M30": ("30", timedelta(minutes=30)),
    "H1": ("60", timedelta(hours=1)),
    "H2": ("120", timedelta(hours=2)),
    "H4": ("240", timedelta(hours=4)),
    "D1": ("D", timedelta(days=1)),
    "W1": ("W", timedelta(weeks=1)),
    "MN1": ("M", timedelta(days=31)),
}

TIMEFRAME_ALIASES = {
    "1M": "M1",
    "3M": "M3",
    "5M": "M5",
    "15M": "M15",
    "30M": "M30",
    "1H": "H1",
    "2H": "H2",
    "4H": "H4",
    "D": "D1",
    "1D": "D1",
    "W": "W1",
    "1W": "W1",
    "MN": "MN1",
    "1MN": "MN1",
    **{name: name for name in TIMEFRAMES},
}

OUTPUT_TIMEFRAMES = {
    "M1": "1M",
    "M3": "3M",
    "M5": "5M",
    "M15": "15M",
    "M30": "30M",
    "H1": "1H",
    "H2": "2H",
    "H4": "4H",
    "D1": "D",
    "W1": "W",
    "MN1": "MN",
}

INITIAL_HISTORY = {
    "M1": timedelta(days=14),
    "M3": timedelta(days=30),
    "M5": timedelta(days=60),
    "M15": timedelta(days=120),
    "M30": timedelta(days=240),
    "H1": timedelta(days=730),
    "H2": timedelta(days=730),
    "H4": timedelta(days=1460),
    "D1": timedelta(days=3650),
    "W1": timedelta(days=3650 * 5),
    "MN1": timedelta(days=3650 * 10),
}

OANDA_SYMBOL = "OANDA:XAUUSD"

CSV_COLUMNS = [
    "timestamp",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "source",
]


class TradingViewSocket:
    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout
        self.sock: ssl.SSLSocket | None = None

    def __enter__(self) -> "TradingViewSocket":
        raw_sock = socket.create_connection(
            (TRADINGVIEW_HOST, 443), timeout=self.timeout
        )
        context = ssl.create_default_context()
        self.sock = context.wrap_socket(raw_sock, server_hostname=TRADINGVIEW_HOST)
        self.sock.settimeout(self.timeout)
        self._handshake()
        return self

    def __exit__(self, *_args: object) -> None:
        if self.sock:
            self.sock.close()

    def _handshake(self) -> None:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {TRADINGVIEW_PATH} HTTP/1.1\r\n"
            f"Host: {TRADINGVIEW_HOST}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "Origin: https://www.tradingview.com\r\n"
            "User-Agent: Mozilla/5.0\r\n"
            "\r\n"
        )
        self._send_raw(request.encode("ascii"))
        response = self._recv_until(b"\r\n\r\n")
        if b" 101 " not in response.split(b"\r\n", 1)[0]:
            raise RuntimeError(
                f"TradingView websocket handshake failed: {response[:200]!r}"
            )

        accept_source = (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
        expected_accept = base64.b64encode(hashlib.sha1(accept_source).digest())
        if expected_accept not in response:
            raise RuntimeError(
                "TradingView websocket handshake returned an invalid accept key"
            )

    def _send_raw(self, data: bytes) -> None:
        if not self.sock:
            raise RuntimeError("Socket is not connected")
        self.sock.sendall(data)

    def _recv_exact(self, length: int) -> bytes:
        if not self.sock:
            raise RuntimeError("Socket is not connected")
        chunks = []
        remaining = length
        while remaining > 0:
            chunk = self.sock.recv(remaining)
            if not chunk:
                raise RuntimeError("TradingView websocket closed unexpectedly")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _recv_until(self, marker: bytes) -> bytes:
        if not self.sock:
            raise RuntimeError("Socket is not connected")
        data = b""
        while marker not in data:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("TradingView websocket closed during handshake")
            data += chunk
        return data

    def send_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        header = bytearray([0x81])
        mask_bit = 0x80
        length = len(payload)
        if length < 126:
            header.append(mask_bit | length)
        elif length < 65536:
            header.append(mask_bit | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(mask_bit | 127)
            header.extend(struct.pack("!Q", length))

        mask = os.urandom(4)
        masked_payload = bytes(
            byte ^ mask[index % 4] for index, byte in enumerate(payload)
        )
        self._send_raw(bytes(header) + mask + masked_payload)

    def recv_text(self) -> str:
        while True:
            first, second = self._recv_exact(2)
            opcode = first & 0x0F
            masked = bool(second & 0x80)
            length = second & 0x7F

            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]

            mask = self._recv_exact(4) if masked else b""
            payload = self._recv_exact(length)
            if masked:
                payload = bytes(
                    byte ^ mask[index % 4] for index, byte in enumerate(payload)
                )

            if opcode == 0x1:
                return payload.decode("utf-8", errors="replace")
            if opcode == 0x8:
                raise RuntimeError("TradingView websocket closed")
            if opcode == 0x9:
                self.send_text(payload.decode("utf-8", errors="replace"))


def parse_timeframe(value: str) -> str:
    normalized = value.upper()
    try:
        return TIMEFRAME_ALIASES[normalized]
    except KeyError as error:
        supported = ", ".join(OUTPUT_TIMEFRAMES.values())
        raise argparse.ArgumentTypeError(
            f"Unsupported timeframe '{value}'. Supported values: {supported}."
        ) from error


def random_session(prefix: str) -> str:
    suffix = "".join(random.choice(string.ascii_lowercase) for _ in range(12))
    return f"{prefix}_{suffix}"


def tv_packet(method: str, params: list[Any]) -> str:
    payload = json.dumps({"m": method, "p": params}, separators=(",", ":"))
    return f"~m~{len(payload)}~m~{payload}"


def parse_tv_packets(text: str) -> list[dict[str, Any]]:
    packets = []
    index = 0
    while index < len(text):
        if text.startswith("~h~", index):
            break
        if not text.startswith("~m~", index):
            index += 1
            continue

        length_start = index + 3
        length_end = text.find("~m~", length_start)
        if length_end == -1:
            break
        length = int(text[length_start:length_end])
        payload_start = length_end + 3
        payload = text[payload_start : payload_start + length]
        index = payload_start + length
        if payload.startswith("~h~"):
            continue
        try:
            packets.append(json.loads(payload))
        except JSONDecodeError:
            continue

    return packets


def estimate_bar_count(
    start: datetime, timeframe_name: str, requested_bars: int | None
) -> int:
    if requested_bars:
        return requested_bars
    _interval, delta = TIMEFRAMES[timeframe_name]
    seconds = max(
        (datetime.now(timezone.utc) - start).total_seconds(), delta.total_seconds()
    )
    estimated = int(seconds / delta.total_seconds()) + 500
    return min(max(estimated, 500), 5000)


def tv_bar_to_row(symbol: str, values: list[Any]) -> dict[str, str]:
    timestamp = datetime.fromtimestamp(values[0], tz=timezone.utc).isoformat()
    volume = values[5] if len(values) > 5 else ""
    return {
        "timestamp": timestamp,
        "symbol": symbol,
        "open": str(values[1]),
        "high": str(values[2]),
        "low": str(values[3]),
        "close": str(values[4]),
        "volume": str(volume),
        "source": "OANDA",
    }


def fetch_tradingview_bars(
    symbol: str,
    timeframe_name: str,
    start: datetime,
    end: datetime,
    bars: int | None,
) -> list[dict[str, str]]:
    interval, _delta = TIMEFRAMES[timeframe_name]
    bar_count = estimate_bar_count(start, timeframe_name, bars)
    chart_session = random_session("cs")
    resolved_symbol = "=" + json.dumps(
        {"symbol": symbol, "adjustment": "splits", "session": "regular"},
        separators=(",", ":"),
    )

    rows_by_time: dict[str, dict[str, str]] = {}
    completed = False
    oldest_seen: datetime | None = None
    previous_oldest: datetime | None = None
    more_requests = 0
    max_more_requests = 50

    with TradingViewSocket(timeout=30) as tv:
        tv.send_text(tv_packet("set_auth_token", ["unauthorized_user_token"]))
        tv.send_text(tv_packet("chart_create_session", [chart_session, ""]))
        tv.send_text(
            tv_packet("resolve_symbol", [chart_session, "symbol_1", resolved_symbol])
        )
        tv.send_text(
            tv_packet(
                "create_series",
                [
                    chart_session,
                    "series_1",
                    "series_1",
                    "symbol_1",
                    interval,
                    bar_count,
                ],
            )
        )

        while not completed:
            text = tv.recv_text()
            if "~h~" in text:
                tv.send_text(text)

            for packet in parse_tv_packets(text):
                method = packet.get("m")
                params = packet.get("p", [])
                if method == "timescale_update":
                    series = params[1].get("series_1", {}) if len(params) > 1 else {}
                    for item in series.get("s", []):
                        values = item.get("v", [])
                        if len(values) < 5:
                            continue
                        candle_time = datetime.fromtimestamp(values[0], tz=timezone.utc)
                        if oldest_seen is None or candle_time < oldest_seen:
                            oldest_seen = candle_time
                        if start <= candle_time < end and candle_time + _delta <= end:
                            row = tv_bar_to_row(symbol, values)
                            rows_by_time[row["timestamp"]] = row

                    if oldest_seen is not None and oldest_seen <= start:
                        completed = True
                    elif oldest_seen is not None and oldest_seen != previous_oldest:
                        previous_oldest = oldest_seen
                        more_requests += 1
                        if more_requests > max_more_requests:
                            completed = True
                        else:
                            tv.send_text(
                                tv_packet(
                                    "request_more_data",
                                    [chart_session, "series_1", bar_count],
                                )
                            )
                elif method == "series_completed":
                    completion_info = (
                        params[-1] if params and isinstance(params[-1], dict) else {}
                    )
                    if oldest_seen is None or oldest_seen <= start:
                        completed = True
                    elif completion_info.get("data_completed") == "limit":
                        completed = True
                elif method == "series_error":
                    raise RuntimeError(f"TradingView returned a series error: {params}")
                elif method == "symbol_error":
                    raise RuntimeError(f"TradingView returned a symbol error: {params}")
                elif method == "critical_error":
                    raise RuntimeError(
                        f"TradingView returned a critical error: {params}"
                    )

    if not rows_by_time and oldest_seen is not None and oldest_seen > start:
        print(
            f"TradingView public stream reached its oldest available {timeframe_name} candle "
            f"at {oldest_seen.isoformat()}, which is newer than your start date {start.isoformat()}."
        )

    return [rows_by_time[key] for key in sorted(rows_by_time)]


def parse_timestamp(value: str, output_path: Path) -> datetime:
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise RuntimeError(
            f"Invalid timestamp '{value}' in {output_path}."
        ) from error
    if timestamp.tzinfo is None:
        raise RuntimeError(f"Timestamp '{value}' in {output_path} is not UTC-aware.")
    if timestamp.utcoffset() != timedelta(0):
        raise RuntimeError(f"Timestamp '{value}' in {output_path} must use UTC.")
    return timestamp.astimezone(timezone.utc)


def read_existing_rows(output_path: Path) -> list[dict[str, str]]:
    if not output_path.exists() or output_path.stat().st_size == 0:
        return []

    with output_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != CSV_COLUMNS:
            raise RuntimeError(
                f"Invalid CSV columns in {output_path}. Expected: {', '.join(CSV_COLUMNS)}."
            )
        rows = list(reader)

    previous: datetime | None = None
    for row in rows:
        current = parse_timestamp(row["timestamp"], output_path)
        if previous is not None and current <= previous:
            raise RuntimeError(
                f"Timestamps in {output_path} must be unique and sorted ascending."
            )
        row["timestamp"] = current.isoformat()
        previous = current
    return rows


def export_csv_atomic(rows: list[dict[str, str]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    try:
        with temporary_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(
                file, fieldnames=CSV_COLUMNS, lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def update_timeframe(
    timeframe_name: str, output_dir: Path, bars: int | None
) -> None:
    output_label = OUTPUT_TIMEFRAMES[timeframe_name]
    output_path = output_dir / f"OANDA_XAUUSD_{output_label}.csv"
    existing_rows = read_existing_rows(output_path)
    now = datetime.now(timezone.utc)
    _interval, delta = TIMEFRAMES[timeframe_name]

    if existing_rows:
        last_timestamp = parse_timestamp(existing_rows[-1]["timestamp"], output_path)
        start = last_timestamp - delta
    else:
        start = now - INITIAL_HISTORY[timeframe_name]

    new_rows = fetch_tradingview_bars(
        symbol=OANDA_SYMBOL,
        timeframe_name=timeframe_name,
        start=start,
        end=now,
        bars=bars,
    )
    rows_by_time = {row["timestamp"]: row for row in existing_rows}
    rows_by_time.update({row["timestamp"]: row for row in new_rows})
    merged_rows = [rows_by_time[key] for key in sorted(rows_by_time)]

    if merged_rows == existing_rows:
        print(f"Up to date: {output_path} ({len(existing_rows):,} candles)")
        return

    export_csv_atomic(merged_rows, output_path)
    added = len(merged_rows) - len(existing_rows)
    print(
        f"Updated {output_path}: {len(merged_rows):,} candles "
        f"({added:+,} net new)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Incrementally update OANDA XAUUSD candle history files."
    )
    timeframe_group = parser.add_mutually_exclusive_group(required=True)
    timeframe_group.add_argument(
        "--timeframe",
        type=parse_timeframe,
        help="Update one timeframe, for example: D, 4H, 1H, 15M.",
    )
    timeframe_group.add_argument(
        "--timeframes",
        nargs="+",
        type=parse_timeframe,
        help="Update multiple timeframes, for example: D 4H 1H 15M.",
    )
    parser.add_argument(
        "--output-dir", default="data", type=Path, help="Folder for CSV files."
    )
    parser.add_argument(
        "--bars",
        type=int,
        help="Override the number of recent chart bars requested per batch.",
    )
    args = parser.parse_args()
    selected_timeframes = args.timeframes or [args.timeframe]
    for timeframe_name in dict.fromkeys(selected_timeframes):
        update_timeframe(timeframe_name, args.output_dir, args.bars)


if __name__ == "__main__":
    main()

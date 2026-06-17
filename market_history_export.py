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

SYMBOL_ALIASES = {
    "XAU": "OANDA:XAUUSD",
    "XAUUSD": "OANDA:XAUUSD",
    "XAUUSD.S": "OANDA:XAUUSD",
    "OANDA:XAUUSD": "OANDA:XAUUSD",
    "GOLD": "OANDA:XAUUSD",
}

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


def parse_date(value: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(
        f"Invalid date '{value}'. Use YYYY-MM-DD or 'YYYY-MM-DD HH:MM:SS'."
    )


def resolve_symbol(value: str) -> str:
    normalized = value.upper().replace("/", "").replace("-", "")
    return SYMBOL_ALIASES.get(normalized, value.upper())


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
        "source": "TradingView",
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
                        if start <= candle_time < end:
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


def export_csv(rows: list[dict[str, str]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export TradingView OANDA:XAUUSD candle history to CSV."
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["OANDA:XAUUSD"],
        help="TradingView symbols or aliases. Example: OANDA:XAUUSD or XAUUSD.s",
    )
    parser.add_argument(
        "--timeframe",
        default="H1",
        choices=sorted(TIMEFRAMES),
        help="Candle timeframe.",
    )
    parser.add_argument(
        "--start", required=True, type=parse_date, help="UTC start date."
    )
    parser.add_argument("--end", required=True, type=parse_date, help="UTC end date.")
    parser.add_argument(
        "--output-dir", default="data", type=Path, help="Folder for CSV files."
    )
    parser.add_argument(
        "--bars",
        type=int,
        help="Override how many recent bars to request from TradingView before filtering by date.",
    )
    args = parser.parse_args()

    if args.end <= args.start:
        raise SystemExit("--end must be later than --start")

    for requested_symbol in args.symbols:
        symbol = resolve_symbol(requested_symbol)
        rows = fetch_tradingview_bars(
            symbol=symbol,
            timeframe_name=args.timeframe,
            start=args.start,
            end=args.end,
            bars=args.bars,
        )
        if not rows:
            print(
                f"No candles returned for {requested_symbol} -> {symbol}. "
                "Try D1 for older history, increase --bars, or choose a closer date range."
            )
            continue

        safe_symbol = symbol.replace(":", "_").replace("/", "_")
        output_path = (
            args.output_dir
            / f"tradingview_{safe_symbol}_{args.timeframe}_{args.start.date()}_{args.end.date()}.csv"
        )
        export_csv(rows, output_path)
        print(
            f"Saved {len(rows):,} candles: {requested_symbol} -> {symbol} -> {output_path}"
        )


if __name__ == "__main__":
    main()

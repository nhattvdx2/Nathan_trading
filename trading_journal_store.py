from __future__ import annotations

import json
import os
import csv
import io
import threading
import uuid
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


SYMBOLS = ("XAU", "NAS100", "SP500")
DEFAULT_SIZES = {"XAU": 0.01, "NAS100": 0.1, "SP500": 0.1}
DEFAULT_CONTRACT_SIZES = {"XAU": 100.0, "NAS100": 10.0, "SP500": 10.0}
VALID_DIRECTIONS = {"buy", "sell"}
VALID_CASH_FLOW_DIRECTIONS = {"deposit", "withdraw"}
TRADE_CSV_COLUMNS = (
    "opened_at",
    "symbol",
    "direction",
    "size",
    "open_price",
    "closed_at",
    "close_price",
    "fee",
    "note",
    "pnl",
    "cap_after",
    "holding_minutes",
)
TRADE_IMPORT_COLUMNS = {
    "opened_at",
    "symbol",
    "direction",
    "size",
    "open_price",
    "closed_at",
    "close_price",
    "fee",
    "note",
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: Any, maximum: int = 5000) -> str:
    return str(value or "").strip()[:maximum]


def _number(
    value: Any,
    minimum: float = 0,
    maximum: float = 1_000_000_000,
    *,
    required: bool = False,
) -> float | None:
    if value in (None, ""):
        if required:
            raise ValueError("Giá trị số là bắt buộc")
        return None
    if isinstance(value, str):
        value = value.strip()
        if "," in value and "." not in value:
            value = value.replace(",", ".")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Giá trị số không hợp lệ: {value}") from error
    if not minimum <= number <= maximum:
        raise ValueError(f"Giá trị phải nằm trong khoảng {minimum}–{maximum}")
    return number


def _datetime(value: Any, *, required: bool = False) -> str:
    text = _text(value, 40)
    if not text:
        if required:
            raise ValueError("Thời gian là bắt buộc")
        return ""
    try:
        datetime.fromisoformat(text)
    except ValueError as error:
        raise ValueError(f"Thời gian không hợp lệ: {text}") from error
    return text


def _time(value: Any) -> str:
    text = _text(value, 5)
    if not text:
        return ""
    try:
        datetime.strptime(text, "%H:%M")
    except ValueError as error:
        raise ValueError(f"Khung giờ không hợp lệ: {text}") from error
    return text


def _date(value: Any) -> str:
    text = _text(value, 10)
    try:
        parsed = date.fromisoformat(text)
    except ValueError as error:
        raise ValueError(f"Ngày không hợp lệ: {text}") from error
    if parsed.isoformat() != text:
        raise ValueError(f"Ngày không hợp lệ: {text}")
    return text


def normalize_settings(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Cấu hình phải là một object")
    raw_sizes = payload.get("contract_sizes")
    raw_sizes = raw_sizes if isinstance(raw_sizes, dict) else {}
    contract_sizes = {}
    for symbol in SYMBOLS:
        contract_sizes[symbol] = _number(
            raw_sizes.get(symbol, DEFAULT_CONTRACT_SIZES[symbol]),
            0.000001,
            required=True,
        )
    return {
        "initial_cap": _number(payload.get("initial_cap", 0), required=True),
        "contract_sizes": contract_sizes,
    }


def _normalize_phase(payload: Any) -> dict[str, Any]:
    raw = payload if isinstance(payload, dict) else {}
    legacy_target = _number(raw.get("target_total"))
    target_expect_from = _number(raw.get("target_expect_from", legacy_target))
    target_expect_to = _number(raw.get("target_expect_to", legacy_target))
    if target_expect_from is not None and target_expect_to is not None and target_expect_from > target_expect_to:
        raise ValueError("Target Expect From không được lớn hơn Target Expect To")
    max_position = _number(raw.get("max_position"))
    if max_position is not None and not max_position.is_integer():
        raise ValueError("Max Position phải là số nguyên")
    instruments_raw = raw.get("instruments")
    instruments_raw = instruments_raw if isinstance(instruments_raw, dict) else {}
    instruments = {}
    for symbol in SYMBOLS:
        item = instruments_raw.get(symbol)
        item = item if isinstance(item, dict) else {}
        instruments[symbol] = {
            "size": _number(item.get("size", DEFAULT_SIZES[symbol]), 0.000001, required=True),
            "stop_loss_usd": _number(item.get("stop_loss_usd")),
            "take_profit_usd": _number(item.get("take_profit_usd")),
        }
    return {
        "entry_start": _time(raw.get("entry_start")),
        "entry_end": _time(raw.get("entry_end")),
        "target_expect_from": target_expect_from,
        "target_expect_to": target_expect_to,
        "max_drawdown": _number(raw.get("max_drawdown")),
        "max_position": int(max_position) if max_position is not None else None,
        "strategy": _text(raw.get("strategy"), 1000),
        "instruments": instruments,
    }


def normalize_levels(payload: Any, existing: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        raise ValueError("Danh sách Level phải là một array")
    seen_ids: set[str] = set()
    levels = []
    for raw in payload[:100]:
        if not isinstance(raw, dict):
            continue
        raw_id = _text(raw.get("id"), 80)
        level_id = raw_id if raw_id and raw_id not in seen_ids else str(uuid.uuid4())
        seen_ids.add(level_id)
        levels.append(
            {
                "id": level_id,
                "level": len(levels) + 1,
                "cap": _number(raw.get("cap")),
                "target_expect": _number(raw.get("target_expect")),
                "max_drawdown": _number(raw.get("max_drawdown")),
                "standard_size": _number(raw.get("standard_size"), 0.000001),
                "p1": _normalize_phase(raw.get("p1")),
                "p2": _normalize_phase(raw.get("p2")),
                "p3": _normalize_phase(raw.get("p3")),
            }
        )
    return levels


def _normalize_hourly_plan(payload: Any) -> dict[str, Any]:
    raw = payload if isinstance(payload, dict) else {}
    raw_id = _text(raw.get("id"), 80)
    max_trades = _number(raw.get("max_trades"))
    if max_trades is not None and not max_trades.is_integer():
        raise ValueError("Tổng số lệnh được phép thực hiện phải là số nguyên")
    max_concurrent_trades = _number(raw.get("max_concurrent_trades"))
    if max_concurrent_trades is not None and not max_concurrent_trades.is_integer():
        raise ValueError("Số lệnh tại một thời điểm phải là số nguyên")
    hourly_trade_limit = _number(raw.get("hourly_trade_limit"))
    if hourly_trade_limit is not None and not hourly_trade_limit.is_integer():
        raise ValueError("Số lệnh được thực hiện trong 1h phải là số nguyên")
    instruments_raw = raw.get("instruments")
    instruments_raw = instruments_raw if isinstance(instruments_raw, dict) else {}
    instruments = {}
    for symbol in SYMBOLS:
        value = instruments_raw.get(symbol)
        if isinstance(value, dict):
            value = value.get("size")
        instruments[symbol] = _number(
            value if value not in (None, "") else DEFAULT_SIZES[symbol],
            0,
            required=True,
        )
    warnings_raw = raw.get("warnings")
    warnings_raw = warnings_raw if isinstance(warnings_raw, list) else []
    warnings = []
    for item in warnings_raw[:20]:
        item = item if isinstance(item, dict) else {}
        label = _text(item.get("label"), 120)
        detail = _text(item.get("detail"), 500)
        if label or detail:
            warnings.append({"label": label, "detail": detail})
    return {
        "id": raw_id or str(uuid.uuid4()),
        "start_time": _time(raw.get("start_time", raw.get("entry_start"))),
        "end_time": _time(raw.get("end_time", raw.get("entry_end"))),
        "target": _number(raw.get("target", raw.get("expected_profit"))),
        "max_drawdown": _number(raw.get("max_drawdown")),
        "max_trades": int(max_trades) if max_trades is not None else None,
        "max_concurrent_trades": int(max_concurrent_trades)
        if max_concurrent_trades is not None
        else None,
        "hourly_trade_limit": int(hourly_trade_limit)
        if hourly_trade_limit is not None
        else None,
        "allow_pyramiding": bool(raw.get("allow_pyramiding")),
        "strategy": _text(raw.get("strategy"), 1000),
        "instruments": instruments,
        "warnings": warnings,
    }


def normalize_daily_plan(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Kế hoạch theo ngày phải là một object")
    hourly_raw = payload.get("hourly_plans")
    hourly_raw = hourly_raw if isinstance(hourly_raw, list) else []
    seen_ids: set[str] = set()
    hourly_plans = []
    for item in hourly_raw[:48]:
        plan = _normalize_hourly_plan(item)
        if plan["id"] in seen_ids:
            plan["id"] = str(uuid.uuid4())
        seen_ids.add(plan["id"])
        hourly_plans.append(plan)
    return {
        "max_drawdown": _number(payload.get("max_drawdown")),
        "hourly_plans": hourly_plans,
    }


def normalize_trade(
    payload: dict[str, Any],
    settings: dict[str, Any],
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Dữ liệu lệnh phải là một object")
    symbol = _text(payload.get("symbol"), 20).upper()
    if symbol not in SYMBOLS:
        raise ValueError("Cặp giao dịch không hợp lệ")
    direction = _text(payload.get("direction"), 10).lower()
    if direction not in VALID_DIRECTIONS:
        raise ValueError("Hướng lệnh phải là Buy hoặc Sell")
    opened_at = _datetime(payload.get("opened_at"), required=True)
    closed_at = _datetime(payload.get("closed_at"))
    close_price = _number(payload.get("close_price"))
    if bool(closed_at) != (close_price is not None):
        raise ValueError("Thời gian đóng và giá đóng phải được nhập cùng nhau")
    if closed_at and datetime.fromisoformat(closed_at) < datetime.fromisoformat(opened_at):
        raise ValueError("Thời gian đóng không được trước thời gian mở")

    created_at = existing.get("created_at") if existing else _now()
    return {
        "id": existing.get("id") if existing else str(uuid.uuid4()),
        "symbol": symbol,
        "direction": direction,
        "size": _number(payload.get("size"), 0.000001, required=True),
        "open_price": _number(payload.get("open_price"), required=True),
        "opened_at": opened_at,
        "closed_at": closed_at,
        "close_price": close_price,
        "fee": _number(payload.get("fee", 0), -1_000_000_000, required=True),
        "note": _text(payload.get("note"), 2000),
        "contract_size": existing.get("contract_size") if existing and existing.get("symbol") == symbol else settings["contract_sizes"][symbol],
        "created_at": created_at,
        "updated_at": _now(),
    }


def normalize_cash_flow(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Dữ liệu nạp/rút phải là một object")
    direction = _text(payload.get("direction"), 20).lower()
    if direction not in VALID_CASH_FLOW_DIRECTIONS:
        raise ValueError("Hướng phải là Nạp hoặc Rút")
    return {
        "id": existing.get("id") if existing else str(uuid.uuid4()),
        "occurred_at": _datetime(payload.get("occurred_at"), required=True),
        "direction": direction,
        "amount": _number(payload.get("amount"), 0.000001, required=True),
        "created_at": existing.get("created_at") if existing else _now(),
        "updated_at": _now(),
    }


def normalize_trading_stages(payload: Any) -> list[dict[str, Any]]:
    """Validate the capital stages used by the monthly planning screen."""
    if not isinstance(payload, list):
        raise ValueError("Danh sách giai đoạn phải là một array")
    stages: list[dict[str, Any]] = []
    for stage_index, raw in enumerate(payload[:100]):
        if not isinstance(raw, dict):
            continue
        stage_label = _text(raw.get("name"), 40) or f"P{stage_index + 1}"
        try:
            cap_from = _number(raw.get("cap_from"), required=True)
            cap_to = _number(raw.get("cap_to"), required=True)
        except ValueError as error:
            raise ValueError(f"{stage_label} - Min cap/Max cap: {error}") from error
        if cap_from is not None and cap_to is not None and cap_from >= cap_to:
            raise ValueError("Vốn kết thúc phải lớn hơn vốn bắt đầu")
        raw_steps = raw.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError("Mỗi giai đoạn phải có ít nhất một chặng")
        steps = []
        for step_index, step_raw in enumerate(raw_steps[:100]):
            if not isinstance(step_raw, dict):
                continue
            raw_orders = step_raw.get("orders")
            if not isinstance(raw_orders, list):
                # Migrate the first version, where one step was also one order.
                raw_orders = [{
                    "size": step_raw.get("size", 0.01),
                    "take_profit": step_raw.get("target", step_raw.get("take_profit")),
                    "stop_loss": step_raw.get("stop_loss", 0),
                }, {"size": 0.01, "take_profit": 0, "stop_loss": 0}]
            orders = []
            step_label = _text(step_raw.get("name"), 40) or f"{stage_label}.{step_index + 1}"
            for order_index, order_raw in enumerate((raw_orders + [{"size": 0.01, "take_profit": 0, "stop_loss": 0}] * 2)[:2]):
                order_raw = order_raw if isinstance(order_raw, dict) else {}
                try:
                    orders.append({
                        "id": _text(order_raw.get("id"), 80) or str(uuid.uuid4()),
                        "size": _number(order_raw.get("size"), 0.000001, required=True),
                        "take_profit": _number(order_raw.get("take_profit"), required=True),
                        "stop_loss": _number(order_raw.get("stop_loss"), required=True),
                    })
                except ValueError as error:
                    raise ValueError(f"{step_label} - Lệnh {order_index + 1}: {error}") from error
            steps.append({
                "id": _text(step_raw.get("id"), 80) or str(uuid.uuid4()),
                "name": _text(step_raw.get("name"), 40) or f"P{stage_index + 1}.{step_index + 1}",
                "orders": orders,
                "total_take_profit": sum(order["take_profit"] for order in orders),
                "max_stop_loss": max(order["stop_loss"] for order in orders),
            })
        stages.append({
            "id": _text(raw.get("id"), 80) or str(uuid.uuid4()),
            "name": _text(raw.get("name"), 40) or f"P{stage_index + 1}",
            "cap_from": cap_from,
            "cap_to": cap_to,
            "steps": steps,
        })
    return stages


def enrich_trades(trades: list[dict[str, Any]], initial_cap: float, cash_flows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    result = deepcopy(trades)
    by_id = {trade["id"]: trade for trade in result}
    closed = [trade for trade in result if trade.get("closed_at") and trade.get("close_price") is not None]
    closed.sort(key=lambda item: (item["closed_at"], item.get("created_at", ""), item["id"]))
    cap = float(initial_cap)
    events = [(item["closed_at"], item.get("created_at", ""), item["id"], "trade", item) for item in closed]
    events += [(item["occurred_at"], item.get("created_at", ""), item["id"], "cash_flow", item) for item in (cash_flows or [])]
    events.sort(key=lambda item: (item[0], item[1], item[2]))
    for _, _, _, event_type, item in events:
        if event_type == "cash_flow":
            cap += item["amount"] if item["direction"] == "deposit" else -item["amount"]
            continue
        trade = item
        sign = 1 if trade["direction"] == "buy" else -1
        gross = (trade["close_price"] - trade["open_price"]) * sign * trade["size"] * trade["contract_size"]
        pnl = gross - trade["fee"]
        cap += pnl
        current = by_id[trade["id"]]
        current["pnl"] = round(pnl, 10)
        current["holding_minutes"] = round(
            (datetime.fromisoformat(trade["closed_at"]) - datetime.fromisoformat(trade["opened_at"])).total_seconds() / 60,
            4,
        )
        current["cap_after"] = round(cap, 10)
    closed_ids = {item["id"] for item in closed}
    for trade in result:
        if trade["id"] not in closed_ids:
            trade["pnl"] = None
            trade["holding_minutes"] = None
            trade["cap_after"] = None
    return result


def max_drawdown(trades: list[dict[str, Any]], initial_cap: float) -> dict[str, float]:
    closed = [trade for trade in trades if trade.get("cap_after") is not None]
    closed.sort(key=lambda item: (item["closed_at"], item.get("created_at", ""), item["id"]))
    peak = float(initial_cap)
    maximum_amount = 0.0
    maximum_percent = 0.0
    for trade in closed:
        cap = float(trade["cap_after"])
        peak = max(peak, cap)
        amount = peak - cap
        percent = amount / peak * 100 if peak > 0 else 0.0
        if percent > maximum_percent or (percent == maximum_percent and amount > maximum_amount):
            maximum_amount = amount
            maximum_percent = percent
    return {"amount": round(maximum_amount, 10), "percent": round(maximum_percent, 10)}


class TradingJournalStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _default(self) -> dict[str, Any]:
        return {
            "settings": normalize_settings({}),
            "levels": [],
            "trades": [],
            "cash_flows": [],
            "daily_plans": {},
            "trading_stages": [],
        }

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._default()
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Không thể đọc trading journal: {error}") from error
        if not isinstance(value, dict):
            raise RuntimeError("File trading journal không đúng cấu trúc")
        value.setdefault("settings", normalize_settings({}))
        value.setdefault("levels", [])
        value.setdefault("trades", [])
        value.setdefault("cash_flows", [])
        value.setdefault("daily_plans", {})
        value.setdefault("trading_stages", [])
        return value

    def _write(self, value: dict[str, Any]) -> None:
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.path)

    def get_settings(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._read()["settings"])

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            data["settings"] = normalize_settings(payload)
            self._write(data)
            return deepcopy(data["settings"])

    def get_levels(self) -> list[dict[str, Any]]:
        with self._lock:
            return deepcopy(self._read()["levels"])

    def get_trading_stages(self) -> list[dict[str, Any]]:
        with self._lock:
            return deepcopy(self._read()["trading_stages"])

    def update_trading_stages(self, payload: Any) -> list[dict[str, Any]]:
        stages = normalize_trading_stages(payload)
        with self._lock:
            data = self._read()
            data["trading_stages"] = stages
            self._write(data)
            return deepcopy(stages)

    def list_daily_plans(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            plans = self._read()["daily_plans"]
            normalized = {}
            for plan_date, plan in sorted(plans.items()):
                if isinstance(plan, dict):
                    if "hourly_plans" in plan:
                        normalized[plan_date] = normalize_daily_plan(plan)
                    else:
                        normalized[plan_date] = {
                            "max_drawdown": plan.get("max_drawdown"),
                            "hourly_plans": [
                                {
                                    "id": "legacy-daily-target",
                                    "start_time": "",
                                    "end_time": "",
                                    "target": plan.get("expected_profit"),
                                    "max_drawdown": None,
                                    "max_trades": None,
                                    "max_concurrent_trades": None,
                                    "hourly_trade_limit": None,
                                    "allow_pyramiding": False,
                                    "strategy": "",
                                    "instruments": deepcopy(DEFAULT_SIZES),
                                }
                            ]
                            if plan.get("expected_profit") not in (None, "")
                            else [],
                        }
                else:
                    # Compatibility with the first daily-plan format, which
                    # stored only the expected profit as a number.
                    normalized[plan_date] = {
                        "max_drawdown": None,
                        "hourly_plans": [
                            {
                                "id": "legacy-daily-target",
                                "start_time": "",
                                "end_time": "",
                                "target": plan,
                                "max_drawdown": None,
                                "max_trades": None,
                                "max_concurrent_trades": None,
                                "hourly_trade_limit": None,
                                "allow_pyramiding": False,
                                "strategy": "",
                                "instruments": deepcopy(DEFAULT_SIZES),
                            }
                        ],
                    }
            return normalized

    def set_daily_plan(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Kế hoạch theo ngày phải là một object")
        plan_date = _date(payload.get("date"))
        plan = normalize_daily_plan(payload)
        with self._lock:
            data = self._read()
            data["daily_plans"][plan_date] = plan
            self._write(data)
            return {"date": plan_date, **plan}

    def delete_daily_plan(self, plan_date: str) -> bool:
        plan_date = _date(plan_date)
        with self._lock:
            data = self._read()
            if plan_date not in data["daily_plans"]:
                return False
            del data["daily_plans"][plan_date]
            self._write(data)
            return True

    def update_levels(self, payload: Any) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read()
            data["levels"] = normalize_levels(payload, data["levels"])
            self._write(data)
            return deepcopy(data["levels"])

    def list_trades(self) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            trades = enrich_trades(data["trades"], data["settings"]["initial_cap"], data["cash_flows"])
            trades.sort(key=lambda item: (item["opened_at"], item.get("created_at", "")), reverse=True)
            pnl = sum(item["pnl"] for item in trades if item.get("pnl") is not None)
            cash_flow_net = sum(item["amount"] if item["direction"] == "deposit" else -item["amount"] for item in data["cash_flows"])
            return {
                "trades": trades,
                "max_drawdown": max_drawdown(trades, data["settings"]["initial_cap"]),
                "cash_flow_net": round(cash_flow_net, 10),
                "current_cap": round(data["settings"]["initial_cap"] + cash_flow_net + pnl, 10),
            }

    def export_trades_csv(self) -> str:
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=TRADE_CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for trade in self.list_trades()["trades"]:
            writer.writerow({column: trade.get(column, "") for column in TRADE_CSV_COLUMNS})
        return output.getvalue()

    def import_trades_csv(self, content: str) -> dict[str, int]:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("File CSV không có dữ liệu")
        reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
        if not reader.fieldnames:
            raise ValueError("CSV thiếu dòng tiêu đề")
        normalized_fields = {field.strip() for field in reader.fieldnames if field}
        missing = sorted(TRADE_IMPORT_COLUMNS - normalized_fields)
        if missing:
            raise ValueError(f"CSV thiếu cột: {', '.join(missing)}")

        with self._lock:
            data = self._read()
            by_id = {trade.get("id"): trade for trade in data["trades"]}
            prepared: list[tuple[str | None, dict[str, Any]]] = []
            for row_number, row in enumerate(reader, start=2):
                if not any(str(value or "").strip() for value in row.values()):
                    continue
                payload = {column: row.get(column, "") for column in TRADE_IMPORT_COLUMNS}
                try:
                    existing_id = _text(row.get("id"), 80)
                    existing = by_id.get(existing_id) if existing_id else None
                    prepared.append((existing_id if existing else None, normalize_trade(payload, data["settings"], existing)))
                except ValueError as error:
                    raise ValueError(f"Dòng {row_number}: {error}") from error

            if not prepared:
                raise ValueError("CSV không có dòng lệnh hợp lệ")

            updated = 0
            imported = 0
            for existing_id, trade in prepared:
                if existing_id:
                    for index, existing in enumerate(data["trades"]):
                        if existing.get("id") == existing_id:
                            data["trades"][index] = trade
                            updated += 1
                            break
                else:
                    data["trades"].append(trade)
                    imported += 1
            self._write(data)
            return {"imported": imported, "updated": updated}

    def list_cash_flows(self) -> list[dict[str, Any]]:
        with self._lock:
            result = deepcopy(self._read()["cash_flows"])
            result.sort(key=lambda item: (item["occurred_at"], item.get("created_at", ""), item["id"]), reverse=True)
            return result

    def create_cash_flow(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            item = normalize_cash_flow(payload)
            data["cash_flows"].append(item)
            self._write(data)
            return deepcopy(item)

    def update_cash_flow(self, cash_flow_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            data = self._read()
            for index, existing in enumerate(data["cash_flows"]):
                if existing.get("id") == cash_flow_id:
                    item = normalize_cash_flow(payload, existing)
                    data["cash_flows"][index] = item
                    self._write(data)
                    return deepcopy(item)
            return None

    def delete_cash_flow(self, cash_flow_id: str) -> bool:
        with self._lock:
            data = self._read()
            filtered = [item for item in data["cash_flows"] if item.get("id") != cash_flow_id]
            if len(filtered) == len(data["cash_flows"]):
                return False
            data["cash_flows"] = filtered
            self._write(data)
            return True

    def create_trade(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            trade = normalize_trade(payload, data["settings"])
            data["trades"].append(trade)
            self._write(data)
            return deepcopy(trade)

    def update_trade(self, trade_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            data = self._read()
            for index, existing in enumerate(data["trades"]):
                if existing.get("id") == trade_id:
                    trade = normalize_trade(payload, data["settings"], existing)
                    data["trades"][index] = trade
                    self._write(data)
                    return deepcopy(trade)
            return None

    def delete_trade(self, trade_id: str) -> bool:
        with self._lock:
            data = self._read()
            filtered = [trade for trade in data["trades"] if trade.get("id") != trade_id]
            if len(filtered) == len(data["trades"]):
                return False
            data["trades"] = filtered
            self._write(data)
            return True

    def delete_all_trades(self) -> int:
        with self._lock:
            data = self._read()
            count = len(data["trades"])
            if count:
                data["trades"] = []
                self._write(data)
            return count

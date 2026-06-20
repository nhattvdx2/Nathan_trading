from __future__ import annotations

import json
import os
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


VALID_DIRECTIONS = {"buy", "sell", "both", "wait"}
VALID_STATUSES = {"draft", "waiting", "active", "completed", "cancelled"}
VALID_TRENDS = {"bullish", "bearish", "sideways", "unclear"}
VALID_RESULTS = {"", "win", "loss", "breakeven", "skipped"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: Any, maximum: int = 5000) -> str:
    return str(value or "").strip()[:maximum]


def _number(value: Any, minimum: float = 0, maximum: float = 1_000_000_000) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Giá trị số không hợp lệ: {value}") from error
    if not minimum <= number <= maximum:
        raise ValueError(f"Giá trị phải nằm trong khoảng {minimum}–{maximum}")
    return number


def _choice(value: Any, choices: set[str], default: str) -> str:
    normalized = _text(value, 30).lower() or default
    if normalized not in choices:
        raise ValueError(f"Giá trị không hợp lệ: {normalized}")
    return normalized


def normalize_plan(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Dữ liệu kế hoạch phải là một object")
    title = _text(payload.get("title"), 160)
    if not title:
        raise ValueError("Tên kế hoạch là bắt buộc")

    scenarios = []
    for raw in payload.get("scenarios", [])[:10]:
        if not isinstance(raw, dict):
            continue
        take_profits = []
        for target in raw.get("take_profits", [])[:5]:
            value = _number(target)
            if value is not None:
                take_profits.append(value)
        scenarios.append(
            {
                "id": _text(raw.get("id"), 80) or str(uuid.uuid4()),
                "name": _text(raw.get("name"), 120) or f"Kịch bản {len(scenarios) + 1}",
                "trigger": _text(raw.get("trigger")),
                "entry": _number(raw.get("entry")),
                "stop_loss": _number(raw.get("stop_loss")),
                "take_profits": take_profits,
                "invalidation": _text(raw.get("invalidation")),
                "management_notes": _text(raw.get("management_notes")),
            }
        )

    checklist = []
    for raw in payload.get("checklist", [])[:30]:
        if not isinstance(raw, dict):
            continue
        label = _text(raw.get("label"), 240)
        if label:
            checklist.append(
                {
                    "id": _text(raw.get("id"), 80) or str(uuid.uuid4()),
                    "label": label,
                    "checked": bool(raw.get("checked")),
                }
            )

    risk_raw = payload.get("risk") if isinstance(payload.get("risk"), dict) else {}
    result_raw = payload.get("result") if isinstance(payload.get("result"), dict) else {}
    created_at = existing.get("created_at") if existing else _now()
    plan = {
        "id": existing.get("id") if existing else str(uuid.uuid4()),
        "title": title,
        "symbol": "XAUUSD",
        "direction": _choice(payload.get("direction"), VALID_DIRECTIONS, "wait"),
        "analysis_timeframe": _text(payload.get("analysis_timeframe"), 20),
        "entry_timeframe": _text(payload.get("entry_timeframe"), 20),
        "status": _choice(payload.get("status"), VALID_STATUSES, "draft"),
        "trend": _choice(payload.get("trend"), VALID_TRENDS, "unclear"),
        "market_context": _text(payload.get("market_context")),
        "key_levels": _text(payload.get("key_levels")),
        "news_notes": _text(payload.get("news_notes")),
        "chart_image_url": _text(payload.get("chart_image_url"), 1000),
        "scenarios": scenarios,
        "risk": {
            "account_balance": _number(risk_raw.get("account_balance")),
            "risk_percent": _number(risk_raw.get("risk_percent"), 0, 100),
            "max_daily_loss": _number(risk_raw.get("max_daily_loss")),
            "max_trades": int(_number(risk_raw.get("max_trades"), 0, 100) or 0),
            "contract_size": _number(risk_raw.get("contract_size"), 0.000001) or 100.0,
        },
        "checklist": checklist,
        "result": {
            "outcome": _choice(result_raw.get("outcome"), VALID_RESULTS, ""),
            "r_multiple": _number(result_raw.get("r_multiple"), -1000, 1000),
            "followed_plan": bool(result_raw.get("followed_plan")),
            "lessons": _text(result_raw.get("lessons")),
        },
        "created_at": created_at,
        "updated_at": _now(),
    }
    return plan


class TradingPlanStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Không thể đọc dữ liệu trading plan: {error}") from error
        if not isinstance(value, list):
            raise RuntimeError("File trading plan không đúng cấu trúc")
        return value

    def _write(self, plans: list[dict[str, Any]]) -> None:
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(plans, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(temporary, self.path)

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return deepcopy(sorted(self._read(), key=lambda item: item.get("updated_at", ""), reverse=True))

    def get(self, plan_id: str) -> dict[str, Any] | None:
        with self._lock:
            return deepcopy(next((item for item in self._read() if item.get("id") == plan_id), None))

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            plans = self._read()
            plan = normalize_plan(payload)
            plans.append(plan)
            self._write(plans)
            return deepcopy(plan)

    def update(self, plan_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            plans = self._read()
            for index, existing in enumerate(plans):
                if existing.get("id") == plan_id:
                    plan = normalize_plan(payload, existing)
                    plans[index] = plan
                    self._write(plans)
                    return deepcopy(plan)
            return None

    def delete(self, plan_id: str) -> bool:
        with self._lock:
            plans = self._read()
            filtered = [item for item in plans if item.get("id") != plan_id]
            if len(filtered) == len(plans):
                return False
            self._write(filtered)
            return True

    def duplicate(self, plan_id: str) -> dict[str, Any] | None:
        with self._lock:
            plans = self._read()
            existing = next((item for item in plans if item.get("id") == plan_id), None)
            if not existing:
                return None
            payload = deepcopy(existing)
            payload["title"] = f"{payload.get('title', 'Kế hoạch')} (bản sao)"
            payload["status"] = "draft"
            plan = normalize_plan(payload)
            plans.append(plan)
            self._write(plans)
            return deepcopy(plan)

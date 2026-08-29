"""settings — docs/api-settings.html.

Cơ sở dữ liệu không kiểm được kiểu ở đây (value_json là TEXT). Bù lại bằng
cách kiểm ở đây, và giữ danh sách khoá hợp lệ, kiểu và mặc định ở đúng một
chỗ: SPEC bên dưới.
"""

from __future__ import annotations

import json
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.errors import AppError
from app.repositories import settings_repo

DEFAULTS: dict[str, object] = {
    "locale": "vi",
    "timezone": "Asia/Ho_Chi_Minh",
    "theme": "dark",
    "accent": "#2F6BFF",
    "riskPerTrade": 0.015,
    "targetRr": 2,
    "improvementNote": None,
}

# camelCase (hình dạng API) -> snake_case (tên trường Pydantic của SettingsPatch)
FIELD_TO_KEY = {
    "locale": "locale",
    "timezone": "timezone",
    "theme": "theme",
    "accent": "accent",
    "risk_per_trade": "riskPerTrade",
    "target_rr": "targetRr",
    "improvement_note": "improvementNote",
}


def _validate_timezone(value: str) -> None:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as error:
        raise AppError(
            "validation_failed", 422, field="timezone",
            message=f"unknown timezone {value!r}",
        ) from error


def get_all(conn: sqlite3.Connection, user_id: str) -> dict[str, object]:
    """LUÔN đủ bảy khoá: trộn giá trị đọc được lên trên bộ mặc định."""
    stored = settings_repo.get_all(conn, user_id)
    result = dict(DEFAULTS)
    for key, raw in stored.items():
        if key in result:
            result[key] = json.loads(raw)
    return result


def to_api_shape(values: dict[str, object]) -> dict[str, object]:
    return {
        "locale": values["locale"],
        "timezone": values["timezone"],
        "theme": values["theme"],
        "accent": values["accent"],
        "riskPerTrade": values["riskPerTrade"],
        "targetRr": values["targetRr"],
        "improvementNote": values["improvementNote"],
    }


def update(conn: sqlite3.Connection, user_id: str, patch_fields: dict, now: str) -> dict[str, object]:
    """`patch_fields` là model_dump(exclude_unset=True) của SettingsPatch —
    snake_case, chỉ chứa trường có mặt trong body.

    `improvement_note` rỗng/toàn khoảng trắng được chuẩn hoá về `None` trước
    khi lưu — chuỗi rỗng và "chưa có góp ý nào" là cùng một trạng thái, không
    cần phân biệt ở tầng lưu trữ.
    """
    for field_name, value in patch_fields.items():
        api_key = FIELD_TO_KEY[field_name]
        if api_key == "timezone":
            _validate_timezone(str(value))
        if api_key == "improvementNote" and isinstance(value, str):
            value = value.strip() or None
        settings_repo.upsert(conn, user_id, api_key, json.dumps(value), now)
    return get_all(conn, user_id)

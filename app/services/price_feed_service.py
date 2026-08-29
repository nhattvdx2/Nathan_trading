"""Làm mới quotes.mid của XAU/USD khi bị đọc — thay nhập tay bằng giá provider
khi có (xem app/providers/price.py). Không chạy nền, không cron: mỗi lần một
request thực sự cần quotes.mid để tính lãi lỗ trôi (vốn hiện có, lệnh đang mở)
mới gọi, và chỉ gọi khi báo giá đang thiếu hoặc cũ hơn REFRESH_AFTER_SECONDS —
trừ khi `force=True` (nút "Làm mới" bấm tay ở FE), lúc đó bỏ qua ngưỡng này vì
đây là yêu cầu tường minh của người dùng, không phải poll nền.

`price_provider=None` (mặc định ở mọi service gọi hàm này) hoặc provider đang
tắt/lỗi mạng đều là no-op — request luôn tiếp tục dùng báo giá đang có, không
bao giờ vì nguồn ngoài sập mà hỏng response.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.core.i18n import iso_utc, parse_iso
from app.repositories import symbol_repo

XAUUSD_CODE = "XAU/USD"
REFRESH_AFTER_SECONDS = 20


def ensure_fresh_xauusd_quote(
    conn: sqlite3.Connection, price_provider, now: datetime, *, force: bool = False,
) -> None:
    if price_provider is None:
        return

    if not force:
        row = symbol_repo.get_quote(conn, XAUUSD_CODE)
        if row is not None:
            age = (now - parse_iso(row["updated_at"])).total_seconds()
            if age <= REFRESH_AFTER_SECONDS:
                return

    mid = price_provider.fetch_xauusd_mid()
    if mid is None:
        return

    symbol_repo.upsert_quote(
        conn, symbol_code=XAUUSD_CODE, bid=None, ask=None, mid=mid, source="oanda_xauusd", now=iso_utc(now),
    )

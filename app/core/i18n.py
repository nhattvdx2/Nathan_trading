"""Ngôn ngữ, múi giờ và quy đổi biên ngày.

Server không dịch nhãn giao diện — đó là việc của Transloco phía client. Ở đây
chỉ có: chọn locale từ Accept-Language, chọn vùng thời gian từ X-Timezone, và
quy đổi biên ngày một lần cho mọi endpoint có from/to.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SUPPORTED_LOCALES = ("vi", "en")
DEFAULT_LOCALE = "vi"
UTC = ZoneInfo("UTC")


def pick_locale(accept_language: str | None) -> str:
    """`vi-VN,vi;q=0.9,en;q=0.8` -> `vi`.

    So khớp theo tiền tố, lấy thẻ đầu tiên khớp danh sách hỗ trợ. Với hai ngôn
    ngữ thì mười dòng đủ và đọc được — không cần thư viện đàm phán nội dung.
    """
    if not accept_language:
        return DEFAULT_LOCALE
    for part in accept_language.split(","):
        tag = part.split(";")[0].strip().lower()
        if not tag:
            continue
        prefix = tag.split("-")[0]
        if prefix in SUPPORTED_LOCALES:
            return prefix
    return DEFAULT_LOCALE


def pick_timezone(header: str | None) -> ZoneInfo:
    if not header:
        return UTC
    try:
        return ZoneInfo(header.strip())
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return UTC


def iso_utc(value: datetime) -> str:
    """ISO 8601 UTC với hậu tố Z, giây nguyên — dạng lưu và dạng trả về."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(value: str) -> datetime:
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def day_bounds(day: date, tz: ZoneInfo) -> tuple[str, str]:
    """Biên UTC của một ngày địa phương. Biên phải MỞ: [start, end)."""
    start = datetime.combine(day, time.min, tz)
    return iso_utc(start), iso_utc(start + timedelta(days=1))


def local_day(moment: datetime, tz: ZoneInfo) -> date:
    return moment.astimezone(tz).date()


def range_bounds(
    from_day: date | None, to_day: date | None, tz: ZoneInfo, *, default_days: int, today: date
) -> tuple[str, str]:
    """Quy đổi from/to của người dùng thành cặp mốc UTC.

    `to` là biên phải mở tính theo ngày: `to=2026-08-31` bao trọn ngày 31.
    Thiếu cả hai thì lấy `default_days` ngày gần nhất.
    """
    end_day = to_day or today
    start_day = from_day or (end_day - timedelta(days=default_days - 1))
    start, _ = day_bounds(start_day, tz)
    _, end = day_bounds(end_day, tz)
    return start, end


def tz_offset_modifier(tz: ZoneInfo, at: datetime) -> str:
    """Độ lệch dạng '+07:00' để truyền vào strftime của SQLite.

    Hạn chế đã biết: đây là một hằng số cho cả kỳ báo cáo, nên vùng có giờ mùa hè
    sẽ lệch một giờ ở nửa kỳ. Asia/Ho_Chi_Minh không có giờ mùa hè nên hiện tại
    không ảnh hưởng. Sang PostgreSQL thì `AT TIME ZONE` giải quyết triệt để.
    """
    offset = at.astimezone(tz).utcoffset() or timedelta(0)
    total_minutes = int(offset.total_seconds() // 60)
    sign = "+" if total_minutes >= 0 else "-"
    total_minutes = abs(total_minutes)
    return f"{sign}{total_minutes // 60:02d}:{total_minutes % 60:02d}"

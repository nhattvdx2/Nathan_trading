"""Bộ đếm giới hạn tần suất, giữ trong bộ nhớ tiến trình.

Một tiến trình, một người dùng mỗi phiên: một dict có khoá kèm mốc thời gian là
đủ. Khi chạy nhiều tiến trình uvicorn thì bộ đếm này RÒ — mỗi tiến trình đếm
riêng và ngưỡng thật thành 5xN. Đó là lúc chuyển sang Redis, không phải trước đó.
Cùng lý do, file unit systemd cố định một worker.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class _Bucket:
    hits: list[float] = field(default_factory=list)


class RateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def check(self, key: str, *, limit: int, window_seconds: int, now: float) -> int:
        """Trả về số giây phải chờ; 0 nghĩa là còn lượt."""
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return 0
            fresh = [hit for hit in bucket.hits if now - hit < window_seconds]
            bucket.hits = fresh
            if len(fresh) < limit:
                return 0
            return max(1, int(window_seconds - (now - fresh[0])))

    def hit(self, key: str, *, window_seconds: int, now: float) -> None:
        with self._lock:
            bucket = self._buckets.setdefault(key, _Bucket())
            bucket.hits = [h for h in bucket.hits if now - h < window_seconds]
            bucket.hits.append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


# Ba giới hạn của hệ thống — xem bảng trong docs/tong-quan-backend.html
LOGIN_LIMIT = 5
LOGIN_WINDOW = 15 * 60
AI_REFRESH_LIMIT = 1
AI_REFRESH_WINDOW = 60

limiter = RateLimiter()

"""Provider giá XAU/USD giao ngay — tham chiếu cho lệnh vàng đang mở, cùng loại
giá với OANDA:XAUUSD trên TradingView (https://vn.tradingview.com/chart/TcgyHKS2/).

Nguồn miễn phí, không cần khoá API. `enabled=False` (mặc định khi thiếu
QUOTE_FEED_ENABLED trong env) thì không bao giờ gọi mạng — giữ test/máy dev
hermetic, xem app/config.py. Lỗi mạng/timeout không ném ra ngoài, trả None —
nơi gọi tự quyết định giữ báo giá cũ, xem app/services/price_feed_service.py.
"""

from __future__ import annotations

import json
from urllib.request import Request, urlopen

GOLD_SPOT_URL = "https://api.gold-api.com/price/XAU"
USER_AGENT = "meridian-journal/1.0 (+https://github.com/nhatdx)"


class PriceProvider:
    def __init__(self, *, enabled: bool = False, timeout: float = 3.0) -> None:
        self.enabled = enabled
        self.timeout = timeout

    def fetch_xauusd_mid(self) -> float | None:
        if not self.enabled:
            return None
        try:
            request = Request(GOLD_SPOT_URL, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
            price = payload.get("price")
            return float(price) if price is not None else None
        except Exception:
            return None

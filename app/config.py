"""Cấu hình đọc từ biến môi trường, đúng một lần lúc import.

`jwt_secret` không có giá trị mặc định: thiếu nó thì `Settings()` ném
ValidationError và ứng dụng không khởi động. Một mặc định kiểu "change-me" sẽ
theo lên production ở đâu đó, và khi đó ai cũng ký được token cho bất kỳ tài
khoản nào.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- bắt buộc ---
    jwt_secret: str

    # --- cơ sở dữ liệu ---
    db_path: str = "state/meridian.sqlite3"

    # --- HTTP ---
    cookie_secure: bool = True
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:4200"]
    access_token_ttl: int = 900
    refresh_token_ttl: int = 2_592_000

    # --- nhà cung cấp bên ngoài ---
    alpha_vantage_api_key: str = ""
    ai_api_key: str = ""
    ai_model: str = "deepseek-chat"
    ai_api_url: str = "https://api.deepseek.com/chat/completions"
    translation_api_key: str = ""
    translation_model: str = "deepseek-chat"
    economic_calendar_api_url: str = (
        "https://tapchiphowall.com/api/market-calendar/economic-calendar-week"
    )
    provider_timeout: float = 15.0
    ai_timeout: float = 20.0
    xau_ai_timeout: float = 90.0
    xau_poll_enabled: bool = True

    # Báo giá XAU/USD tự động (thay nhập tay) — nguồn miễn phí, không cần khoá,
    # nên mặc định TẮT: bật rõ ràng qua env, không để test/máy dev vô tình gọi
    # mạng thật. Xem app/services/price_feed_service.py.
    quote_feed_enabled: bool = False
    quote_timeout: float = 3.0

    news_retention_days: int = 90

    # "Tin nóng" — poll NỀN (không phải refresh-theo-yêu-cầu như news/calendar
    # ở trên), mặc định TẮT vì lý do giống quote_feed_enabled: không để test/
    # máy dev vô tình gọi mạng thật mỗi HOT_NEWS_POLL_INTERVAL_SECONDS giây.
    # Bật rõ ràng qua env ở production. Xem app/main.py lifespan.
    hot_news_poll_enabled: bool = False
    hot_news_poll_interval_seconds: float = 20.0
    hot_news_source_url: str = "https://tapchiphowall.com/market-updates"
    hot_news_retention_days: int = 7

    log_level: str = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """CORS_ORIGINS đi qua môi trường dưới dạng chuỗi ngăn cách bằng dấu phẩy."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("jwt_secret")
    @classmethod
    def _secret_long_enough(cls, value: str) -> str:
        if len(value) < 16:
            raise ValueError("JWT_SECRET quá ngắn — dùng ít nhất 32 byte ngẫu nhiên")
        return value


def load_settings() -> Settings:
    """Đọc cấu hình mới. Test gọi hàm này sau khi đã đổi biến môi trường."""
    return Settings()  # type: ignore[call-arg]

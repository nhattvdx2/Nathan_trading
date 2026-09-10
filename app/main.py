"""Tạo FastAPI app, gắn middleware, gắn router, chạy migration lúc khởi động.

`create_app()` — không phải một app module-level — để test có thể tạo một
instance mới sau khi đã đổi biến môi trường (DB_PATH, JWT_SECRET) cho từng
test riêng.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.config import Settings, load_settings
from app.core.errors import register_error_handlers
from app.core.ratelimit import RateLimiter
from app.core.request_ctx import RequestIdMiddleware
from app.core.security import utcnow
from app.db.connection import connect
from app.db.migrate import migrate
from app.providers.bundle import build_providers
from app.providers.hot_news import HotNewsProvider
from app.services import hot_news_service

logger = logging.getLogger(__name__)


async def _hot_news_poll_loop(settings: Settings, provider: HotNewsProvider) -> None:
    """Vòng lặp poll tin nóng — các nội dung (báo giá, tin
    tức chung, lịch kinh tế) đều làm mới theo yêu cầu (đọc-lười hoặc nút bấm
    tay), xem app/services/price_feed_service.py và app/services/
    market_service.py. Nến XAU có lịch lưu riêng mỗi 4 giờ. Cần luôn sẵn tin mới
    nhất cho MỌI người xem mà không đợi ai chủ động làm mới.

    Một kết nối DB riêng mỗi lượt (mở/đóng ngay trong lượt đó), giống
    `get_db` mở/đóng theo từng request — không giữ một kết nối sống suốt đời
    tiến trình. Lỗi bất kỳ (mạng, DB) bị nuốt và ghi log: một lượt lỗi không
    được phép làm chết cả vòng lặp, lượt sau cứ thử lại bình thường.
    """
    while True:
        try:
            conn = connect(settings.db_path)
            try:
                await hot_news_service.poll_once(
                    conn, provider, now=utcnow(), retention_days=settings.hot_news_retention_days,
                )
            finally:
                conn.close()
        except Exception:
            logger.exception("hot_news poll thất bại")
        await asyncio.sleep(settings.hot_news_poll_interval_seconds)


async def _xau_poll_loop(provider) -> None:
    while True:
        try:
            await asyncio.to_thread(provider.sync_due, utcnow())
        except Exception:
            logger.exception('XAU candle sync failed')
        # The persisted sync timestamp enforces the four-hour fetch interval.
        await asyncio.sleep(60)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(settings.db_path)
        try:
            migrate(conn)
        finally:
            conn.close()

        poll_task: asyncio.Task | None = None
        if settings.hot_news_poll_enabled:
            poll_task = asyncio.create_task(_hot_news_poll_loop(settings, app.state.providers.hot_news))

        from app.providers.bybit_xau import BybitXauProvider
        xau_task = (asyncio.create_task(_xau_poll_loop(app.state.providers.xau))
                    if settings.xau_poll_enabled and isinstance(app.state.providers.xau, BybitXauProvider) else None)

        yield

        if xau_task is not None:
            xau_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await xau_task

        if poll_task is not None:
            poll_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await poll_task

    app = FastAPI(title="Meridian Journal API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.limiter = RateLimiter()
    app.state.providers = build_providers(settings)

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)
    app.include_router(api_router)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


# Chạy bằng: uvicorn app.main:create_app --factory
#
# KHÔNG xây một `app = create_app()` ở top-level module: import module này
# (kể cả gián tiếp, qua test) sẽ chạy load_settings() ngay lập tức bằng bất kỳ
# biến môi trường nào đang có tại thời điểm import đầu tiên — và vì Python
# cache module, mọi lần import sau đó (kể cả sau khi test fixture đã đổi
# DB_PATH/JWT_SECRET) đều nhận lại đúng instance cũ. --factory gọi create_app()
# mới mỗi lần cần, đúng với cách conftest.py dựng app riêng cho từng test.

"""Tạo FastAPI app, gắn middleware, gắn router, chạy migration lúc khởi động.

`create_app()` — không phải một app module-level — để test có thể tạo một
instance mới sau khi đã đổi biến môi trường (DB_PATH, JWT_SECRET) cho từng
test riêng.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.config import Settings, load_settings
from app.core.errors import register_error_handlers
from app.core.ratelimit import RateLimiter
from app.core.request_ctx import RequestIdMiddleware
from app.db.connection import connect
from app.db.migrate import migrate
from app.providers.bundle import build_providers


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(settings.db_path)
        try:
            migrate(conn)
        finally:
            conn.close()
        yield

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

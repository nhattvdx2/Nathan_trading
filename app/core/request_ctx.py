"""X-Request-Id: sinh một lần mỗi request, đi vào log và vào envelope lỗi."""

from __future__ import annotations

import uuid
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_request_id: ContextVar[str] = ContextVar("request_id", default="")

HEADER = "X-Request-Id"


def current_request_id() -> str:
    return _request_id.get()


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Nhận lại id của client nếu có, không thì sinh mới; trả về trong header.

    Client hiện id này ở màn hình lỗi để người dùng đọc cho người trực log, nên
    nó phải xuất hiện cả trong response thành công lẫn response lỗi.
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        incoming = request.headers.get(HEADER, "").strip()
        request_id = incoming[:64] or uuid.uuid4().hex
        token = _request_id.set(request_id)
        try:
            response = await call_next(request)
        finally:
            _request_id.reset(token)
        response.headers[HEADER] = request_id
        return response

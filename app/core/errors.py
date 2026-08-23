"""Envelope lỗi và ba handler đăng ký ở main.

Không nơi nào khác được trả JSON lỗi trực tiếp: service ném `AppError`, handler
dịch nó thành envelope. `message` chỉ để đọc log — luôn tiếng Anh, luôn chứa giá
trị thật, không bao giờ chứa mật khẩu, token hay mã băm.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.request_ctx import current_request_id

log = logging.getLogger("app.errors")


@dataclass(frozen=True)
class ErrorDetail:
    field: str | None
    code: str
    params: dict[str, Any] = field(default_factory=dict)


class AppError(Exception):
    """Lỗi nghiệp vụ có mã. `status` là mã HTTP sẽ trả về."""

    def __init__(
        self,
        code: str,
        status: int,
        *,
        message: str = "",
        field: str | None = None,
        params: dict[str, Any] | None = None,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message or code)
        self.code = code
        self.status = status
        self.message = message
        self.field = field
        self.params = params or {}
        self.details = details or []


def error_body(
    code: str,
    *,
    message: str = "",
    field: str | None = None,
    params: dict[str, Any] | None = None,
    details: list[ErrorDetail] | None = None,
    request_id: str = "",
) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "requestId": request_id}
    if message:
        body["message"] = message
    if field:
        body["field"] = field
    if params:
        body["params"] = params
    if details:
        body["details"] = [
            {"field": d.field, "code": d.code, "params": d.params} for d in details
        ]
    return {"error": body}


def _to_camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(word.capitalize() for word in rest)


def _field_path(loc: tuple[Any, ...]) -> str | None:
    """Đổi `('body', 'end_capital')` thành `endCapital`.

    Front-end dùng giá trị này để gọi `form.get(field)`, mà tên control bên đó là
    camelCase. Bỏ phần tử đầu (`body`/`query`) vì nó không phải tên trường.
    """
    parts = [str(item) for item in loc if item not in ("body", "query", "path", "header")]
    if not parts:
        return None
    return ".".join(_to_camel(part) if isinstance(part, str) else str(part) for part in parts)


_PYDANTIC_CODE = {
    "missing": "field_required",
    "string_too_long": "value_too_long",
    "string_too_short": "value_too_short",
    "greater_than": "value_out_of_range",
    "greater_than_equal": "value_out_of_range",
    "less_than": "value_out_of_range",
    "less_than_equal": "value_out_of_range",
    "string_pattern_mismatch": "value_invalid_format",
}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        request_id = current_request_id()
        if exc.status >= 500:
            log.error("%s %s -> %s: %s", request.method, request.url.path, exc.code, exc.message)
        else:
            log.info("%s %s -> %s: %s", request.method, request.url.path, exc.code, exc.message)
        return JSONResponse(
            status_code=exc.status,
            content=error_body(
                exc.code,
                message=exc.message,
                field=exc.field,
                params=exc.params,
                details=exc.details,
                request_id=request_id,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Gom hết lỗi rồi mới trả, không dừng ở lỗi đầu tiên: người dùng vừa nhập
        # mười tám trường, bắt sửa từng lỗi một qua sáu lần gửi là cách chắc chắn
        # nhất để họ bỏ dở.
        details: list[ErrorDetail] = []
        for raw in exc.errors():
            kind = str(raw.get("type", ""))
            ctx = {
                key: value
                for key, value in (raw.get("ctx") or {}).items()
                if isinstance(value, (int, float, str, bool))
            }
            details.append(
                ErrorDetail(
                    field=_field_path(tuple(raw.get("loc", ()))),
                    code=_PYDANTIC_CODE.get(kind, kind or "value_invalid"),
                    params=ctx,
                )
            )
        return JSONResponse(
            status_code=422,
            content=error_body(
                "validation_failed",
                message=f"{len(details)} field(s) rejected",
                details=details,
                request_id=current_request_id(),
            ),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        request_id = current_request_id()
        # Stack đầy đủ vào log, mã và requestId ra ngoài. Chi tiết ngoại lệ nói
        # cho kẻ tấn công biết lược đồ và không nói cho người dùng biết gì cả.
        log.exception("unhandled error on %s %s [%s]", request.method, request.url.path, request_id)
        return JSONResponse(
            status_code=500,
            content=error_body("internal_error", request_id=request_id),
        )

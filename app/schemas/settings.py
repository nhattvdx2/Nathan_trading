from __future__ import annotations

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel


class SettingsOut(ApiModel):
    """LUÔN đủ sáu khoá.

    Bảng settings chỉ chứa khoá người dùng đã từng đổi; service trộn giá trị đọc
    được lên trên bộ mặc định. Không bao giờ trả null cho một khoá tuỳ chọn —
    client sẽ phải viết sáu nhánh phòng hờ.
    """

    locale: str
    timezone: str
    theme: str
    accent: str
    risk_per_trade: float
    target_rr: float


class SettingsPatch(StrictApiModel):
    """Cập nhật từng phần: trường vắng mặt nghĩa là KHÔNG ĐỔI, không phải xoá."""

    locale: str | None = Field(default=None, pattern=r"^(vi|en)$")
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    theme: str | None = Field(default=None, pattern=r"^(dark|light)$")
    accent: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    risk_per_trade: float | None = Field(default=None, gt=0, le=0.1)
    target_rr: float | None = Field(default=None, gt=0, le=20)

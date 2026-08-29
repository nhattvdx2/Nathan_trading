from __future__ import annotations

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel


class SettingsOut(ApiModel):
    """LUÔN đủ bảy khoá.

    Bảng settings chỉ chứa khoá người dùng đã từng đổi; service trộn giá trị đọc
    được lên trên bộ mặc định. Không bao giờ trả null cho một khoá tuỳ chọn —
    client sẽ phải viết sáu nhánh phòng hờ. Ngoại lệ duy nhất là
    `improvement_note`: bản chất của nó là "có nội dung hay không", nên `null`
    chính là giá trị hợp lệ (chưa có góp ý nào), không phải lỗi thiếu dữ liệu.
    """

    locale: str
    timezone: str
    theme: str
    accent: str
    risk_per_trade: float
    target_rr: float
    improvement_note: str | None


class SettingsPatch(StrictApiModel):
    """Cập nhật từng phần: trường vắng mặt nghĩa là KHÔNG ĐỔI, không phải xoá.

    `improvement_note` là ngoại lệ: gửi `null` (hoặc chuỗi rỗng) nghĩa là XOÁ
    góp ý — đây là cách duy nhất để xoá, vì trường vắng mặt đã có nghĩa khác.
    """

    locale: str | None = Field(default=None, pattern=r"^(vi|en)$")
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    theme: str | None = Field(default=None, pattern=r"^(dark|light)$")
    accent: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    risk_per_trade: float | None = Field(default=None, gt=0, le=0.1)
    target_rr: float | None = Field(default=None, gt=0, le=20)
    improvement_note: str | None = Field(default=None, max_length=2000)

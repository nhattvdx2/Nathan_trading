from __future__ import annotations

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel
from app.schemas.settings import SettingsOut


class LoginIn(StrictApiModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class ChangePasswordIn(StrictApiModel):
    # confirmNewPassword chỉ kiểm ở client, KHÔNG gửi lên.
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


class UserOut(ApiModel):
    id: str
    email: str
    display_name: str
    is_demo: bool


class AccountBrief(ApiModel):
    id: str
    name: str
    base_currency: str


class SelectAccountIn(StrictApiModel):
    account_id: str = Field(min_length=1)


class SessionOut(ApiModel):
    """Hình dạng chung của login và refresh.

    Client dùng /auth/refresh lúc khởi động để khôi phục phiên, nên nó phải trả
    đủ mọi thứ mà đăng nhập trả — kể cả settings, để không nháy giao diện sáng
    rồi mới chuyển tối.
    """

    access_token: str
    expires_in: int
    user: UserOut
    account: AccountBrief
    settings: SettingsOut


__all__ = [
    "AccountBrief",
    "ChangePasswordIn",
    "LoginIn",
    "SelectAccountIn",
    "SessionOut",
    "UserOut",
]

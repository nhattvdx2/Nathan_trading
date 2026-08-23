"""Lớp cha của mọi schema — chỗ duy nhất đổi snake_case sang camelCase.

Cột trong cơ sở dữ liệu dùng snake_case; JSON trả về dùng camelCase. Trường
`field` trong lỗi validate cũng phải camelCase vì front-end dùng nó để gọi
`form.get(field)`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


def to_camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(word.capitalize() for word in rest)


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class StrictApiModel(ApiModel):
    """Dùng cho request body: khoá lạ bị TỪ CHỐI, không bỏ qua im lặng.

    Bỏ qua im lặng thì một lỗi gõ sai tên trường ở client trở thành "nút không
    hoạt động" mà không ai hiểu vì sao.
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
        extra="forbid",
    )

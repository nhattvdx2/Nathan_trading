"""Một chỗ duy nhất tính tiền và P&L.

Ba màn hình cùng hiện lãi lỗ và ba chỗ đó phải ra cùng một con số, nên mọi công
thức nằm ở đây chứ không rải ra service.

Quy ước quan trọng nhất của hệ thống: `trades.pnl` là số **gộp** (chưa cộng phí),
`trades.fee` đứng riêng (số ký hiệu — âm nghĩa là chi phí, dương nghĩa là được
hoàn/thưởng), và **mọi giá trị tổng hợp đều là ròng** — `pnl + fee`. Đúng cho
vốn hiện có, tổng lãi lỗ ở Lịch sử, bốn thẻ ở Báo cáo và tiến độ kế hoạch.
Không có ngoại lệ.
"""

from __future__ import annotations

MONEY_DIGITS = 2
RATIO_DIGITS = 4


def money(value: float | int | None) -> float:
    """Làm tròn ngay trước khi trả về, không làm tròn giữa chừng khi cộng dồn."""
    return round(float(value or 0.0), MONEY_DIGITS)


def ratio(numerator: float | int | None, denominator: float | int | None) -> float | None:
    """Tỷ lệ đã chia sẵn ở server.

    Mẫu số bằng 0 trả `None`, không trả 0: "chưa có lệnh nào" khác "thắng 0%".
    Client chỉ nhân 100 và định dạng — hai nơi cùng chia sẽ lệch nhau ở cách làm
    tròn.
    """
    if not denominator:
        return None
    return round(float(numerator or 0.0) / float(denominator), RATIO_DIGITS)


def direction_sign(direction: str) -> int:
    return 1 if direction == "buy" else -1


def realized_pnl(
    direction: str, open_price: float, close_price: float, size: float, contract_size: float
) -> float:
    """P&L đã chốt — tính một lần tại thời điểm đóng lệnh, ghi vào trades.pnl.

    `contract_size` lấy từ hàng lệnh (đã chụp lúc mở), không join sang symbols:
    nhà môi giới đổi quy cách hợp đồng thì lịch sử cũ vẫn phải tính đúng.
    """
    return money(direction_sign(direction) * (close_price - open_price) * size * contract_size)


def floating_pnl(
    direction: str, open_price: float, quote_mid: float, size: float, contract_size: float
) -> float:
    """P&L trôi của lệnh đang mở — KHÔNG lưu, tính lại mỗi lần đọc từ quotes.mid."""
    return money(direction_sign(direction) * (quote_mid - open_price) * size * contract_size)


def notional(open_price: float, size: float, contract_size: float) -> float:
    """Khối lượng quy tiền, tính theo giá VÀO lệnh.

    Tính theo giá ra thì con số đổi tuỳ kết quả và biểu đồ khối lượng thành một
    biểu đồ P&L trá hình.
    """
    return money(open_price * size * contract_size)

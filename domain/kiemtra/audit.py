"""Tìm nghi vấn trong dữ liệu đã lưu do các lỗi cũ (PR 0.1 → 0.10 của docs/ke-hoach-nghiep-vu.md). Chỉ đọc, thuần: nhận
dữ liệu đã nạp, trả danh sách nghi vấn. Nhầm thì chỉ tốn một lần xem, không sửa gì."""
from datetime import date, timedelta

from domain.chitieu.kinds import DAU_TU

BACKDATE_DAYS = 90  # khoản ghi sau cùng một thời gian nhưng ngày lùi quá ngần này so với khoản đầu tiên
MIN_EXCESS = 1_000  # quỹ chờ lớn hơn tiền đã ghi nhận ít hơn mức này thì coi là làm tròn


def backdated(entries):
    """Các khoản có ngày lùi hơn BACKDATE_DAYS ngày so với khoản đầu tiên (mã nhỏ nhất): nghi bị đẩy về năm trước khi nhắn
    "dd/mm" sau hôm nay. Trả [khoản] xếp theo ngày."""
    spend = [e for e in entries if e["nhom"] != DAU_TU]
    if not spend:
        return []
    first = date.fromisoformat(min(spend, key=lambda e: e["id"])["ngay"])
    limit = (first - timedelta(days=BACKDATE_DAYS)).isoformat()
    return sorted((e for e in spend if e["ngay"] < limit), key=lambda e: (e["ngay"], e["id"]))


def reset_savings(items, reconciled):
    """Sổ tiết kiệm nghi bị đối chiếu đặt lại ngày gửi: ngày gửi nằm trong cùng tháng với một lần đối chiếu của chính sổ đó và
    sổ chưa có dấu "doichieu" (cờ bản sửa đặt). reconciled: {mã ngăn: {các tháng "YYYY-MM" đã đối chiếu}}."""
    return [it for it in items if it["loai"] == "tietkiem" and not it.get("doichieu") and it.get("ngay")
            and it["ngay"][:7] in reconciled.get(str(it["id"]), ())]


def wait_excess(balance, inflow):
    """Số tiền "Quỹ chờ" lớn hơn tổng tiền đã ghi nhận để vào (0 nếu không lớn hơn): tiền không có nguồn."""
    return max(0, round(balance - inflow)) if balance - inflow >= MIN_EXCESS else 0

"""Kiểm số trong câu AI soạn ở lượt 2 của planner (docs/thiet-ke-planner.md mục 8): mọi số tiền, phần trăm, số ngày/khoản/tháng AI viết
phải khớp một giá trị trong số liệu các công cụ đã chạy, nếu không thì cả câu bị bỏ và dùng câu mẫu do code dựng. Thuần: không gọi AI,
không đọc kho."""
import re

from domain.common.money import candidates, number

MONEY_TOLERANCE = 0.01  # sai số làm tròn của "1,25tr", "35k": tối đa 1% giá trị
MONEY_SLACK = 1000  # hoặc tối đa 1.000đ (cho giá trị từ 1.000đ trở lên)
PERCENT_SLACK = 1  # phần trăm lệch tối đa 1 điểm
PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
COUNT = re.compile(r"(?<![\w/.,])(\d+)\s*(?:ngày|khoản|tháng)(?!\w)")
BARE_MONEY = re.compile(r"(?<![\w.,/-])(?:\d{1,3}(?:\.\d{3})+|\d{5,})(?![\w.,/-])")  # 1.250.000 hay 1250000 không ghi đơn vị


def values(data):
    """Mọi giá trị số (trị tuyệt đối) trong một cây dict/list số liệu; bỏ bool và chữ."""
    out = []
    if isinstance(data, bool):
        return out
    if isinstance(data, (int, float)):
        out.append(abs(data))
    elif isinstance(data, dict):
        for v in data.values():
            out += values(v)
    elif isinstance(data, (list, tuple)):
        for v in data:
            out += values(v)
    return out


def claimed(text):
    """Các số AI nêu trong câu: ([số tiền], [phần trăm], [số ngày/khoản/tháng])."""
    money = [value for explicit, _, value, _ in candidates(text) if explicit]
    money += [number(m.group(0)) for m in BARE_MONEY.finditer(text)]
    percents = [float(m.group(1).replace(",", ".")) for m in PERCENT.finditer(text)]
    counts = [int(m.group(1)) for m in COUNT.finditer(text)]
    return money, percents, counts


def close_money(amount, known):
    return abs(amount - known) <= max(MONEY_SLACK if known >= MONEY_SLACK else 0, MONEY_TOLERANCE * known)


def check(text, data):
    """Số trong câu khớp số liệu (data: các so_lieu của công cụ đã chạy)? Trả danh sách số không khớp, rỗng nếu đạt."""
    known = values(data)
    money, percents, counts = claimed(text)
    bad = [f"{v:,.0f}đ" for v in money if not any(close_money(v, k) for k in known)]
    bad += [f"{v:g}%" for v in percents if not any(abs(v - k) <= PERCENT_SLACK for k in known)]
    bad += [str(v) for v in counts if v not in {round(k) for k in known}]
    return bad

"""Bậc dùng AI theo hạn mức trong ngày (docs/thiet-ke-planner.md mục 7): lượt AI hao dần thì việc kém ưu tiên tắt trước, để dành lượt cho ghi
sổ và đọc ảnh. Thuần: nhận số lượt đã dùng và hạn mức, không đọc kho, không gọi AI."""
import re

# Ngưỡng (phần trăm hạn mức đã dùng) vào các bậc 1, 2, 3
THRESHOLDS = (0.60, 0.80, 0.95)
# Việc nào còn được gọi AI tới bậc nào (0: dưới 60%; 1: 60-80%; 2: 80-95%; 3: từ 95%)
MAX_LEVEL = {
    "hieu": 2,       # hiểu một tin thành việc (ghi sổ, thẻ xác nhận)
    "anh": 2,        # đọc ảnh hóa đơn, lệnh
    "xep_nhom": 1,   # đoán nhóm cho ghi chú lạ
    "loc": 1,        # đổi câu hỏi về chi tiêu thành bộ lọc (không có thì luật đơn giản)
    "ke_hoach": 1,   # planner lượt 1
    "soan": 0,       # planner lượt 2 (không có thì câu mẫu do code dựng)
    "xa_giao": 0,    # trò chuyện xã giao, giải thích khái niệm
    "nhan_xet": 0,   # nhận xét chi tiêu
    "nhan_dinh": 0,  # nhận định tự gửi
}


def level(used, limit):
    """Bậc 0-3 theo số lượt đã dùng trên hạn mức."""
    ratio = used / limit if limit else 1
    return sum(1 for t in THRESHOLDS if ratio >= t)


def allows(use, lvl):
    """Việc `use` còn được gọi AI ở bậc lvl? Việc lạ tính như "hieu"."""
    return lvl <= MAX_LEVEL.get(use, MAX_LEVEL["hieu"])


def notice(lvl):
    """Câu báo người dùng khi AI đã hạ bậc ("" nếu chưa hạ)."""
    if lvl >= 3:
        return "⚠️ AI hôm nay gần hết lượt, mình trả lời bằng luật và số liệu có sẵn."
    if lvl == 2:
        return "⚠️ AI hôm nay còn ít lượt, mình dành cho ghi sổ và đọc ảnh."
    if lvl == 1:
        return "ℹ️ AI hôm nay đã dùng nhiều, mình tạm tắt trò chuyện, nhận xét và soạn lời cho số liệu (số liệu vẫn đúng)."
    return ""


def refusal(use, lvl):
    """Lý do từ chối cho lỗi ném ra khỏi ai.chat."""
    return f"hết hạn mức AI trong ngày cho việc «{use}» (bậc {lvl})"


def is_refusal(error):
    """Lỗi này là do hạ bậc hạn mức (không phải lỗi mạng)?"""
    return bool(re.search(r"hết hạn mức AI trong ngày", str(error)))

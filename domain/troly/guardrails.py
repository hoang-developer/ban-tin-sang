"""Rào chắn cho câu AI tự viết khi trò chuyện (việc `tro_chuyen`, docs/thiet-ke-planner.md mục 6): không nêu mã chứng khoán hay
quỹ làm lời khuyên, không hứa hẹn lợi nhuận hay kêu mua bán, độ dài có hạn, giải thích khái niệm kèm chân tin. Kiểm bằng code
chứ không chỉ bằng lời dặn. Thuần: so trên chữ đã bỏ dấu."""
import re

from domain.common.text import plain
from domain.nhandinh.rules import DISCLAIMER

MAX_LENGTH = 600
FALLBACK = ("Mình chỉ giải thích được khái niệm tài chính chung, không khuyên mua bán một mã hay quỹ cụ thể và không hứa lợi nhuận. "
            "Muốn xem số liệu của bạn thì hỏi ví dụ «còn nợ bao nhiêu», «tháng này tiêu bao nhiêu».")
# Cụm hứa hẹn hay kêu hành động đầu tư: có một cụm là bỏ cả câu trả lời
FORBIDDEN = re.compile(
    r"(?<!\w)(?:chac chan (?:lai|loi|sinh loi|tang|co lai)|cam ket (?:loi nhuan|sinh loi|lai cao|chac chan)|dam bao (?:loi nhuan|lai|sinh loi)|khong (?:co )?rui ro|"
    r"se tang(?: manh| gia)?|se giam(?: manh| gia)?|nen (?:mua|ban|dau tu vao|gom|nam giu)|hay (?:mua|ban) (?:ngay|them)|"
    r"loi nhuan (?:cao|chac chan)|gap doi|x2|x3)(?!\w)")
TICKER = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]{2}(?![A-Za-z0-9])")
# Chữ viết tắt tài chính thông dụng (không phải mã chứng khoán)
ABBREVIATIONS = frozenset({"ETF", "GDP", "CPI", "USD", "VND", "EUR", "ATM", "VAT", "NAV", "ROE", "ROI", "APR", "APY", "CCQ", "KPI",
                           "IPO", "SJC", "PNJ", "OTP", "QR", "FED", "IMF", "WTO", "PIT", "LTV", "DTI", "TNCN", "CIC", "NHNN"})


def tickers(text):
    """Chuỗi giống mã chứng khoán (3 chữ hoa/số) trong text, trừ chữ viết tắt thông dụng."""
    return {t for t in TICKER.findall(text) if t not in ABBREVIATIONS}


def cut(text, limit=MAX_LENGTH):
    """Cắt ở câu trọn cuối cùng trong giới hạn (không có dấu câu thì cắt cứng)."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    end = max(head.rfind("."), head.rfind("!"), head.rfind("?"), head.rfind("\n"))
    return head[:end + 1].strip() if end > limit // 3 else head.rstrip() + "…"


def screen(text, allowed=()):
    """Câu AI viết đã qua rào chắn: bỏ khoảng trắng thừa, cắt độ dài. None nếu có cụm hứa hẹn/kêu mua bán hoặc nêu mã chứng khoán
    không nằm trong allowed (mã người dùng đang giữ hoặc vừa nhắc trong câu hỏi)."""
    text = " ".join(str(text or "").split()) if "\n" not in str(text or "") else "\n".join(
        " ".join(line.split()) for line in str(text).splitlines() if line.strip())
    if not text:
        return None
    if FORBIDDEN.search(plain(text)):
        return None
    if tickers(text) - {a.upper() for a in allowed}:
        return None
    return cut(text)


def reply(kind, text, allowed=()):
    """(nội dung thuần chữ, chân tin HTML hoặc "", đã bị chặn?). Nội dung do nơi gọi escape; giải thích khái niệm (kind "khai_niem")
    kèm chân tin, xã giao thì không. Bị chặn thì nội dung là câu mẫu FALLBACK, không chân tin."""
    clean = screen(text, allowed)
    if clean is None:
        return FALLBACK, "", True
    return clean, DISCLAIMER if kind == "khai_niem" else "", False

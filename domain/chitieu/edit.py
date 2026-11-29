"""Sửa một khoản đã ghi: đọc số tiền hoặc ngày mới từ câu trả lời ("40k", "hôm qua", "18/11") hoặc từ câu sửa ngay sau khi ghi
("sửa thành 40k", "sửa ngày 18/11"). Thuần."""
import re
from datetime import date

from domain.chitieu import parse
from domain.common.money import parse_amount
from domain.common.text import norm

EDIT_PREFIX = re.compile(r"^\s*(?:sửa|sua|đổi|doi|chỉnh|chinh|nhầm|nham)(?:\s+lại)?(?:\s+(?:thành|thanh|là|la))?[\s,:]+(.+)$",
                         re.IGNORECASE)
DAY_WORD = re.compile(r"^(?:ngày|ngay)\s+", re.IGNORECASE)
RECENT_SECONDS = 15 * 60  # "sửa thành 40k" chỉ sửa khoản vừa ghi trong ngần này giây


def read_date(text, day):
    """Ngày trong câu ("18/11", "hôm qua", "27/11/2026"), None nếu không có hoặc ở tương lai."""
    if not (parse.has_day_word(text) or parse.DATE.search(norm(text))):
        return None
    when, _ = parse.parse_date(text, day)
    return when if when <= day else None


def read_amount(text):
    found = parse_amount(text)
    return found[0] if found and found[0] > 0 else None


def read_change(text, day, field=None):
    """{"tien": số} hoặc {"ngay": "YYYY-MM-DD"} từ câu trả lời; field ("tien" | "ngay") cho biết đang hỏi gì, không có thì đoán
    (có ngày thì là ngày, không thì là số tiền). None nếu không đọc được."""
    if field == "tien":
        amount = read_amount(text)
        return {"tien": amount} if amount else None
    if field == "ngay":
        when = read_date(DAY_WORD.sub("", text.strip()), day)
        return {"ngay": when.isoformat()} if when else None
    when = read_date(text, day)
    if when:
        return {"ngay": when.isoformat()}
    amount = read_amount(text)
    return {"tien": amount} if amount else None


def quick_change(text, day):
    """Câu sửa kiểu "sửa thành 40k", "sửa ngày 18/11", "nhầm, 40k": thay đổi cần làm. None nếu không phải câu sửa, kể cả khi
    sau chữ "sửa" còn chữ khác ("sửa xe 500k" là khoản chi sửa xe)."""
    m = EDIT_PREFIX.match(text.strip())
    if not m:
        return None
    value = DAY_WORD.sub("", m.group(1))
    change = read_change(value, day)
    if not change:
        return None
    if "ngay" in change:
        left = parse.parse_date(value, day)[1]
    else:
        found = parse_amount(value)
        left = value[:found[1]] + " " + value[found[2]:]
    return change if not re.search(r"[^\W\d_]", left) else None  # còn chữ thừa: không phải câu sửa

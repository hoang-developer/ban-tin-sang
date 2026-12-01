"""Đọc số tiền trong câu nhắn: 35k, 1tr2, 1tr287k, 35.000đ, "2 củ"... Phân biệt tiền và số lượng (0,1 chỉ, 6 tháng, 5%)."""
import re

MONEY = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)*)\s*"                                   # 35 | 35.000 | 1,5
    r"(?:(k|nghìn|nghin|ngàn|ngan|tr|triệu|trieu|củ|cu|tỷ|ty|tỏi)(\d{1,3})?(k|nghìn|nghin|ngàn|ngan)?)?"
    # đơn vị, phần lẻ: 1tr2, 1k5, 1tr287k (= 1.287.000). Phần lẻ chỉ đi sau đơn vị: "tháng 11 19,1tr" là 19,1 triệu
    r"\s*(đ|đồng|dong|vnđ|vnd)?(?!\w)", re.IGNORECASE)
# Số trơn đứng trước các chữ này là số lượng, không phải tiền: "0.1 chỉ", "2 vỉ", "6 tháng", "5%", "100 cp"
QUANTITY_WORDS = (r"%|chỉ|chi|lượng|luong|cây|cay|vỉ|ccq|cp|cổ phiếu|co phieu|tháng|thang|năm|nam|ngày|ngay|"
                  r"tuần|tuan|lần|lan|cái|cai|kg|gram|gr|người|nguoi|ly|cốc|coc|hộp|hop|chai|gói|goi")
QUANTITY = re.compile(rf"\s*(?:{QUANTITY_WORDS})(?!\w)", re.IGNORECASE)
UNITS = {"k": 1e3, "nghìn": 1e3, "nghin": 1e3, "ngàn": 1e3, "ngan": 1e3, "tr": 1e6, "triệu": 1e6, "trieu": 1e6,
         "củ": 1e6, "cu": 1e6, "tỷ": 1e9, "ty": 1e9, "tỏi": 1e9}

def to_number(digits):
    """'35.000' -> 35000; '1,5' -> 1.5; None nếu không đọc được."""
    parts = re.split(r"[.,]", digits)
    if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
        return float("".join(parts))  # dấu ngăn nghìn
    if len(parts) == 2:
        return float(f"{parts[0]}.{parts[1]}")  # số lẻ: 1,5tr
    return float(digits) if len(parts) == 1 else None


def money(match):
    """Số tiền (đồng) của một chỗ khớp MONEY, kèm cờ có ghi đơn vị/đồng hay không."""
    number = to_number(match[1])
    if number is None:
        return None, False
    unit = UNITS.get((match[2] or "").lower())
    if unit and match[3] and match[4]:  # 1tr287k: phần lẻ có đơn vị riêng
        number = number * unit + int(match[3]) * UNITS[match[4].lower()]
    elif unit:
        number = number * unit + (int(match[3]) / 10 ** len(match[3]) * unit if match[3] else 0)
    elif not match[5] and QUANTITY.match(match.string, match.end()):
        return None, False  # số lượng (0.1 chỉ, 6 tháng, 5%), không phải tiền
    elif not match[5] and number < 1000:
        number *= 1000  # "cà phê 35" hiểu là 35 nghìn
    return round(number), bool(unit or match[5])


NUMBER_WORDS = frozenset({"một", "mốt", "hai", "ba", "bốn", "tư", "năm", "lăm", "sáu", "bảy", "bẩy", "tám", "chín", "mười", "mươi",
                          "trăm", "chục"})
WORD_NUMBERS = {"một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7,
                "tám": 8, "chín": 9, "mười": 10}
# Cách nói thường: "5 chục" = 50k, "2 trăm" = 200k, "1 lít" = 100k (tiếng lóng), "hai triệu", "nửa triệu", "2 triệu rưỡi"
SLANG_UNITS = {"chục": 1e4, "trăm": 1e5, "lít": 1e5, "lit": 1e5, "triệu": 1e6, "trieu": 1e6, "tỷ": 1e9, "ty": 1e9,
               "nghìn": 1e3, "nghin": 1e3, "ngàn": 1e3, "ngan": 1e3}
AMBIGUOUS_UNITS = ("chục", "trăm", "lít", "lit")  # có thể là số lượng ("2 chục trứng", "2 lít xăng"): chỉ dùng khi không có số tiền rõ hơn
LIQUIDS = re.compile(r"\s+(?:xăng|xang|dầu|dau|nhớt|nhot|nước|nuoc|sữa|sua|bia|rượu|ruou|cồn|con|mật|mat)(?!\w)",
                     re.IGNORECASE)
HALF_WORD = r"(?:rưỡi|rưởi|ruoi)"
SLANG = re.compile(
    r"(?<![\w.,])(?:(?P<half>nửa|nua)\s+(?P<hu>triệu|trieu|tỷ|ty|nghìn|nghin|ngàn|ngan)"
    r"|(?P<num>\d+(?:[.,]\d+)?|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|bẩy|tám|chín|mười)\s+"
    rf"(?P<unit>chục|trăm|lít|lit|triệu|trieu|tỷ|ty|nghìn|nghin|ngàn|ngan)(?:\s+(?P<rem>{HALF_WORD})"
    rf"|\s+(?P<dig>\d{{1,3}})(?!\d)(?!{QUANTITY.pattern}))?"
    rf"|(?P<lone>lít|lit)\s+(?P<lr>{HALF_WORD}))(?!\w)", re.IGNORECASE)
USD = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:đô\s*la|đô|usd)(?!\w)|\$\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)
USD_VND = 25_000  # đô: ước lượng cố định (luật thuần không lấy tỷ giá); ghi chú vẫn giữ "20 đô" để bạn đối chiếu
BIG_UNITS = ("tr", "triệu", "trieu", "củ", "cu", "tỷ", "ty", "tỏi")


def extend_standard(text, m):
    """Đọc tiếp sau một chỗ khớp MONEY có đơn vị: "2tr rưỡi" (thêm nửa đơn vị), "1 triệu 5" (= 1,5 triệu), "5tr 20k" (= 5,02
    triệu). Trả (số tiền, vị trí kết thúc) hoặc None nếu không có gì để nối."""
    value, explicit = money(m)
    unit = (m[2] or "").lower()
    if not value or not unit:
        return None
    base, end = UNITS[unit], m.end()
    half = re.compile(rf"\s+{HALF_WORD}(?!\w)", re.IGNORECASE).match(text, end)
    if half:
        return round(value + base / 2), half.end()
    if unit not in BIG_UNITS or m[3]:
        return None
    rest = re.compile(rf"\s+(\d{{1,3}})(?:\s*(k|nghìn|nghin|ngàn|ngan)(?!\w)|(?=\s|$|[,;!?])(?!{QUANTITY.pattern}))",
                      re.IGNORECASE).match(text, end)
    if not rest:
        return None
    if rest[2]:  # "5tr 20k": phần nghìn
        return round(value + int(rest[1]) * 1e3), rest.end()
    digits = rest[1]
    if float(value) % base:  # đã có phần lẻ ("1,5 triệu 5"): không đoán
        return None
    return round(value + int(digits) / 10 ** len(digits) * base), rest.end()


def slang_value(m):
    """Số tiền của một chỗ khớp SLANG, hoặc None nếu không phải tiền ("2 lít xăng" là số lượng)."""
    if m["half"]:
        return round(0.5 * SLANG_UNITS[m["hu"].lower()])
    if m["lone"]:
        return round(1.5 * SLANG_UNITS[m["lone"].lower()])
    raw, unit = m["num"].lower(), m["unit"].lower()
    num = WORD_NUMBERS.get(raw)
    if num is None:
        try:
            num = float(raw.replace(",", "."))
        except ValueError:
            return None
        if unit not in AMBIGUOUS_UNITS:
            return None  # "5 triệu" bằng chữ số: bộ đọc chuẩn (MONEY) đã xử lý
    base = SLANG_UNITS[unit]
    value = num * base
    if m["rem"]:
        value += base / 2
    elif m["dig"]:
        value += int(m["dig"]) / 10 ** len(m["dig"]) * base
    return round(value)


def beside_number_word(text, start, end):
    """Từ liền trước start hoặc liền sau end là chữ số đếm ("ba lăm nghìn", "hai mươi lăm nghìn", "hai chục lăm nghìn"): số ghép nhiều chữ,
    bộ đọc cách nói thường không đọc trọn nên không đoán (đọc "lăm nghìn" thành 5k là sai), để việc hiểu cho AI."""
    before, after = text[:start].split(), text[end:].split()
    return (bool(before) and before[-1].lower() in NUMBER_WORDS) or (bool(after) and after[0].lower() in NUMBER_WORDS)


def candidates(text):
    """Mọi số tiền có thể trong câu: [(có ghi đơn vị, vị trí bắt đầu, số tiền, vị trí kết thúc)]. Số đọc theo cách nói thường
    ("2 chục", "hai triệu", "nửa triệu", "20 đô") thay chỗ số trơn bị đọc nhầm; "chục/trăm/lít" có thể là số lượng nên chỉ là
    số không rõ đơn vị, thua mọi số có đơn vị."""
    slang = []
    for m in SLANG.finditer(text):
        value = slang_value(m)
        if not value or (m["num"] and beside_number_word(text, m.start(), m.end())):
            continue
        if m["unit"] and m["unit"].lower() in ("lít", "lit") and LIQUIDS.match(text, m.end()):
            continue  # "2 lít xăng": thể tích
        ambiguous = bool(m["lone"]) or (bool(m["unit"]) and m["unit"].lower() in AMBIGUOUS_UNITS)
        slang.append((not ambiguous, m.start(), value, m.end()))
    for m in USD.finditer(text):
        slang.append((True, m.start(), round(float(((m[1] or m[2]).replace(",", "."))) * USD_VND), m.end()))
    found, consumed = [], 0
    for m in MONEY.finditer(text):
        value, explicit = money(m)
        if not value or m.start() < consumed:  # consumed: số đã được nối vào số tiền đứng trước ("5tr 20k")
            continue
        end = m.end()
        wider = extend_standard(text, m)
        if wider:
            value, end = wider
            consumed = end
        if any(m.start() < e and s < end for _, s, _, e in slang):
            continue  # đã đọc theo cách nói thường
        found.append((explicit, m.start(), value, end))
    return found + slang


def parse_amount_info(text):
    """Số tiền trong câu: (số tiền, vị trí bắt đầu, vị trí kết thúc, có ghi đơn vị) hoặc None. Có nhiều số thì ưu tiên số có
    ghi đơn vị (35k, 1tr, 35.000đ, hai triệu, 20 đô), rồi tới số đứng sau cùng."""
    found = candidates(text)
    if not found:
        return None
    explicit, start, value, end = max(found)
    return value, start, end, explicit


def is_bare_small(text, start, end):
    """Chỗ khớp [start:end] là số trơn dưới 1000 không đơn vị ("35"): bot đọc là nghìn (35k) nhưng cũng có thể là 350k hay 35tr."""
    return bool(re.fullmatch(r"\d{1,3}", text[start:end].strip()))


def parse_amount(text):
    """Số tiền trong một đoạn chữ: (số tiền, vị trí bắt đầu, vị trí kết thúc) hoặc None.

    Có nhiều số thì ưu tiên số có ghi đơn vị (35k, 1tr, 35.000đ), rồi tới số đứng sau cùng.
    """
    info = parse_amount_info(text)
    return info[:3] if info else None


def money_count(text):
    """Số khoản tiền có ghi đơn vị (35k, 1tr, 35.000đ, hai triệu, 20 đô) trong câu: từ 2 trở lên thường là câu nhiều việc."""
    return sum(1 for explicit, *_ in candidates(text) if explicit)


def number(text):
    """'1.000' -> 1000; '0,05' -> 0.05; '95,5' -> 95.5."""
    text = text.strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        return float(text.replace(".", ""))
    return float(text.replace(",", "."))

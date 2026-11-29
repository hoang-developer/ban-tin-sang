"""Chiều tiền: câu nghe như tiền VỀ ("mẹ cho 500k", "bán đồ cũ 2tr", "được tặng 1tr") nhưng không gõ "+" và không rơi vào nhóm
Thu nhập thì không ghi thẳng thành khoản chi: bot hỏi "Đây là khoản thu?". "Tăng lương lên 25tr" là thông tin về lương, không
phải khoản tiền vừa về. Thuần: so trên chữ thường, nhầm thì chỉ tốn một lần bấm nút."""
import re

from domain.common.text import norm, plain

# Người thân, đồng nghiệp đứng trước "cho/tặng/mừng/gửi": tiền họ đưa mình. "cho mẹ 500k" (mình đưa mẹ) là chi, không khớp.
PEOPLE = "mẹ|má|bố|ba|cha|anh|chị|em|ông|bà|cô|chú|bác|dì|cậu|mợ|thím|sếp|bạn|vợ|chồng"
PEOPLE_PLAIN = "me|ma|bo|ba|cha|anh|ong|co|chu|bac|di|cau|sep|ban|vo|chong"  # gõ không dấu: bỏ "chi", "em" (dễ nhầm "chi")
GIVE = "cho|tặng|mừng|gửi|chuyển"
GIVE_PLAIN = "cho|tang|mung|gui|chuyen"
INCOMING = re.compile(
    rf"(?<!\w)(?:(?:{PEOPLE})\s+(?:{GIVE})|được\s+(?:cho|tặng|mừng|lì xì)|lì xì|bán\s+(?:đồ|cũ)|thanh lý|"
    r"(?<!trả )(?<!đóng )(?<!nộp )(?:tiền lãi|nhận lãi|lãi (?:cổ phiếu|quỹ|gửi))|người ta trả|khách trả|nhận được)(?!\w)")
INCOMING_PLAIN = re.compile(
    rf"(?<!\w)(?:(?:{PEOPLE_PLAIN})\s+(?:{GIVE_PLAIN})|duoc\s+(?:cho|tang|mung|li xi)|li xi|ban\s+(?:do|cu)|thanh ly|"
    r"(?<!tra )(?<!dong )(?<!nop )(?:tien lai|nhan lai|lai (?:co phieu|quy|gui))|nguoi ta tra|khach tra|nhan duoc)(?!\w)")
RAISE = re.compile(r"(?<!\w)(?:tăng|nâng|điều chỉnh|lên)\s+lương(?!\w)")
RAISE_PLAIN = re.compile(r"(?<!\w)(?:tang|nang|dieu chinh|len)\s+luong(?!\w)")


def looks_incoming(line):
    """Câu nghe như tiền về (không xét có số tiền hay nhóm: người gọi xét)."""
    text = norm(line)
    return bool(INCOMING.search(text) or (text == plain(text) and INCOMING_PLAIN.search(text)))


def salary_raise(line):
    """Câu nói về tăng lương ("vừa được tăng lương lên 25tr"): thông tin để cập nhật lương, không phải khoản tiền về."""
    text = norm(line)
    return bool(RAISE.search(text) or (text == plain(text) and RAISE_PLAIN.search(text)))

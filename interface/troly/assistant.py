"""Trợ lý của bot chi tiêu: hiểu câu nói thường, hỏi lại khi thiếu thông tin, xin xác nhận trước khi ghi.

Một "việc" là một dict {"viec": loại, ...trường}. Ba đường vào dùng chung một bộ máy:
- tin nhắn tự do: AI phân loại câu thành việc (ask_ai), code kiểm tra lại từng trường;
- ảnh: docanh nhờ AI đọc lệnh quỹ, đơn mua vàng, kết quả lệnh cổ phiếu thành việc (from_photo);
- nút bấm: ➕ Thêm tài khoản, sổ tiết kiệm, khoản nợ... tạo việc trống rồi bot hỏi từng trường (start).
Thiếu trường bắt buộc thì bot hỏi từng câu và nhớ đang hỏi dở việc gì (keys.conversation, 15 phút). Việc ghi lại được ngay như
trước (khoản thu, trả nợ, xem màn hình, hỏi) thì làm luôn; việc khác hiện thẻ "Mình hiểu là…" với nút ✅ Đúng / ✏️ Sửa /
❌ Thôi, bấm ✅ mới ghi. Khoản chi thường ("cà phê 35k") không đi qua đây: vẫn ghi ngay như cũ (wants).
Số liệu luôn do code tính và ghi bằng các hàm sẵn có (taisan, sono, duphong, dautu...); AI chỉ hiểu câu. AI lỗi hay
bận thì bot hỏi lại bằng nút, không tự đoán.
"""
import html
import re
import sys
from datetime import date, datetime, timedelta

from infrastructure import kho
from repositories import keys
from domain.chitieu import parse as parse_rules
from domain.chitieu import flow
from domain.chitieu import ambiguity, direction, risk
from domain.troly import guardrails
from domain.troly import planner as planner_rules
from domain.troly import verify
from domain.chitieu import edit as edit_rules
from domain.chitieu import refs as refs_rules
from domain.chitieu.kinds import INCOME
from domain.chitieu.learn import learn_key
from domain.common.format import vnd
from domain.common.money import MONEY
from domain.common.money import money as read_money
from domain.common.money import money_count
from domain.common.money import parse_amount
from domain.common.text import plain
from infrastructure import ai as ai_client
from interface import common
from interface.chitieu import bot as chitieu_bot
from interface.chitieu import commands as chitieu_commands
from interface.chitieu import context as chitieu_ctx
from interface.chitieu import features
from domain.luong.salary import Salary
from repositories.chitieu import ledger as ledger_repo
from repositories.luong import salary as salary_repo
from repositories.troly import memory as memory_repo
from presentation.troly import tools_view
from services.chitieu import ledger as ledger_service
from services.troly import budget as budget_service
from services.troly import planner as planner_service
from domain.common.dates import WEEKDAYS
from domain.common.format import vn_num
from domain.troly.spec import (BEYOND, BEYOND_RE, CARD_SECONDS, CASH_IN, F, FILLER, GOLD_PRICE, NO_SPEND, PERIODS,  # noqa: F401
                               SCREENS, SIMPLE, STATE_SECONDS, TERMS, TRIGGER_RE, TRIGGERS, TRY_LIMIT, beyond_spending,
                               mentions, number_of, only_filler, word_re)
from presentation.troly.view import ADD_MENU, EXAMPLES





def debt_choices():
    try:
        return [(d["ten"], d["ten"]) for d in features.sono().active()][:6]
    except Exception as e:
        print(f"[lỗi] danh sách nợ: {e!r}", file=sys.stderr)
        return []


def saving_choices():
    try:
        return [(it["ten"], it["ten"]) for it in features.taisan().load()["items"] if it["loai"] == "tietkiem"][:6]
    except Exception as e:
        print(f"[lỗi] danh sách sổ: {e!r}", file=sys.stderr)
        return []


def loan_choices():
    try:
        return [(it["ten"][4:-4].strip() or it["ten"], it["ten"]) for it in features.taisan().load()["items"]
                if it["loai"] == "khac" and plain(it["ten"]).startswith("cho ")][:6]
    except Exception as e:
        print(f"[lỗi] danh sách cho vay: {e!r}", file=sys.stderr)
        return []


JOBS = {
    "thu": {"nhan": "💰 Khoản thu", "truong": [
        F("tien", "tien", "Nhận được bao nhiêu?"), F("ghi_chu", "chu", can=False), F("ngay", "ngay", can=False)]},
    "tra_no": {"nhan": "💳 Trả nợ", "truong": [
        F("ten", "chu", "Trả khoản nợ nào?", chon=debt_choices), F("tien", "tien", "Trả bao nhiêu?"),
        F("ngay", "ngay", can=False)]},
    "du_phong": {"nhan": "🛟 Quỹ dự phòng", "truong": [
        F("tien", "tien", "Số tiền bao nhiêu?"),
        F("chieu", "chon", can=False, chon=[("nap", "Nạp vào"), ("rut", "Rút ra")])]},
    "tiet_kiem": {"nhan": "🐷 Sổ tiết kiệm", "truong": [
        F("ten", "chu", "Gửi ở ngân hàng nào? (tên sổ)"), F("tien", "tien", "Gửi bao nhiêu?"),
        F("lai", "so", "Lãi suất bao nhiêu %/năm?"), F("ky", "so", "Kỳ hạn mấy tháng?", chon=TERMS),
        F("ngay", "ngay", can=False)]},
    "tai_khoan": {"nhan": "🏦 Số dư tài khoản", "truong": [
        F("ten", "chu", "Tài khoản hay ví nào? (ví dụ Techcombank, MoMo, tiền mặt)"),
        F("tien", "tien", "Số dư hiện tại bao nhiêu?"), F("chinh", "co", can=False)]},
    "vang": {"nhan": "🥇 Mua vàng", "truong": [
        F("loai", "chon", "Vàng nhẫn (24k, ép vỉ) hay vàng miếng SJC?", chon=[("nhan", "Nhẫn 24k"), ("sjc", "Miếng SJC")]),
        F("chi", "so", "Bao nhiêu chỉ? (1 lượng = 10 chỉ)"),
        F("tien", "tien", "Tổng tiền đã trả bao nhiêu? (để tính lãi lỗ)", can=False, goi=True)]},
    "co_phieu": {"nhan": "📈 Cổ phiếu", "truong": [
        F("chieu", "chon", "Mua hay bán?", chon=[("mua", "Mua"), ("ban", "Bán")]),
        F("ma", "chu", "Mã cổ phiếu nào?"), F("sl", "so", "Số lượng bao nhiêu cổ phiếu?"),
        F("gia", "so", "Giá khớp bao nhiêu? (nghìn đồng một cổ phiếu, ví dụ 12 hoặc 95,5)"),
        F("gia_von", "so", can=False)]},
    "quy": {"nhan": "💹 Quỹ mở", "truong": [
        F("chieu", "chon", can=False, chon=[("mua", "Mua"), ("hoan_doi", "Hoán đổi")]),
        F("ma", "chu", can=False), F("tien", "tien", "Số tiền bao nhiêu?", can=False), F("ccq", "so", can=False),
        F("ngay", "ngay", can=False), F("sau_gio", "co", can=False)]},
    "quy_cho": {"nhan": "📈 Quỹ chờ đầu tư", "truong": [
        F("tien", "tien", "Số tiền bao nhiêu?"),
        F("chieu", "chon", can=False, chon=[("nap", "Để vào"), ("rut", "Rút ra")])]},
    "chuyen_tk": {"nhan": "🔁 Chuyển tiền", "truong": [
        F("tien", "tien", "Chuyển bao nhiêu?"), F("den", "chu", "Chuyển sang tài khoản, ví nào?"),
        F("tu", "chu", "Chuyển từ tài khoản, ví nào?", can=False)]},
    "ban_vang": {"nhan": "🥇 Bán vàng", "truong": [
        F("tien", "tien", "Bán được bao nhiêu tiền?"), F("chi", "so", can=False),
        F("loai", "chon", can=False, chon=[("nhan", "Nhẫn 24k"), ("sjc", "Miếng SJC")])]},
    "tat_toan": {"nhan": "🐷 Tất toán sổ", "truong": [
        F("ten", "chu", "Tất toán sổ nào?", chon=saving_choices),
        F("tien", "tien", "Nhận về bao nhiêu? (bỏ qua: bot tính gốc + lãi)", can=False, goi=True)]},
    "ban_quy": {"nhan": "💹 Bán quỹ", "truong": [
        F("ma", "chu", "Bán quỹ nào?"), F("tien", "tien", "Nhận về bao nhiêu?"),
        F("ccq", "so", "Bán bao nhiêu ccq? (bỏ qua: tính theo NAV gần nhất)", can=False, goi=True)]},
    "thu_no": {"nhan": "🤝 Thu nợ", "truong": [
        F("ten", "chu", "Ai trả?", chon=loan_choices), F("tien", "tien", "Trả bao nhiêu?")]},
    "xoa_tai_san": {"nhan": "🗑 Xóa tài sản", "truong": [
        F("ten", "chu", "Xóa tài khoản, sổ hay mã nào?")]},
    "doi_xong": {"nhan": "🔁 Hoán đổi xong", "truong": [
        F("ngay_ban", "ngay", "Bán {cho} khớp ngày nào? (lịch sử giao dịch Fmarket)"),
        F("ngay_mua", "ngay", "Mua {chinh} khớp ngày nào?"),
        F("ccq", "so", "Fmarket báo nhận bao nhiêu ccq {chinh}? (bỏ qua: bot tính theo NAV ngày mua)", can=False,
          goi=True),
        F("lenh", "so", can=False)]},
    "doi_chieu": {"nhan": "🔄 Đối chiếu", "truong": [
        F("gia_tri", "tien", "Số thật là bao nhiêu?"), F("muc", "so", can=False)]},
    "doi_chieu_sl": {"nhan": "🔄 Đối chiếu", "truong": [
        F("gia_tri", "so", "Số lượng thật là bao nhiêu?"), F("muc", "so", can=False)]},
    "sua_ccq": {"nhan": "✏️ Sửa số ccq", "truong": [
        F("ccq", "so", "Fmarket báo lệnh vừa khớp được bao nhiêu ccq?"), F("ma", "chu", can=False)]},
    "no_moi": {"nhan": "💳 Khoản nợ", "truong": [
        F("ten", "chu", "Nợ ai, hoặc khoản gì? (ví dụ chú Tư, trả góp tủ lạnh)"),
        F("tien", "tien", "Hiện còn nợ bao nhiêu?"),
        F("moi_thang", "tien", "Mỗi tháng trả bao nhiêu?", can=False, goi=True),
        F("lai", "so", "Lãi suất bao nhiêu %/năm?", can=False, goi=True, chon=[(0, "Không lãi")]),
        F("ngay_tra", "so", can=False)]},
    "cho_vay": {"nhan": "🤝 Cho vay", "truong": [
        F("ten", "chu", "Cho ai vay?"), F("tien", "tien", "Cho vay bao nhiêu?")]},
    "ngan_sach": {"nhan": "🎯 Ngân sách", "truong": [
        F("nhom", "chu", "Ngân sách cho nhóm nào? (tổng, hằng ngày, ăn uống, mua sắm…)"),
        F("tien", "tien", "Mỗi tháng bao nhiêu?")]},
    "ngay_luong": {"nhan": "💼 Ngày lương", "truong": [
        F("ngay_luong", "so", "Lương về ngày mấy hằng tháng?"), F("tien", "tien", "Lương khoảng bao nhiêu?")]},
}


# ---- Khi nào cần hiểu câu (không phải khoản chi thường) -------------------------------











def plain_notes():
    return kho.get(keys.PLAIN_NOTES, []) or []


def remember_plain(text):
    """AI bảo đây là khoản chi thường: nhớ ghi chú (đã bỏ số, ngày) để lần sau ghi ngay."""
    e = chitieu_ctx.parse_line(text, chitieu_ctx.today())
    key = learn_key(e["ghichu"]) if e else ""
    notes = plain_notes()
    if key and key not in notes:
        kho.put(keys.PLAIN_NOTES, (notes + [key])[-300:])


def wants(text, names=None):
    """Tin này cần hiểu bằng AI (không phải khoản chi thường)? Chưa bật AI thì không: bot chạy như trước."""
    t = text.strip()
    if not ai_client.key() or not t or "\n" in t or t[0] in "+/" or "#" in t:
        return False
    if not parse_amount(t):
        return True  # không có số tiền: không phải khoản chi
    if not (mentions(t, TRIGGER_RE) or money_count(t) >= 2 or names_in(t, names)):
        return False
    e = chitieu_ctx.parse_line(t, chitieu_ctx.today())
    return not (e and learn_key(e["ghichu"]) in plain_notes())


def known_names():
    """Tên tài khoản, sổ, khoản nợ, người đang vay của người dùng (đã bỏ dấu): nhắc tới là việc tài chính."""
    try:
        items = features.taisan().load()["items"]
    except Exception as e:
        print(f"[lỗi] đọc tên tài sản: {e!r}", file=sys.stderr)
        return []
    out = []
    for it in items:
        name = it.get("ten") or ""
        if it["loai"] == "khac" and plain(name).startswith("cho ") and " vay" in plain(name):
            name = re.sub(r"(?i)^cho\s+|\s+vay.*$", "", name)
        elif it["loai"] not in ("tien", "tietkiem", "no"):
            continue
        key = plain(name).strip()
        if len(key) >= 3:
            out.append(key)
    return out


def names_in(text, names=None):
    bare = plain(text)
    names = known_names() if names is None else [plain(n) for n in names]
    return any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", bare) for n in names)


# ---- Nhờ AI hiểu câu -------------------------------------------------------------------

def personal_context():
    """Tên khoản nợ, quỹ, tài khoản của người dùng (không kèm số tiền) để AI gọi đúng tên."""
    lines = []
    try:
        data = features.taisan().load()
        debts = [it["ten"] for it in data["items"] if it["loai"] == "no" and it.get("tien", 0) > 0]
        accounts = [it["ten"] for it in data["items"] if it["loai"] in ("tien", "tietkiem")]
        if debts:
            lines.append("Khoản nợ đang có: " + "; ".join(debts[:10]))
        if accounts:
            lines.append("Tài khoản, sổ tiết kiệm đang có: " + "; ".join(accounts[:12]))
        cfg = features.dautu().config()
        if cfg.get("ma"):
            side = features.dautu().side(cfg)
            lines.append(f"Quỹ mở đang đầu tư định kỳ: {cfg['ma']}" + (f"; quỹ chờ: {side['ma']}" if side else ""))
    except Exception as e:
        print(f"[lỗi] ngữ cảnh cho AI: {e!r}", file=sys.stderr)
    return "\n".join(lines)


def prompt(day, personal=True, facts=None, people=None):
    today = f"{WEEKDAYS[day.weekday()]} {day:%d/%m/%Y} ({day.isoformat()})"
    return (
        f"Bạn là bộ điều phối của một bot quản lý tài chính cá nhân của người Việt. Hôm nay là {today}. Đọc tin nhắn rồi "
        "trả về ĐÚNG MỘT JSON, không giải thích. Tin chỉ có MỘT việc: {\"viec\": ..., các trường}. Tin có NHIỀU việc "
        "(nối bằng dấu phẩy, \"và\", \"rồi\", \"xong\"): {\"viec\": \"nhieu\", \"ds\": [việc 1, việc 2, ...]}, mỗi "
        "việc đủ trường của nó. Trường \"viec\" là một trong:\n"
        "GHI SỔ\n"
        '- "chi": khoản chi tiêu (ăn uống, mua đồ, hóa đơn, biếu tặng, chuyển tiền cho người khác, trả tiền điện nước, '
        'nạp điện thoại, đóng quỹ lớp, vàng mã...). "tien", "ghi_chu" (ngắn, có dấu), "ngay".\n'
        '- "thu": tiền nhận được (lương, thưởng, được cho, bán đồ cũ, hoàn tiền, cổ tức). "tien", "ghi_chu", "ngay".\n'
        '- "khong_tieu": hôm nay hoặc hôm qua không tiêu gì. "ngay": "homnay" | "homqua".\n'
        '- "xoa_cuoi": xóa khoản vừa ghi (ghi nhầm).\n'
        "NỢ, CHO VAY\n"
        '- "tra_no": trả bớt một khoản nợ của mình (trả góp, trả thẻ, trả người thân). "ten" (dùng đúng tên khoản nợ đang '
        'có nếu khớp), "tien", "ngay".\n'
        '- "no_moi": vay thêm hoặc khai báo khoản nợ (vay ai, mượn ai, mua trả góp, nợ thẻ). "ten", "tien" (số còn nợ), '
        '"moi_thang", "lai" (%/năm; 0 nếu nói không lãi), "ngay_tra" (ngày trả hằng tháng). Câu có cả tổng nợ lẫn '
        '"mỗi tháng" là khai báo nợ mới, không phải trả nợ.\n'
        '- "cho_vay": mình cho người khác vay, mượn tiền. "ten" (người vay), "tien".\n'
        '- "thu_no": người mình cho vay trả lại tiền. "ten" (người trả), "tien".\n'
        "TIỀN, TÀI KHOẢN\n"
        '- "tai_khoan": báo số dư hiện có của tài khoản, ví, tiền mặt. "ten", "tien", "chinh": true nếu nói là tài khoản '
        'chính hay tài khoản nhận lương.\n'
        '- "chuyen_tk": chuyển giữa hai tài khoản, ví của CHÍNH MÌNH (ngân hàng sang MoMo, rút tiền mặt ATM, nạp ví). '
        '"tu" (nếu có nói), "den", "tien".\n'
        '- "du_phong": nạp vào (để dành) hoặc rút khỏi quỹ dự phòng (quỹ khẩn cấp, quỹ phòng thân). "tien", "chieu": '
        '"nap" | "rut".\n'
        '- "xoa_tai_san": xóa hẳn một tài khoản, sổ, mã khỏi danh sách tài sản. "ten".\n'
        "TIẾT KIỆM, VÀNG\n"
        '- "tiet_kiem": gửi, mở sổ tiết kiệm. "ten" (ngân hàng hay tên sổ), "tien", "lai" (%/năm), "ky" (số tháng; 0 nếu '
        'không kỳ hạn), "ngay".\n'
        '- "tat_toan": tất toán, rút sổ tiết kiệm, sổ đáo hạn rút về. "ten" (tên sổ), "tien" (số nhận về, nếu có nói). '
        'Tiền tất toán, bán vàng, bán quỹ, thu nợ tự về tài khoản chính: không thêm "chuyen_tk".\n'
        '- "vang": MUA vàng. "loai": "nhan" (nhẫn, 24k, 9999, ép vỉ) | "sjc" (vàng miếng), "chi" (tổng số chỉ; 1 lượng = '
        '1 cây = 10 chỉ; 1 phân = 0,1 chỉ), "tien" (tổng tiền đã trả).\n'
        '- "ban_vang": BÁN vàng. "chi" (số chỉ bán; bán hết thì bỏ trống), "tien" (tổng tiền nhận), "loai" (nếu có nói).\n'
        "CHỨNG KHOÁN, QUỸ MỞ\n"
        '- "co_phieu": mua, bán, chốt lời, cắt lỗ cổ phiếu, ETF. "chieu": "mua" | "ban", "ma", "sl", "gia" (giá một cổ '
        'phiếu đúng như người dùng nói: 12 hay 95,5 là nghìn đồng), "gia_von" (nếu có nói).\n'
        '- "quy": MUA chứng chỉ quỹ mở, hoặc hoán đổi quỹ chờ sang quỹ chính. "chieu": "mua" | "hoan_doi", "ma" (mã quỹ '
        'mua), "tien" (số tiền mua), "ccq" (số ccq đem hoán đổi), "ngay" (ngày đặt lệnh nếu nói rõ), "sau_gio": true nếu '
        'đặt sau 14h40.\n'
        '- "ban_quy": BÁN, rút tiền từ quỹ mở về tài khoản. "ma", "tien" (số tiền nhận về), "ccq" (số ccq bán, nếu có '
        'nói).\n'
        '- "doi_xong": hoán đổi quỹ chờ sang quỹ chính đã xong. "ngay_ban", "ngay_mua", "ccq" (số ccq quỹ chính nhận được, '
        'nếu có nói).\n'
        '- "sua_ccq": số ccq thực tế của lệnh quỹ vừa khớp. "ccq", "ma".\n'
        '- "quy_cho": để tiền vào, hoặc rút ra khỏi, quỹ chờ đầu tư. "tien", "chieu": "nap" | "rut".\n'
        "CÀI ĐẶT\n"
        '- "ngan_sach": đặt ngân sách mỗi tháng. "nhom" ("tổng", "hằng ngày" hoặc tên nhóm như "ăn uống"), "tien".\n'
        '- "ngay_luong": ngày nhận lương hằng tháng. "ngay_luong" (1–31), "tien".\n'
        "HỎI, XEM\n"
        '- "hoi": hỏi về các khoản chi, thu ĐÃ GHI (hết bao nhiêu, nhiều nhất, so sánh, liệt kê theo thời gian, nhóm).\n'
        + ('- "tra_loi": hỏi về tình hình tài chính (nợ, bao giờ trả xong, quỹ dự phòng, đầu tư lãi lỗ, nên mua bao nhiêu, '
           'tài sản, số dư, còn được tiêu, có mua được món gì không). "cau": câu trả lời 1–3 câu, xưng "bạn", CHỈ dùng số '
           'trong phần SỐ LIỆU bên dưới, viết số y như SỐ LIỆU (8k, 1,01tr, ~10/2037); không có số liệu thì nói chưa có. '
           '"man": màn hình liên quan (cùng danh sách của "xem"). Câu HỎI (bao nhiêu, bao giờ, khi nào, thế nào, được '
           'không, có nên) luôn là "tra_loi", không phải "xem".\n' if facts else "")
        + '- "xem": ra lệnh mở, xem một màn hình (mở…, xem…, cho xem…)' + ("" if facts else ", hoặc hỏi về nợ, tài sản, quỹ, kế hoạch") + '. "man" là '
        'một trong: tong_quan, chi_tieu (báo cáo chi tiêu; thêm "ky": ngay | tuan | thang | thangtruoc), tai_san, no, '
        'ke_hoach, chia_luong, du_phong, dau_tu, tiet_kiem, suc_khoe, lich_su, bieu_do, du_bao, ngan_sach, huong_dan.\n'
        '- "tro_chuyen": chào hỏi, cảm ơn, hỏi bot làm được gì, hoặc hỏi KHÁI NIỆM tài chính chung không cần số liệu của người dùng '
        '(lãi suất kép là gì, ETF là gì, lạm phát). "kieu": "xa_giao" | "khai_niem"; "cau": trả lời tiếng Việt, tối đa 4 câu, xưng "mình"/"bạn". '
        'KHÔNG nêu mã cổ phiếu hay quỹ cụ thể, KHÔNG khuyên mua bán, KHÔNG hứa lợi nhuận, KHÔNG nói giá hay tin tức hiện tại (không có dữ liệu: nói '
        'chưa có), chỉ giải thích chung.\n'
        '- "khac": không thuộc việc nào ở trên, hoặc không hiểu.\n'
        "Quy tắc: số tiền là số nguyên đồng (35k = 35000; 1tr2 = 1200000; 1tr287k = 1287000; 2 củ = 2000000; 1 tỷ = "
        "1000000000). Ngày viết YYYY-MM-DD (\"hôm qua\" là ngày trước hôm nay). Chỉ điền trường người dùng có nói, không "
        "tự đoán, không điền null. Câu thiếu thông tin thì VẪN chọn đúng việc và chỉ điền phần đã biết: bot sẽ hỏi phần "
        "còn thiếu. Một khoản chi chỉ có số tiền và nội dung là \"chi\", kể cả khi có chữ \"chuyển\", \"trả tiền\".\n"
        "Ví dụ:\n"
        'gửi tiết kiệm tcb 50tr lãi 4,7% kỳ 6 tháng → {"viec": "tiet_kiem", "ten": "TCB", "tien": 50000000, "lai": 4.7, '
        '"ky": 6}\n'
        'mua 2 vỉ vàng 0,1 chỉ hết 2tr476 → {"viec": "vang", "loai": "nhan", "chi": 0.2, "tien": 2476000}\n'
        'bán 0,5 chỉ vàng được 6tr7 → {"viec": "ban_vang", "chi": 0.5, "tien": 6700000}\n'
        'rút sổ tiết kiệm VCB được 51tr2 → {"viec": "tat_toan", "ten": "VCB", "tien": 51200000}\n'
        'sổ MB đáo hạn, rút hết về tài khoản → {"viec": "tat_toan", "ten": "MB"}\n'
        'bán 40 ccq VMEEF được 600k → {"viec": "ban_quy", "ma": "VMEEF", "ccq": 40, "tien": 600000}\n'
        'Nam trả mình 1tr → {"viec": "thu_no", "ten": "Nam", "tien": 1000000}\n'
        'vay anh Nam 10tr không lãi → {"viec": "no_moi", "ten": "anh Nam", "tien": 10000000, "lai": 0}\n'
        'mua trả góp xe máy 30tr mỗi tháng 2tr5 → {"viec": "no_moi", "ten": "xe máy", "tien": 30000000, "moi_thang": '
        '2500000}\n'
        'rút quỹ dự phòng 3tr đi khám bệnh → {"viec": "nhieu", "ds": [{"viec": "du_phong", "tien": 3000000, "chieu": '
        '"rut"}, {"viec": "chi", "tien": 3000000, "ghi_chu": "khám bệnh"}]}\n'
        'chuyển 5tr vào tiết kiệm → {"viec": "tiet_kiem", "tien": 5000000}\n'
        'trả nợ chú Tư 5tr → {"viec": "tra_no", "ten": "chú Tư", "tien": 5000000}\n'
        'chuyển khoản tiền nhà 5tr → {"viec": "chi", "tien": 5000000, "ghi_chu": "tiền nhà"}\n'
        'nạp 1tr vào quỹ dự phòng → {"viec": "du_phong", "tien": 1000000, "chieu": "nap"}\n'
        'chuyển 5tr từ VCB sang MoMo → {"viec": "chuyen_tk", "tu": "VCB", "den": "MoMo", "tien": 5000000}\n'
        'để 4tr vào quỹ chờ → {"viec": "quy_cho", "tien": 4000000, "chieu": "nap"}\n'
        'bán 1300 HAG giá 12 → {"viec": "co_phieu", "chieu": "ban", "ma": "HAG", "sl": 1300, "gia": 12}\n'
        'nhận lương 19tr, nạp 3tr quỹ dự phòng rồi ăn tối 200k → {"viec": "nhieu", "ds": [{"viec": "thu", "tien": '
        '19000000, "ghi_chu": "lương"}, {"viec": "du_phong", "tien": 3000000, "chieu": "nap"}, {"viec": "chi", "tien": '
        '200000, "ghi_chu": "ăn tối"}]}\n'
        'tháng này cà phê hết bao nhiêu → {"viec": "hoi"}\n'
        + ('còn nợ bao nhiêu → {"viec": "tra_loi", "cau": "Bạn còn nợ … (theo SỐ LIỆU)", "man": "no"}\n'
           'tháng này mua tai nghe 2tr được không → {"viec": "tra_loi", "cau": "… (so với số còn được tiêu, kế hoạch '
           'trong SỐ LIỆU)", "man": "chia_luong"}\n'
           'bao giờ trả xong thẻ → {"viec": "tra_loi", "cau": "Thẻ … trả xong khoảng … (theo SỐ LIỆU)", "man": "no"}\n'
           if facts else
           'tôi còn nợ bao nhiêu → {"viec": "xem", "man": "no"}\n')
        + 'mở sổ nợ → {"viec": "xem", "man": "no"}\n'
        'chào bot → {"viec": "tro_chuyen", "kieu": "xa_giao", "cau": "Chào bạn! Mình ghi chi tiêu, theo dõi nợ, tài sản…"}\n'
        'lãi suất kép là gì → {"viec": "tro_chuyen", "kieu": "khai_niem", "cau": "Lãi kép là lãi tính trên cả gốc lẫn lãi đã '
        'cộng dồn từ các kỳ trước…"}'
        + (("\n" + personal_context()) if personal else "") + (("\n" + people) if people else "")
        + (f"\nSỐ LIỆU (bot đã tính sẵn, đúng tới hôm nay):\n{facts}" if facts else ""))




def value_of(f, value):
    """Giá trị AI đưa cho một trường, đã kiểm tra theo kiểu trường; None nếu không dùng được."""
    if value is None or value == "":
        return None
    kind = f["kieu"]
    if kind == "tien":
        x = number_of(value)
        if x is None:
            found = parse_amount(str(value))
            x = found[0] if found else None
        return int(round(abs(x))) if x and 0 < abs(x) < 1e12 else None
    if kind == "so":
        x = number_of(value)
        return x if x is not None and 0 <= x < 1e9 else None
    if kind == "chu":
        s = " ".join(str(value).split())[:40]
        if s.islower() and f["ten"] == "ten":
            s = s[0].upper() + s[1:]  # "techcombank" -> "Techcombank"
        return s if s and plain(s) not in ("null", "none", "khong ro") else None
    if kind == "ngay":
        try:
            when = date.fromisoformat(str(value)[:10])
        except ValueError:
            m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(value))
            if not m:
                return None
            try:
                when = date(int(m[3]), int(m[2]), int(m[1]))
            except ValueError:
                return None
        return when.isoformat() if abs((when - chitieu_ctx.today()).days) < 3700 else None
    if kind == "chon":
        return value if value in [c[0] for c in choices(f)] else None
    if kind == "co":
        return True if value is True or str(value).lower() in ("true", "1", "co", "có") else None
    return None


def text_amounts(text):
    """(mọi số tiền code đọc được trong câu, riêng các số có ghi đơn vị như 35k, 2tr476), để soát số tiền AI đưa."""
    found = [(v, explicit) for v, explicit in (read_money(m) for m in MONEY.finditer(text or "")) if v]
    return [v for v, _ in found], [v for v, explicit in found if explicit]




def echo(job, jobs):
    """Việc thừa AI hay thêm sau một việc rút tiền: "chuyển về VCB" không số tiền, hoặc "thu" đúng số vừa rút."""
    cash_in = [j for j in jobs if j["viec"] in CASH_IN or (j["viec"] in ("quy_cho", "du_phong")
                                                            and j.get("chieu") == "rut")]
    if not cash_in or job in cash_in:
        return False
    if job["viec"] == "chuyen_tk" and not job.get("tien"):
        return True
    return job["viec"] == "thu" and any(job.get("tien") and job["tien"] == j.get("tien") for j in cash_in)


INTERNAL_FIELDS = frozenset({"muc", "lenh"})  # mã ngăn tài sản (đối chiếu), mã lệnh hoán đổi: do nút đặt, không lấy từ AI
BUTTON_ONLY = frozenset({"doi_chieu", "doi_chieu_sl"})  # việc chỉ bắt đầu từ nút; AI trả việc này cho câu mới thì coi như không hiểu


def clean(raw, text=None, ongoing=None):
    """JSON của AI -> việc hợp lệ: bỏ trường lạ, sai kiểu; số tiền chính đối chiếu với số code đọc được trong câu.
    Nhiều việc: {"viec": "_nhieu", "ds": [...]}; trả lời câu hỏi: {"viec": "tra_loi", "cau", "man"}. ongoing: việc đang làm dở (tin là câu
    trả lời cho việc đó), chỉ khi đó mới nhận việc chỉ mở bằng nút (BUTTON_ONLY)."""
    job = raw.get("viec") if isinstance(raw, dict) else None
    if job == "nhieu":
        pairs = [(x, clean(x)) for x in (raw.get("ds") or []) if isinstance(x, dict)][:6]
        pairs = [(x, j) for x, j in pairs if j["viec"] not in ("khac", "nhieu", "_nhieu")]
        pairs = [(x, j) for x, j in pairs if not echo(j, [k for _, k in pairs])]
        if len(pairs) == 1:
            return clean(pairs[0][0], text)  # một việc: đối chiếu số tiền với câu như thường
        return {"viec": "_nhieu", "ds": [j for _, j in pairs]} if pairs else {"viec": "khac"}
    if job == "tra_loi":
        answer = str(raw.get("cau") or "").strip()[:600]
        man = raw.get("man") if raw.get("man") in SCREENS else None
        if not answer:
            return {"viec": "xem", "man": man or "tong_quan"}
        return {"viec": "tra_loi", "cau": answer, **({"man": man} if man else {})}
    if job == "tro_chuyen":
        answer = str(raw.get("cau") or "").strip()
        kind = "khai_niem" if raw.get("kieu") == "khai_niem" else "xa_giao"
        return {"viec": "tro_chuyen", "kieu": kind, "cau": answer[:1200]} if answer else {"viec": "khac"}
    if job == "xem":
        man = raw.get("man")
        return {"viec": "xem", "man": man if man in SCREENS else "tong_quan",
                **({"ky": raw["ky"]} if raw.get("ky") in PERIODS else {})}
    if job == "khong_tieu":
        return {"viec": job, "ngay": "homqua" if raw.get("ngay") == "homqua" else "homnay"}
    if job in ("chi", "hoi", "xoa_cuoi"):
        a = {"viec": job}
        if job == "chi":  # câu không có số tiền mà AI vẫn đọc ra ("ăn phở ba lăm nghìn")
            for f in (F("tien", "tien"), F("ghi_chu", "chu"), F("ngay", "ngay")):
                v = value_of(f, raw.get(f["ten"]))
                if v is not None:
                    a[f["ten"]] = v
        return a
    if job not in JOBS:
        return {"viec": "khac"}
    if job in BUTTON_ONLY and job != ongoing:
        return {"viec": "khac"}  # việc chỉ mở bằng nút (cần mã ngăn tài sản): AI không tự chọn được ngăn nào
    a = {"viec": job}
    for f in JOBS[job]["truong"]:
        if f["ten"] in INTERNAL_FIELDS:
            continue  # mã nội bộ chỉ nút bấm đặt; AI đoán mã sẽ sửa nhầm ngăn, nhầm lệnh
        v = value_of(f, raw.get(f["ten"]))
        if v is not None:
            a[f["ten"]] = v
    seen, explicit = text_amounts(text) if text else ([], [])
    sure = explicit or seen  # số có ghi đơn vị đáng tin hơn số trơn
    if a.get("tien") and a["tien"] not in seen and len(sure) == 1 and sure[0] >= 1000:
        a["tien"] = int(sure[0])  # câu chỉ có một số tiền mà AI đọc khác: tin số code đọc
    return a


def ask_ai(text, day, context=None, personal=True, people=None, facts=None):
    """Nhờ AI hiểu một tin thành việc. context=(việc đang dở, câu bot vừa hỏi hoặc None): tin là câu trả lời/lời sửa.
    people: thay tên nợ, tài khoản, quỹ của người dùng (đo bằng interface/danhgia/benchmark.py dùng ngữ cảnh mẫu); facts: số liệu tài chính."""
    system = prompt(day, personal and people is None, facts, people)
    if context:
        doing, asked = context
        system += ("\nĐang làm dở việc này: " + repr({k: v for k, v in doing.items() if not k.startswith("_")})
                   + (f". Bot vừa hỏi: «{asked}»" if asked else ". Người dùng muốn sửa lại")
                   + ". Tin dưới đây là câu trả lời hoặc lời sửa: trả về JSON ĐẦY ĐỦ của việc đó sau khi cập nhật (giữ các "
                   "trường không đổi). Nếu tin là một việc khác hẳn thì trả JSON của việc mới.")
    out, model = ai_client.chat(system, text, timeout=15, budget=25)
    raw = ai_client.first_json(out)
    if not isinstance(raw, dict):
        raise RuntimeError(f"AI trả lời không đúng dạng: {out[:100]!r}")
    print(f"[hiểu] {model}: {raw.get('viec')}", file=sys.stderr)
    return clean(raw, None if context else text, context[0]["viec"] if context else None)


# ---- Trạng thái hội thoại, thẻ xác nhận --------------------------------------------------

def chat_key(chat):
    return keys.conversation(chat)


def forget_memory(chat):
    memory_repo.clear(chat)


def state(chat):
    return kho.get(chat_key(chat))


def forget(chat):
    if kho.ready() and state(chat) is not None:
        kho.delete(chat_key(chat))


def choices(f):
    return (f["chon"]() if callable(f["chon"]) else f["chon"]) or []


def field(job, name):
    return next((f for f in JOBS[job]["truong"] if f["ten"] == name), None)


def num(x):
    return f"{float(x):g}".replace(".", ",")


def price_dong(x):
    """Giá cổ phiếu: 12 hay 95,5 là nghìn đồng; từ 1.000 trở lên là đồng."""
    return x * 1000 if x < 1000 else x


def missing(a):
    """Trường kế tiếp cần hỏi: trường bắt buộc còn thiếu, rồi trường nên hỏi một lần (chưa bỏ qua)."""
    job = a["viec"]
    if job == "chi":
        return None if a.get("tien") else F("tien", "tien", "Khoản chi bao nhiêu tiền?")
    if job == "quy":  # mua cần số tiền; hoán đổi cần số ccq
        need = "ccq" if a.get("chieu") == "hoan_doi" else "tien"
        if a.get(need) is None:
            f = dict(field(job, need))
            f["hoi"] = "Hoán đổi bao nhiêu ccq?" if need == "ccq" else "Số tiền mua bao nhiêu?"
            return f
        return None
    fields = JOBS[job]["truong"]
    for f in fields:
        if f["can"] and a.get(f["ten"]) is None:
            return f
    if job == "chuyen_tk" and not a.get("tu") and main_name() is None:
        return field(job, "tu")  # chưa có tài khoản chính: phải biết tiền đi từ đâu
    for f in fields:
        if f["goi"] and a.get(f["ten"]) is None and f["ten"] not in a.get("_bo", []):
            return f
    return None


def show(f, v):
    name = f["ten"]
    if f["kieu"] == "tien":
        return ("trả " if name == "moi_thang" else "") + vnd(v) + ("/tháng" if name == "moi_thang" else "")
    if name == "lai":
        return f"lãi {num(v)}%/năm" if v else "không lãi"
    if name == "ky":
        return f"{int(v)} tháng" if v else "không kỳ hạn"
    if name == "chi":
        return f"{num(v)} chỉ"
    if name == "sl":
        return f"{vn_num(v, 0)} cp"
    if name in ("gia", "gia_von"):
        return ("giá vốn " if name == "gia_von" else "giá ") + vn_num(price_dong(v), 0) + "đ"
    if name == "ccq":
        return f"{num(v)} ccq"
    if name == "ngay_luong":
        return f"ngày {int(v)}"
    if f["kieu"] == "chon":
        return dict(choices(f)).get(v, str(v))
    if f["kieu"] == "ngay":
        return f"ngày {v[8:]}/{v[5:7]}"
    if name == "chinh":
        return "tài khoản chính"
    if name in ("tu", "den"):
        return ("từ " if name == "tu" else "sang ") + html.escape(str(v))
    if f["kieu"] == "co":
        return "sau 14h40"
    return html.escape(str(v))


def known(a):
    """'🐷 Sổ tiết kiệm: VCB · 100.000.000đ' từ các trường đã có."""
    spec = JOBS[a["viec"]]
    parts = [show(f, a[f["ten"]]) for f in spec["truong"] if a.get(f["ten"]) is not None and f["ten"] not in ("lenh", "muc")]
    return spec["nhan"] + (": " + " · ".join(parts) if parts else "")


def fund_names():
    """{"cho": mã quỹ chờ, "chinh": mã quỹ chính} để điền vào câu hỏi."""
    try:
        cfg = features.dautu().config()
        return {"cho": (features.dautu().side(cfg) or {}).get("ma") or "quỹ chờ", "chinh": cfg.get("ma") or "quỹ chính"}
    except Exception as e:
        print(f"[lỗi] tên quỹ: {e!r}", file=sys.stderr)
        return {"cho": "quỹ chờ", "chinh": "quỹ chính"}


def question(a, f):
    opts = choices(f)
    rows = [[(label, f"y:tl:{f['ten']}:{i}") for i, (_, label) in enumerate(opts)][j:j + 3] for j in range(0, len(opts), 3)]
    last = ([("⏭ Bỏ qua", f"y:bo:{f['ten']}")] if not f["can"] else []) + [("❌ Thôi", "y:thoi")]
    ask = a.get("_hoi") or (f["hoi"].format(**fund_names()) if "{" in f["hoi"] else f["hoi"])
    return f"{known(a)}\n❓ <b>{ask}</b>", rows + [last]


def describe(a):
    """Câu mô tả việc trên thẻ xác nhận."""
    job, esc = a["viec"], html.escape
    money = vnd(a["tien"]) if a.get("tien") else ""
    if job == "du_phong":
        out = a.get("chieu") == "rut"
        return f"🛟 {'Rút' if out else 'Chuyển'} <b>{money}</b> {'khỏi' if out else 'vào'} quỹ dự phòng"
    if job == "tiet_kiem":
        start = f", gửi ngày {a['ngay'][8:]}/{a['ngay'][5:7]}/{a['ngay'][:4]}" if a.get("ngay") else ""
        return (f"🐷 Sổ tiết kiệm <b>{esc(a['ten'])}</b>: <b>{money}</b>, lãi {num(a['lai'])}%/năm, "
                + (f"kỳ hạn {int(a['ky'])} tháng" if a.get("ky") else "không kỳ hạn") + start)
    if job == "tai_khoan":
        return f"🏦 Số dư <b>{esc(a['ten'])}</b> hiện là <b>{money}</b>" + (" (tài khoản chính)" if a.get("chinh") else "")
    if job == "vang":
        kind = "vàng miếng SJC" if a["loai"] == "sjc" else "vàng nhẫn 24k"
        paid = ""
        warn = ""
        if a.get("tien"):
            per = a["tien"] / (a["chi"] / 10) / 1e6
            paid = f", trả <b>{money}</b> (≈ {vn_num(per, 2)} triệu/lượng)"
            if not GOLD_PRICE[0] <= per <= GOLD_PRICE[1]:
                warn = (f"\n⚠️ Giá ~{vn_num(per, 2)} triệu/lượng có vẻ sai (thường {GOLD_PRICE[0]}–{GOLD_PRICE[1]}): "
                        "kiểm tra số chỉ và tổng tiền, bấm ✏️ Sửa nếu nhầm")
        return f"🥇 Mua <b>{num(a['chi'])} chỉ</b> {kind}{paid}{warn}"
    if job == "co_phieu":
        cost = f", giá vốn {vn_num(price_dong(a['gia_von']), 0)}đ" if a.get("gia_von") else ""
        return (f"📈 {'Bán' if a['chieu'] == 'ban' else 'Mua'} <b>{vn_num(a['sl'], 0)} {esc(a['ma'].upper())}</b> giá "
                f"<b>{vn_num(price_dong(a['gia']), 0)}đ</b>{cost}")
    if job == "quy":
        when = (f", đặt ngày {a['ngay'][8:]}/{a['ngay'][5:7]}" if a.get("ngay") else "") + (
            " sau 14h40" if a.get("sau_gio") else "")
        if a.get("chieu") == "hoan_doi":
            return f"💹 Hoán đổi <b>{num(a['ccq'])} ccq</b> từ quỹ chờ sang quỹ chính{when}"
        return f"💹 Mua quỹ <b>{esc((a.get('ma') or fund_code() or 'quỹ đang đầu tư').upper())}</b>: <b>{money}</b>{when}"
    if job == "no_moi":
        extra = (f", mỗi tháng trả {vnd(a['moi_thang'])}" if a.get("moi_thang") else "") + (
            "" if a.get("lai") is None else ", không lãi" if not a["lai"] else f", lãi {num(a['lai'])}%/năm") + (
            f", hạn ngày {int(a['ngay_tra'])}" if a.get("ngay_tra") else "")
        return f"💳 Khoản nợ <b>{esc(a['ten'])}</b>: còn nợ <b>{money}</b>{extra}"
    if job == "chi":
        return f"🧾 Chi <b>{money}</b>" + (f" {esc(a['ghi_chu'])}" if a.get("ghi_chu") else "")
    if job == "thu":
        return f"💰 Thu <b>{money}</b>" + (f" {esc(a['ghi_chu'])}" if a.get("ghi_chu") else "")
    if job == "tra_no":
        return f"💳 Trả nợ <b>{esc(a.get('ten') or '')}</b> {money}"
    if job == "ban_vang":
        kind = (" miếng SJC" if a.get("loai") == "sjc" else " nhẫn") if a.get("loai") else ""
        return f"🥇 Bán {num(a['chi']) + ' chỉ' if a.get('chi') else 'hết'} vàng{kind}, nhận <b>{money}</b>"
    if job == "tat_toan":
        early = None if money else features.taisan().early_close_date(a["ten"], chitieu_ctx.today())
        return f"🐷 Tất toán sổ <b>{esc(a['ten'])}</b>" + (
            f", nhận <b>{money}</b>" if money else
            f" (gốc + lãi không kỳ hạn: sổ chưa tới hạn {early:%d/%m/%Y})" if early else " (gốc + lãi tới hôm nay)")
    if job == "ban_quy":
        return (f"💹 Bán {num(a['ccq']) + ' ccq ' if a.get('ccq') else ''}<b>{esc(a['ma'].upper())}</b>, nhận "
                f"<b>{money}</b>")
    if job == "thu_no":
        return f"🤝 <b>{esc(a['ten'])}</b> trả <b>{money}</b>"
    if job == "xoa_tai_san":
        return f"🗑 Xóa <b>{esc(a['ten'])}</b> khỏi tài sản"
    if job == "doi_xong":
        order = switch_order(a)
        if not order:
            return "🔁 Không thấy lệnh hoán đổi nào đang chờ"
        return features.dautu().switch_preview(order["id"], date.fromisoformat(a["ngay_ban"]), date.fromisoformat(a["ngay_mua"]),
                                         a.get("ccq"))
    if job == "quy_cho":
        out = a.get("chieu") == "rut"
        code = fund_code()
        return (f"📈 {'Rút' if out else 'Để'} <b>{money}</b> {'khỏi' if out else 'vào'} quỹ chờ đầu tư"
                + (f" {esc(code)}" if code else ""))
    if job == "chuyen_tk":
        main = main_name()
        src = a.get("tu") or main or "?"
        return f"🔁 Chuyển <b>{money}</b> từ <b>{esc(src)}</b> sang <b>{esc(a['den'])}</b>"
    if job == "cho_vay":
        return f"🤝 Cho <b>{esc(a['ten'])}</b> vay <b>{money}</b>"
    if job == "ngan_sach":
        return f"🎯 Ngân sách <b>{esc(a['nhom'])}</b>: <b>{money}</b> mỗi tháng"
    if job == "ngay_luong":
        return f"💼 Lương về ngày <b>{int(a['ngay_luong'])}</b> hằng tháng, khoảng <b>{money}</b>"
    return known(a)


def fund_code():
    try:
        return features.dautu().config().get("ma")
    except Exception:
        return None


def big_side_buy(a):
    """Mua quỹ chờ một khoản lớn (từ 3 lần tiền góp mỗi tháng): gợi ý rải dần sang quỹ chính."""
    try:
        dt = features.dautu()
        cfg = dt.config()
        side = dt.side(cfg)
        if a["viec"] != "quy" or a.get("chieu") == "hoan_doi" or not side or (a.get("ma") or "").upper() != side["ma"]:
            return None
        monthly = dt.total_of(cfg, dt.ym_of(chitieu_ctx.today()))
        return cfg["ma"] if risk.big_side_buy(a.get("tien", 0), monthly) else None
    except Exception as e:
        print(f"[lỗi] xét khoản mua lớn: {e!r}", file=sys.stderr)
        return None


def money_move(a):
    """Tiền của việc này đi ra (âm) hay về (dương) tài khoản chính bao nhiêu; 0 nếu không liên quan."""
    job = a["viec"]
    if job == "du_phong" and a.get("tien"):
        return a["tien"] if a.get("chieu") == "rut" else -a["tien"]
    if job in ("tiet_kiem", "cho_vay", "vang") and a.get("tien"):
        return -a["tien"]
    if job in ("ban_vang", "tat_toan", "ban_quy", "thu_no") and a.get("tien"):
        return a["tien"]
    if job == "quy_cho" and a.get("tien"):
        return a["tien"] if a.get("chieu") == "rut" else -a["tien"]
    if job == "co_phieu" and a.get("sl") and a.get("gia"):
        if features.taisan().broker_cash(features.taisan().load()):
            return 0  # tiền đi, về tài khoản chứng khoán
        value = a["sl"] * price_dong(a["gia"])
        return value if a.get("chieu") == "ban" else -value
    return 0


def source(a):
    """(dòng nguồn tiền trên thẻ, nhãn nút đổi) hoặc None nếu chưa có tài khoản chính hoặc việc không đụng tiền."""
    delta = money_move(a)
    if not delta:
        return None
    try:
        ts = features.taisan()
        main = ts.main_account()
        if not main:
            return None
        name, left = html.escape(main["ten"]), ts.main_balance(main)
    except Exception as e:
        print(f"[lỗi] tài khoản chính: {e!r}", file=sys.stderr)
        return None
    if a.get("san"):
        return (f"🏦 Tiền có sẵn, không {'cộng vào' if delta > 0 else 'trừ'} {name}",
                f"🔁 {'Về' if delta > 0 else 'Lấy từ'} {main['ten'][:20]}")
    line = (f"🏦 Về <b>{name}</b> → ~{ts.short(left + delta)}" if delta > 0 else
            f"🏦 Từ <b>{name}</b> → còn ~{ts.short(left + delta)}")
    return line, ("🔁 Không cộng vào tài khoản nào" if delta > 0 else "🔁 Tiền có sẵn, không trừ")


MANY_JOBS = ("chi", "thu") + tuple(JOBS)  # việc làm được trong một câu nhiều việc


def start_many(jobs, chat, now):
    """Một câu nhiều việc: hỏi lần lượt phần còn thiếu của từng việc, rồi một thẻ chung, bấm ✅ một lần làm hết."""
    jobs = [j for j in jobs if j.get("viec") in MANY_JOBS]
    if not jobs:
        return unsure("")
    if len(jobs) == 1:
        return advance(jobs[0], chat, now)
    for i, job in enumerate(jobs):
        if missing(job):
            job["_nhom"] = {"ds": [None if k == i else j for k, j in enumerate(jobs)], "i": i}
            return advance(job, chat, now)
    cid = kho.command("INCR", keys.CARD_COUNTER)
    common.put_card(cid, {"viec": "_nhieu", "ds": jobs})
    lines = [f"{i}. {describe(job)}" for i, job in enumerate(jobs, 1)]
    return ("Mình hiểu là:\n" + "\n".join(lines),
            [[(f"✅ Đúng, làm cả {len(jobs)} việc", f"y:ok:{cid}"), ("❌ Thôi", f"y:huy:{cid}")]])


def run_many(jobs, now, chat):
    """Làm lần lượt các việc của một câu nhiều việc; trả một tin gộp."""
    out = []
    for job in jobs:
        try:
            if job["viec"] == "chi":
                reply = chitieu_bot.record_text(dated(job, f"{job['tien']}đ {job.get('ghi_chu') or 'khoản chi'}", now.date()),
                                       now)
            elif job["viec"] == "thu":
                reply = chitieu_bot.record_text("+ " + dated(job, f"{job['tien']}đ {job.get('ghi_chu') or 'thu nhập'}",
                                                    now.date()), now)
            else:
                reply = run(job, now, chat)
        except Exception as e:
            print(f"[lỗi] làm việc {job.get('viec')}: {e!r}", file=sys.stderr)
            reply = f"⚠️ Chưa làm được: {describe(job)}"
        text = reply[0] if isinstance(reply, tuple) else reply
        out.append(text.split("\n🔥")[0])  # bỏ dòng chuỗi ngày ghi lặp lại ở mỗi khoản
    return "\n\n".join(out), [[("🏠 Hôm nay", "m:home"), ("💰 Tiền của tôi", "m:tien")]]


ANSWER_LINKS = {"no": "no:xem", "du_phong": "dp:xem", "dau_tu": "dt:xem", "tai_san": "m:tien", "ke_hoach": "m:lt",
                "chia_luong": "kh:chia", "du_bao": "db", "tong_quan": "m:home", "chi_tieu": "m:chi", "tiet_kiem": "tk:xem",
                "suc_khoe": "ts:sk", "ngan_sach": "m:ns"}


def answer(a):
    """Trả lời thẳng câu hỏi tài chính (AI viết từ số liệu bot tính sẵn), kèm nút mở màn hình liên quan."""
    link = ANSWER_LINKS.get(a.get("man"))
    return f"💬 {html.escape(a['cau'])}", [[("🔎 Xem chi tiết", link), chitieu_ctx.BACK] if link else [chitieu_ctx.BACK]]


def card(a, chat, cid=None):
    """Thẻ "Mình hiểu là…": lưu việc, chờ bấm ✅ mới ghi."""
    cid = cid or kho.command("INCR", keys.CARD_COUNTER)
    common.put_card(cid, a)
    rows = [[("✅ Đúng, ghi lại", f"y:ok:{cid}"), ("✏️ Sửa", f"y:sua:{cid}"), ("❌ Thôi", f"y:huy:{cid}")]]
    main = big_side_buy(a)
    if main:
        rows.insert(1, [(f"🔁 Ghi và rải 80% sang {main} trong 3 tháng", f"y:ok:{cid}:rai")])
    text = describe(a)
    src = source(a)
    if src:
        text += "\n" + src[0]
        rows.insert(1, [(src[1], f"y:nguon:{cid}")])
    if a["viec"] == "tai_khoan" and not a.get("chinh") and no_main():
        rows.insert(1, [("✅ Ghi, là tài khoản chính (lương về, hay tiêu)", f"y:ok:{cid}:chinh")])
    head = "📷 Đọc từ ảnh, kiểm tra lại giúp mình:" if a.get("_anh") else "Mình hiểu là:"
    return f"{head}\n{text}", rows


def switch_order(a):
    """Lệnh hoán đổi của việc doi_xong: theo mã lệnh (nút bấm), không có thì lệnh đang chờ gần nhất, không có nữa thì
    lệnh hoán đổi gần nhất (sửa lại lệnh bản cũ đã tính khớp cùng một ngày)."""
    try:
        dt = features.dautu()
        cfg = dt.config()
        if a.get("lenh"):
            return next((o for o in cfg.get("lenh", []) if o["id"] == int(a["lenh"]) and o.get("loai") == "doi"), None)
        pending = dt.open_switches(cfg) or [o for o in cfg.get("lenh", []) if o.get("loai") == "doi"]
        return pending[-1] if pending else None
    except Exception as e:
        print(f"[lỗi] lệnh hoán đổi: {e!r}", file=sys.stderr)
        return None


def main_name():
    try:
        main = features.taisan().main_account()
        return main["ten"] if main else None
    except Exception as e:
        print(f"[lỗi] tài khoản chính: {e!r}", file=sys.stderr)
        return None


def no_main():
    try:
        return features.taisan().main_account() is None
    except Exception:
        return False


def job_signal(a):
    """Tín hiệu rủi ro của một việc trợ lý đã hiểu (domain/chitieu/risk.py)."""
    amount = a.get("tien") if isinstance(a.get("tien"), (int, float)) else 0
    return risk.Signal(amount=amount, direction=risk.THU if a["viec"] == "thu" else risk.CHI,
                       source=risk.ANH if a.get("_anh") else risk.AI, job=a["viec"])


def needs_card(a):
    """Việc này phải qua thẻ "Mình hiểu là…" (đổi tài sản, nợ, đầu tư; khoản thu/trả nợ lớn; đọc từ ảnh)?"""
    return risk.decide(job_signal(a)) != risk.GHI_NGAY


def advance(a, chat, now):
    """Bước kế tiếp của một việc: hỏi trường còn thiếu, hoặc hiện thẻ xác nhận, hoặc làm luôn."""
    f = missing(a)
    if f:
        kho.put(chat_key(chat), {"viec": a, "hoi": f["ten"]}, STATE_SECONDS)
        return question(a, f)
    forget(chat)
    if a.get("_nhom"):  # việc trong một câu nhiều việc vừa đủ thông tin: quay lại cả nhóm
        group = a.pop("_nhom")
        group["ds"][group["i"]] = a
        return start_many(group["ds"], chat, now)
    if needs_card(a):
        return card(a, chat)
    return run(a, now, chat)


def start(job, chat, now, **preset):
    """Bắt đầu một việc từ nút bấm: bot hỏi lần lượt từng trường."""
    return advance({"viec": job, **preset}, chat, now)


# ---- Thực hiện ---------------------------------------------------------------------------

def dated(a, text, day):
    """Thêm ngày vào đầu câu ghi sổ nếu việc có ngày khác hôm nay."""
    when = a.get("ngay")
    if when and when != day.isoformat() and when < day.isoformat():
        return f"{when[8:]}/{when[5:7]} {text}"
    return text


def run(a, now, chat, option=None):
    """Thực hiện một việc đã đủ trường; trả câu trả lời (chữ, hoặc (chữ, nút))."""
    job, day = a["viec"], now.date()
    ts = features.taisan()
    if job == "thu":
        return chitieu_bot.record_text("+ " + dated(a, f"{a['tien']}đ {a.get('ghi_chu') or 'thu nhập'}", day), now)
    if job == "tra_no":
        return chitieu_bot.record_text(dated(a, f"{a['tien']}đ trả nợ {a['ten']}", day), now)
    paid = not a.get("san")  # tiền đi từ (về) tài khoản chính, nếu có
    if job == "du_phong":
        note = features.duphong().change(-a["tien"] if a.get("chieu") == "rut" else a["tien"], day, from_main=paid)
        return note, [[("🛟 Quỹ dự phòng", "dp:xem"), chitieu_ctx.BACK]]
    if job == "tiet_kiem":
        data = ts.load()
        start_day = date.fromisoformat(a["ngay"]) if a.get("ngay") else day
        note = ts.add_saving_item(data, a["ten"], a["tien"], a["lai"], int(a.get("ky") or 0), start_day)
        moved = ts.move_main(data, -a["tien"], f"sổ tiết kiệm {a['ten']}", day) if paid else None
        ts.save(data)
        return note + (f"\n{moved}" if moved else ""), [[("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]
    if job in ("tai_khoan", "cho_vay"):
        data = ts.load()
        name = a["ten"] if job == "tai_khoan" else f"Cho {a['ten']} vay"
        note = (ts.add_simple(data, "tien", [name, f"{a['tien']}đ"]) if job == "tai_khoan"
                else ts.add_loan(data, a["ten"], a["tien"]))  # cho vay thêm thì cộng dồn, không ghi đè
        if not note:
            return "⚠️ Chưa ghi được, thử lại với tên ngắn hơn nhé"
        if job == "cho_vay" and paid:
            moved = ts.move_main(data, -a["tien"], f"cho {a['ten']} vay", day)
            note += f"\n{moved}" if moved else ""
        if job == "tai_khoan" and (a.get("chinh") or option == "chinh"):
            item = next(it for it in data["items"] if it["loai"] == "tien" and ts.same_name(it["ten"], name[:30]))
            if ts.can_be_main(item) and not item.get("chinh"):
                ts.set_main(data, item)
                note += "\n🏦 Đã đặt làm tài khoản chính"
        ts.save(data)
        return note, [[("🏦 Tài khoản chính", "ts:chinh"), ("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]
    if job == "vang":
        args = [a["loai"], num(a["chi"]), "chi"]
        if a.get("tien"):
            args.append(f"{a['tien'] / (a['chi'] / 10) / 1e6:.2f}".replace(".", ","))
            args.append(f"{day.day}/{day.month}/{day.year}")  # mua hôm nay: ghi ngày mua
        note = ts.add_gold(args)
        if note and a.get("tien") and paid:
            data = ts.load()
            moved = ts.move_main(data, -a["tien"], f"mua {num(a['chi'])} chỉ vàng", day)
            if moved:
                ts.save(data)
                note += f"\n{moved}"
        return (note or "⚠️ Chưa ghi được số vàng này", [[("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]])
    if job == "co_phieu":
        return run_stock(a, now)
    if job == "quy_cho":
        dt = features.dautu()
        cfg = dt.config()
        if not dt.active(cfg):
            return "Chưa bật đầu tư quỹ định kỳ nên chưa có quỹ chờ.", [[("📈 Đầu tư", "dt:xem"), chitieu_ctx.BACK]]
        notes = []
        if a.get("chieu") == "rut":
            taken, left = dt.take_money(cfg, a["tien"], to_main=paid, notes=notes)
            head = f"✅ Đã rút {vnd(taken)} khỏi quỹ chờ {cfg['ma']}, còn {vnd(left)}"
        else:
            left = dt.add_money(cfg, a["tien"], dt.current_period(cfg), from_main=paid, notes=notes)
            dt.save(cfg)
            head = f"✅ Đã để {vnd(a['tien'])} vào quỹ chờ {cfg['ma']}: {vnd(left)}"
        return "\n".join([head] + notes), [[("📈 Đầu tư", "dt:xem"), chitieu_ctx.BACK]]
    if job == "chuyen_tk":
        return run_transfer(a, now, chat)
    if job == "quy":
        return run_fund(a, now, option)
    if job == "ban_vang":
        return ts.sell_gold(a.get("chi"), a["tien"], now, a.get("loai"), paid), [[("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]
    if job == "tat_toan":
        return ts.close_saving(a["ten"], a.get("tien"), now, paid), [[("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]
    if job == "ban_quy":
        return ts.sell_fund(a["ma"], a["tien"], a.get("ccq"), now, paid), [[("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]
    if job == "thu_no":
        return ts.collect_loan(a["ten"], a["tien"], now, paid), [[("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]
    if job == "xoa_tai_san":
        return ts.remove_named(a["ten"]), [[("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]
    if job in ("doi_chieu", "doi_chieu_sl"):
        from interface.doichieu import reconcile as doichieu
        return doichieu.set_value(a["muc"], a["gia_tri"], now)
    if job == "doi_xong":
        order = switch_order(a)
        if not order:
            return "Không thấy lệnh hoán đổi nào đang chờ", [[("📈 Đầu tư", "dt:xem"), chitieu_ctx.BACK]]
        note = features.dautu().finish_switch(order["id"], date.fromisoformat(a["ngay_ban"]),
                                        date.fromisoformat(a["ngay_mua"]), a.get("ccq"))
        return note, [[("📈 Đầu tư", "dt:xem"), ("🧾 Lệnh", "dt:ls")]]
    if job == "sua_ccq":
        return features.dautu().fix_units(f"{num(a['ccq'])} {a.get('ma') or ''}".strip()), [[("📈 Đầu tư", "dt:xem")]]
    if job == "no_moi":
        due = int(a["ngay_tra"]) if a.get("ngay_tra") and 1 <= a["ngay_tra"] <= 31 else None
        info = {"ten": a["ten"][:30], "con": a["tien"], "thang": a.get("moi_thang"),
                "lai": float(a["lai"]) if a.get("lai") is not None else None, "ngay_tra": due}
        reply = features.sono().declare_info_with_prompt(info, day)
        text, rows = reply if isinstance(reply, tuple) else (reply, [])
        return text, rows + [[("💳 Sổ nợ", "no:xem"), chitieu_ctx.BACK]]
    if job == "ngan_sach":
        return chitieu_commands.ngansach([*str(a["nhom"]).split(), str(a["tien"])])
    if job == "ngay_luong":
        return ts.luong([str(int(a["ngay_luong"])), f"{a['tien']}đ"])
    return "⚠️ Việc này bot chưa làm được"


def run_transfer(a, now, chat):
    """Chuyển giữa hai tài khoản tiền của mình: trừ nơi đi, cộng nơi đến (tài khoản đến chưa có thì tạo)."""
    ts, day = features.taisan(), now.date()
    data = ts.load()
    src = ts.find_account(data, a["tu"]) if a.get("tu") else ts.main_account(data)
    if src is None:
        if a.get("tu"):
            return f"Không thấy tài khoản «{html.escape(a['tu'])}» trong 💼 Tài sản. Thêm trước: «tài khoản {html.escape(a['tu'])} còn 10tr»"
        f = field("chuyen_tk", "tu")  # chưa có tài khoản chính: hỏi tiền đi từ đâu
        kho.put(chat_key(chat), {"viec": a, "hoi": "tu"}, STATE_SECONDS)
        return question(a, f)
    dst = ts.find_account(data, a["den"])
    if dst is src:
        return "Tài khoản đi và đến là một, không có gì để chuyển"
    if dst and (dst.get("duphong") or dst.get("dautu")):  # vào quỹ dự phòng, quỹ chờ: làm như việc riêng
        job = "du_phong" if dst.get("duphong") else "quy_cho"
        if src.get("chinh"):
            return run({"viec": job, "tien": a["tien"], "chieu": "nap"}, now, chat)
        reply = run({"viec": job, "tien": a["tien"], "chieu": "nap", "san": True}, now, chat)
        data = ts.load()
        src = ts.find_account(data, a["tu"])
        src["tien"] -= a["tien"]
        ts.save(data)
        text, rows = reply if isinstance(reply, tuple) else (reply, None)
        return text + f"\n🏦 {html.escape(src['ten'])} còn {vnd(src['tien'])}", rows
    created = dst is None
    if created:
        dst = {"id": ts.new_id(data), "loai": "tien", "ten": a["den"][:30], "tien": 0, "ngay": day.isoformat()}
        data["items"].append(dst)
    lines = [f"✅ Đã chuyển {vnd(a['tien'])} từ {html.escape(src['ten'])} sang {html.escape(dst['ten'])}"
             + (" (tài khoản mới)" if created else "")]
    for it, delta in ((src, -a["tien"]), (dst, a["tien"])):
        if it.get("chinh"):
            lines.append(ts.move_main(data, delta, f"{'sang ' + dst['ten'] if delta < 0 else 'từ ' + src['ten']}", day))
        else:
            it["tien"] += delta
            it["ngay"] = day.isoformat()
            lines.append(f"🏦 {html.escape(it['ten'])}: {vnd(it['tien'])}")
    ts.save(data)
    return "\n".join(lines), [
        [("💼 Tài sản", "m:ts"), chitieu_ctx.BACK]]


def run_stock(a, now):
    ts = features.taisan()
    code, qty, price = a["ma"].upper(), int(a["sl"]), int(round(price_dong(a["gia"])))
    if a["chieu"] == "ban" and a.get("gia_von"):
        data = ts.load()
        if not any(it["loai"] in ("cp", "etf") and it["ma"] == code for it in data["items"]):
            # chưa khai báo mã này: thêm theo giá vốn rồi mới bán, để tính được lãi lỗ
            note = ts.add_holding(data, "cp", [code, str(qty), str(int(round(price_dong(a["gia_von"]))))])
            if not note or not note.startswith("✅"):
                return note or f"⚠️ Chưa ghi được mã {html.escape(code)}"
            ts.save(data)
    reply = ts.trade(f"{'bán' if a['chieu'] == 'ban' else 'mua'} {qty} {code} giá {price}", now, pay_main=not a.get("san"))
    return reply or f"⚠️ Không thấy mã {html.escape(code)} trên sàn, kiểm tra lại mã cổ phiếu nhé"


def run_fund(a, now, option=None):
    dt = features.dautu()
    cfg = dt.config()
    if not dt.active(cfg):
        return ("Chưa bật đầu tư quỹ định kỳ nên mình chưa ghi được lệnh quỹ. Bấm nút để xem cách bật.",
                [[("📈 Đầu tư", "dt:xem"), chitieu_ctx.BACK]])
    side = dt.side(cfg)
    code = (a.get("ma") or cfg["ma"]).upper()
    fund = side if side and code == side["ma"] else None
    swap = a.get("chieu") == "hoan_doi"
    if swap and not side:
        return "Quỹ chờ đang là tiền gửi nên không có gì để hoán đổi."
    if not swap and code != cfg["ma"] and not fund:
        return (f"Bot đang theo dõi {cfg['ma']}" + (f" và {side['ma']}" if side else "")
                + f", chưa theo dõi {html.escape(code)}. Quỹ khác thì khai báo ở 💼 Tài sản.")
    when = ""
    if a.get("ngay"):
        d = date.fromisoformat(a["ngay"])
        when = f"{d.day}/{d.month}"
    if a.get("sau_gio"):
        when += " sau 14h40"
    spec = dt.order_spec(cfg, when, now, side if swap else fund)
    if isinstance(spec, str):
        return spec
    day, trading, ym = spec
    if swap:
        return dt.record_switch(a["ccq"], trading, now, ym, day), [[("📈 Đầu tư", "dt:xem")]]
    if option == "rai" and fund:
        text = f"{a['tien']}đ {when}".strip()
        return dt.restructure(cfg, text, parse_amount(text), now), [[("📈 Đầu tư", "dt:xem")]]
    return dt.record_order(a["tien"], trading, now, ym, day, fund=fund), [[("📈 Đầu tư", "dt:xem"), ("🧾 Lệnh", "dt:ls")]]


def screen(a, text, now):
    """Mở màn hình theo việc "xem"."""
    day, name = now.date(), a.get("man")
    menu = features.menu()
    if name == "chi_tieu":
        return chitieu_ctx.report(a.get("ky") or "thang", day)[0], chitieu_ctx.REPORT_BUTTONS
    direct = {"tong_quan": "home", "tai_san": "tien", "no": "no", "ke_hoach": "lt"}
    if name in direct:
        return menu.screen(direct[name], day)
    makers = {
        "chia_luong": lambda: features.kehoach().plan(day), "du_phong": lambda: features.duphong().text(day),
        "dau_tu": lambda: features.dautu().view(), "tiet_kiem": lambda: features.tietkiem().view(day),
        "suc_khoe": lambda: features.taisan().health(day), "lich_su": lambda: chitieu_commands.lichsu([]),
        "bieu_do": lambda: features.phantich().chart_reply("thang", day), "du_bao": lambda: features.phantich().dubao([]),
        "ngan_sach": lambda: chitieu_commands.ngansach([]), "huong_dan": lambda: menu.guide()}
    return makers.get(name, lambda: menu.screen("home", day))()


def unsure(text, down=False):
    """Không hiểu (hoặc AI bận): có số tiền thì hỏi có phải khoản chi không; không thì gợi ý cách nhắn."""
    out_of_quota = down and not budget_service.allows("hieu")
    why = ("AI hôm nay hết lượt nên mình chưa đọc được câu này" if out_of_quota else "AI đang bận nên mình chưa đọc được câu này") \
        if down else "Mình chưa rõ câu này là việc gì"
    quoted = html.escape(text.strip()[:80])
    if parse_amount(text):
        cid = kho.command("INCR", keys.CARD_COUNTER)
        day = chitieu_ctx.today()
        held = risk.held_lines(text, day, lambda line: chitieu_ctx.parse_line(line, day))
        kep = any(why_ == "kep" for _, _, why_ in held)  # số từ DOUBLE_LIMIT: bấm hai lần như mọi đường ghi khác (domain/chitieu/risk.py)
        common.put_card(cid, {"viec": "_chi", "cau": text.strip()[:300], "kep": kep})
        return (f"🤔 {why}: «{quoted}»\nNếu là một khoản chi thì bấm nút dưới. Việc khác (chuyển tiền, tài sản, nợ…) "
                "thì bấm ➕ Thêm hoặc nhắn lại rõ hơn.",
                [[("💸 Ghi là khoản chi", f"y:{'kep' if kep else 'chi'}:{cid}")] + ([] if kep else [("💰 Ghi là khoản thu", f"y:thu:{cid}")])
                 + [("❌ Không ghi", f"y:huy:{cid}")],
                 [("➕ Thêm tài sản, nợ", "y:them"), chitieu_ctx.BACK]])
    return (f"🤔 {why}: «{quoted}»\nBạn cứ nhắn câu thường, ví dụ:\n{EXAMPLES}\nHoặc mở menu để bấm nút.",
            [[("➕ Thêm tài sản, nợ", "y:them"), ("🏠 Menu", "m:home")]])


def ask_date(text, vague, today):
    """Tin có ngày "dd/mm" sau hôm nay (chưa rõ khoản sắp tới hay của năm trước): chưa ghi, hỏi bằng thẻ. Bấm một lựa
    chọn thì ghi lại tin với ngày đã chọn (nút y:chi:<thẻ>:toi|trc|nay)."""
    soon, earlier, raw = vague
    cid = kho.command("INCR", keys.CARD_COUNTER)
    common.put_card(cid, {"viec": "_chi", "cau": text.strip()[:300], "mohu": True})
    quoted = html.escape(text.strip()[:80])
    return (f"📅 «{quoted}»: <b>{raw}</b> chưa tới (hôm nay {today:%d/%m/%Y}). Đây là khoản sắp tới hay của năm "
            f"trước?",
            [[(f"📅 {soon:%d/%m/%Y} (sắp tới)", f"y:chi:{cid}:toi"), (f"🗓 {earlier:%d/%m/%Y} (năm trước)", f"y:chi:{cid}:trc")],
             [("📌 Hôm nay", f"y:chi:{cid}:nay"), ("❌ Không ghi", f"y:huy:{cid}")]])


SKIP_WHY = {"tuong_lai": "nghe như một dự định, chưa phải khoản đã chi",
            "gia_su": "nghe như một câu hỏi giả định, chưa phải khoản đã chi",
            "hoi": "nghe như một câu hỏi, không phải khoản đã chi"}


HELD_WHY = {"lon": "khoản lớn", "nhieu_so": "có nhiều số tiền, mình đọc là", "tuong_lai": "ngày chưa tới",
            "kep": "số rất lớn"}


def ask_record(text, reason, day=None):
    """Tin có số tiền nhưng chưa ghi thẳng: nghe như dự định, câu hỏi giả định hay câu hỏi (domain/chitieu/guard.py),
    hoặc chính sách rủi ro bảo phải hỏi (khoản lớn, nhiều số tiền, ngày chưa tới, số rất lớn: domain/chitieu/risk.py).
    Hỏi bằng thẻ; bấm ✅ thì ghi nguyên tin. Số rất lớn phải bấm hai lần."""
    cid = kho.command("INCR", keys.CARD_COUNTER)
    quoted = html.escape(text.strip()[:80])
    if reason:
        common.put_card(cid, {"viec": "_chi", "cau": text.strip()[:300]})
        return (f"🤔 «{quoted}» {SKIP_WHY.get(reason, SKIP_WHY['hoi'])}, nên mình chưa ghi. Nếu đã chi thật thì bấm nút "
                f"dưới.", [[("💸 Ghi là khoản chi", f"y:chi:{cid}"), ("❌ Không ghi", f"y:huy:{cid}")], [chitieu_ctx.BACK]])
    day = day or chitieu_ctx.today()
    held = risk.held_lines(text, day, lambda line: chitieu_ctx.parse_line(line, day))
    common.put_card(cid, {"viec": "_chi", "cau": text.strip()[:300], "kep": any(why == "kep" for _, _, why in held)})
    lines = [f"• «{html.escape(line[:60])}»: {HELD_WHY[why]} <b>{vnd(amount)}</b>" for line, amount, why in held]
    if any(why == "kep" for _, _, why in held):
        return ("⚠️ Kiểm tra lại số 0 giúp mình, chưa ghi:\n" + "\n".join(lines),
                [[("✅ Đúng số này", f"y:kep:{cid}"), ("❌ Không ghi", f"y:huy:{cid}")]])
    return ("🧐 Kiểm tra lại trước khi ghi:\n" + "\n".join(lines),
            [[("✅ Đúng, ghi", f"y:chi:{cid}"), ("❌ Không ghi", f"y:huy:{cid}")]])


def allowed_tickers(text):
    """Mã người dùng được phép thấy trong câu trò chuyện: mã họ vừa nhắc và mã họ đang giữ (cổ phiếu, ETF, quỹ)."""
    out = set(guardrails.TICKER.findall(text or ""))
    try:
        out |= {str(it["ma"]).upper() for it in features.taisan().load()["items"] if it.get("ma")}
    except Exception as e:
        print(f"[lỗi] mã đang giữ cho rào chắn: {e!r}", file=sys.stderr)
    return out


def chat_reply(a, text):
    """Việc tro_chuyen: câu AI viết qua rào chắn (domain/troly/guardrails.py); bị chặn thì dùng câu mẫu, không để lọt lời khuyên."""
    body, footer, blocked = guardrails.reply(a["kieu"], a["cau"], allowed_tickers(text))
    if blocked:
        print(f"[chặn] câu trò chuyện của AI bị rào chắn giữ lại: {a['cau'][:80]!r}", file=sys.stderr)
    return f"💬 {html.escape(body, quote=False)}" + (f"\n{footer}" if footer else ""), [[chitieu_ctx.BACK]]


TOPIC_LINK = {"no": "no:xem", "du_phong": "dp:xem", "dau_tu": "dt:xem", "tai_san": "m:tien", "ke_hoach": "m:lt", "ngan_sach": "m:ns",
              "chi_tieu": "m:chi"}
ASK_BUTTONS = [[("🏦 Tài sản", "m:tien"), ("💳 Nợ", "no:xem"), ("💸 Chi tiêu", "m:chi")], [chitieu_ctx.BACK]]


def planner_down(text, now, question):
    """Planner không dùng được (AI bận, kế hoạch hỏng, không có số liệu): bậc dự phòng như trước, không im lặng, không tự đoán."""
    if question:
        if features.phantich().about_spending(text, now.date()):
            return features.phantich().hoi(text, now.date())  # câu hỏi về chi tiêu đã ghi: sổ trả lời được
        return cannot_answer(text)
    return unsure(text, down=True)


def planned_answer(text, results, topic):
    """Câu trả lời cho câu hỏi số liệu: AI soạn từ số liệu đã che tên, qua rào chắn; không soạn được hoặc bị chặn thì dùng câu mẫu do code
    dựng (luôn đúng số)."""
    body = None
    try:
        written, names = planner_service.compose(text, results)
        screened = guardrails.screen(written, allowed_tickers(text)) if written else None
        if screened:
            wrong = verify.check(screened, [r["so_lieu"] for r in results if r.get("so_lieu")])
            if wrong:
                print(f"[cảnh báo] câu AI có số không khớp số liệu {wrong}, dùng câu mẫu", file=sys.stderr)
                screened = None
        body = planner_rules.restore_names(screened, names) if screened else None
    except Exception as e:
        print(f"[lỗi] AI soạn câu trả lời: {e!r}", file=sys.stderr)
    link = TOPIC_LINK.get(topic)
    rows = [[("🔎 Xem chi tiết", link), chitieu_ctx.BACK]] if link else [[chitieu_ctx.BACK]]
    note = "" if body else budget_service.notice()  # lượt 2 bị tắt vì hạn mức: câu mẫu, nói rõ lý do
    return "💬 " + html.escape(body or tools_view.template_all(results), quote=False) + (f"\n\n{note}" if note else ""), rows


def plan_reply(text, now, chat, question):
    """Planner (docs/thiet-ke-planner.md): tin không phải việc ghi mà luật không xử lý được (câu hỏi, xã giao, khái niệm) đi qua đây. Trả câu
    trả lời; None nếu tin là việc ghi hay planner không áp dụng (đi tiếp đường hiểu một việc như cũ). Planner không bao giờ ghi gì."""
    if not ai_client.key():
        return None
    names = known_names()
    if not planner_rules.applies(text, question, bool(parse_amount(text)), mentions(text, TRIGGER_RE), bool(names_in(text, names))):
        return None
    try:
        plan = planner_service.plan(text, now.date(), now, chat)
    except Exception as e:
        print(f"[lỗi] planner lượt 1: {e!r}", file=sys.stderr)
        return planner_down(text, now, question)
    intent = plan["y_dinh"]
    if intent == "ghi_viec":
        return None  # việc ghi: đường cũ (ask_ai → risk → thẻ)
    if intent != "hoi_so":  # câu hỏi số liệu: nhớ sau khi chạy, chỉ những công cụ đã qua danh sách trắng
        memory_repo.remember(chat, intent, plan["chu_de"], [], now)
    if intent == "hoi_lai":  # câu AI viết cũng qua rào chắn như câu trò chuyện
        return f"🤔 {html.escape(guardrails.ask_back(plan['hoi_lai'], allowed_tickers(text)))}", ASK_BUTTONS
    if intent == "ngoai_pham_vi":
        return cannot_answer(text)
    if intent == "tro_chuyen":
        if not budget_service.allows("xa_giao", now):  # hạn mức AI hao: tắt xã giao, để dành lượt cho ghi sổ
            return f"💬 {html.escape(budget_service.notice(now))}\nMình vẫn ghi chi tiêu và trả lời số liệu như thường.", [[chitieu_ctx.BACK]]
        return chat_reply({"kieu": plan["kieu"], "cau": plan["cau"]}, text)
    results = planner_service.run_tools(plan, now.date())
    memory_repo.remember(chat, intent, plan["chu_de"], [{"ten": r["ten"], "tham_so": r["tham_so"]} for r in results], now)
    if not results:
        return planner_down(text, now, question)
    return planned_answer(text, results, plan["chu_de"])


def ambiguous_amount(text, now):
    """Tin có khoản mua sắm lớn ghi số trơn ("mua laptop 35"): thẻ hỏi 35k, 350k hay 35tr; None nếu không có dòng nào mơ hồ."""
    for line in text.splitlines():
        e = chitieu_ctx.parse_line(line, now.date())
        raw = e.get("_so_mo_ho") if e else None
        if raw:
            cid = kho.command("INCR", keys.CARD_COUNTER)
            common.put_card(cid, {"viec": "_so", "cau": text.strip()[:300], "dong": line, "so": raw})
            opts = ambiguity.choices(raw)
            quoted = html.escape(line.strip()[:80])
            return (f"🤔 «{quoted}»: <b>{raw}</b> là bao nhiêu?",
                    [[(vnd(amount), f"y:so:{cid}:{code}") for code, amount, _ in opts],
                     [("❌ Không ghi", f"y:huy:{cid}")]])
    return None


EDIT_WHY = {"khong_con": "Khoản này đã xóa rồi", "dau_tu": "Dòng lãi/lỗ đầu tư không sửa tay được (xem /xoa)",
            "tra_no": "Khoản trả nợ gắn với sổ nợ nên không đổi số tiền được: ↩️ Hoàn tác rồi ghi lại để dư nợ tính đúng"}


def apply_edit(reference, changes, now, confirmed=False):
    """Sửa khoản đã ghi; trả tin báo (kèm nút như tin "Đã ghi") hoặc câu giải thích vì sao chưa sửa được. Sửa số tiền thành số rất lớn
    (từ risk.DOUBLE_LIMIT, thường là gõ thừa số 0) thì hỏi lại bằng thẻ như khi ghi khoản mới (domain/chitieu/risk.py)."""
    if not confirmed and abs(changes.get("tien") or 0) >= risk.DOUBLE_LIMIT:
        cid = kho.command("INCR", keys.CARD_COUNTER)
        common.put_card(cid, {"viec": "_sua", "ref": reference, "doi": changes})
        return (f"⚠️ Sửa thành <b>{vnd(changes['tien'])}</b>? Số này rất lớn, kiểm tra lại giúp mình.",
                [[("✅ Đúng, sửa", f"y:suaok:{cid}"), ("❌ Không sửa", f"y:huy:{cid}")]])
    status, e = ledger_service.update(reference, changes)
    if status != "ok":
        return EDIT_WHY[status]
    text, rows = chitieu_ctx.entries_message([e], now.date())
    return text.replace("✅ Đã ghi", "✏️ Đã sửa", 1), rows


def ask_edit(reference, field, chat):
    """Nút ✏️ → 💵 Sửa số tiền / 📅 Sửa ngày: nhớ khoản đang sửa, chờ người dùng nhắn giá trị mới."""
    kho.put(chat_key(chat), {"sua_khoan": {"ref": reference, "truong": field}}, STATE_SECONDS)
    return ("💵 Nhắn số tiền đúng, ví dụ <b>40k</b>" if field == "tien"
            else "📅 Nhắn ngày đúng, ví dụ <b>hôm qua</b> hoặc <b>18/11</b>")


def quick_edit(text, now):
    """"sửa thành 40k", "sửa ngày 18/11" ngay sau khi ghi: sửa khoản vừa ghi (trong 15 phút) thay vì ghi thành khoản mới.
    None nếu không phải câu sửa."""
    if "\n" in text.strip():
        return None
    changes = edit_rules.quick_change(text, now.date())
    if not changes:
        return None
    last = ledger_service.latest(now.date())
    fresh = last and last.get("luc") and (now - datetime.fromisoformat(last["luc"])).total_seconds() <= edit_rules.RECENT_SECONDS
    if not fresh:
        return ("Không có khoản nào vừa ghi trong 15 phút để sửa. Bấm ✏️ dưới tin «Đã ghi» rồi chọn 💵 Sửa số tiền hay 📅 Sửa "
                "ngày, hoặc xem /lichsu.")
    return apply_edit(refs_rules.ref(last), changes, now)


def edit_reply(target, text, now, chat):
    """Trả lời cho câu hỏi "Nhắn số tiền đúng" / "Nhắn ngày đúng"."""
    changes = edit_rules.read_change(text, now.date(), target["truong"])
    if not changes:
        return "Mình chưa đọc được, nhắn lại giúp nhé (số tiền như 40k, ngày như hôm qua hay 18/11)."
    forget(chat)
    return apply_edit(target["ref"], changes, now)


YES_WORDS = ("ok", "oke", "okay", "ok luôn", "ừ", "ừm", "uh", "đúng", "đúng rồi", "chuẩn", "vâng", "dạ", "ghi đi", "ghi luôn", "ghi",
             "được", "yes", "y")
NO_WORDS = ("nhầm", "nhầm rồi", "thôi", "hủy", "huỷ", "bỏ", "không", "ko", "không ghi", "đừng ghi", "no")
SHORT_REPLY_SECONDS = 30 * 60  # "ok", "thôi" chỉ áp cho thẻ hiện trong vòng ngần này giây


def short_reply(text, now, chat):
    """"ok", "đúng", "nhầm", "thôi", "hủy" gõ chữ: hiểu như bấm nút của thẻ gần nhất còn hạn (hiện trong 30 phút, chưa xử lý).
    Thẻ cần chọn giữa nhiều nút (thu hay chi, 35k hay 350k) thì bot nói rõ phải bấm nút, không đoán. None nếu không phải câu
    ngắn hay không có thẻ nào đang chờ (ghi như tin thường)."""
    word = plain(text.strip().strip(".!,"))
    yes, no = word in {plain(w) for w in YES_WORDS}, word in {plain(w) for w in NO_WORDS}
    if not (yes or no) or "\n" in text.strip():
        return None
    cid = int(kho.command("GET", keys.CARD_COUNTER) or 0)
    a = kho.get(keys.card(cid)) if cid else None
    if not a or not a.get("_t") or (now - datetime.fromisoformat(a["_t"])).total_seconds() > SHORT_REPLY_SECONDS:
        return None
    if no:
        kind = "huy"
    elif a["viec"] in JOBS or a["viec"] == "_nhieu":
        kind = "ok"
    elif a["viec"] == "_chi":
        if a.get("huong"):
            kind = None
        else:
            kind = "kep" if a.get("kep") and not a.get("kep_xong") else "chi"
    else:
        kind = {"_luong": "luong", "_xoa": "kp", "_sua": "suaok"}.get(a["viec"])
    if kind is None:
        return "Thẻ ở trên cần chọn một nút (mình không đoán ý bạn), bấm giúp mình nhé."
    toast, action = on_button(f"{kind}:{cid}", {"chat": {"id": chat}}, now)
    return action[1]() if action else (toast or None)


def ask_direction(text, now):
    """Câu nghe như tiền về nhưng không gõ "+" ("mẹ cho 500k", "bán đồ cũ 2tr"), hay thông tin tăng lương: thẻ hỏi chiều tiền, không
    ghi thẳng thành khoản chi. None nếu không có gì mơ hồ."""
    line = text.strip()
    if "\n" in line or line.startswith("+"):
        return None
    e = chitieu_ctx.parse_line(line, now.date())
    if not e:
        return None
    cid = None
    quoted = html.escape(line[:80])
    if direction.salary_raise(line):
        cid = kho.command("INCR", keys.CARD_COUNTER)
        common.put_card(cid, {"viec": "_luong", "cau": line[:300], "tien": e["tien"]})
        return (f"💼 «{quoted}» nghe như tăng lương, không phải khoản tiền vừa về nên mình chưa ghi. Cập nhật lương dự kiến "
                f"thành <b>{vnd(e['tien'])}</b>?",
                [[("💼 Cập nhật lương", f"y:luong:{cid}"), ("❌ Không", f"y:huy:{cid}")]])
    if e["nhom"] != INCOME and direction.looks_incoming(line):
        cid = kho.command("INCR", keys.CARD_COUNTER)
        common.put_card(cid, {"viec": "_chi", "cau": line[:300], "huong": True})
        return (f"💰 «{quoted}»: <b>{vnd(e['tien'])}</b> là khoản <b>thu</b> (tiền về) hay khoản chi?",
                [[("💰 Ghi là khoản thu", f"y:thu:{cid}"), ("💸 Ghi là chi", f"y:chi:{cid}")],
                 [("❌ Không ghi", f"y:huy:{cid}")]])
    return None


def update_salary(amount):
    """Cập nhật số tiền lương dự kiến, giữ ngày nhận lương; chưa đặt ngày thì chỉ hướng dẫn."""
    s = salary_repo.load()
    if not s:
        return f"Chưa đặt ngày nhận lương nên mình chưa lưu được. Đặt một lần: /luong <ngày> {vnd(amount)} (ví dụ /luong 10 25tr)"
    salary_repo.save(Salary(s.day, amount))
    return f"✅ Lương dự kiến cập nhật thành <b>{vnd(amount)}</b>, vẫn nhắc ngày {s.day} hằng tháng"


def resolve_amount(a, option):
    """Tin với số mơ hồ đã chọn (k | 10 | tr): thay số trơn bằng số có đơn vị."""
    pick = next((words for code, _, words in ambiguity.choices(a["so"]) if code == option), None)
    if pick is None:
        return None
    raw = re.escape(a["so"])
    fixed = re.sub(rf"(?<![\w./:,-]){raw}(?![\w./:,-])(?!.*(?<![\w./:,-]){raw}(?![\w./:,-]))", pick, a["dong"], count=1)
    return a["cau"].replace(a["dong"].strip(), fixed.strip(), 1)


def handle(a, text, now, chat):
    """Xử lý một việc AI vừa hiểu. Trả câu trả lời; None nếu là khoản chi thường (ghi như cũ)."""
    job = a["viec"]
    if job == "chi":
        if parse_amount(text):
            remember_plain(text)
            return None
        if a.get("tien"):
            line = f"{a['tien']}đ {a.get('ghi_chu') or 'khoản chi'}"
            level = risk.decide(job_signal(a))
            return chitieu_bot.record_text(line, now) if level == risk.GHI_NGAY else ask_record(line, None, now.date())
        return unsure(text)
    if job == "tra_no" and a.get("ten") and parse_amount(text):
        remember_plain(text)  # câu trả nợ đủ ý: ghi nguyên câu như trước (sổ nợ tự trừ), lần sau khỏi hỏi AI
        return None
    if job == "hoi":
        return features.phantich().hoi(text, now.date())
    if job == "xem":
        return screen(a, text, now)
    if job == "tra_loi":
        return answer(a)
    if job == "tro_chuyen":
        return chat_reply(a, text)
    if job == "_nhieu":
        return start_many(a["ds"], chat, now)
    if job == "khong_tieu":
        day = now.date() - timedelta(days=1 if a.get("ngay") == "homqua" else 0)
        return features.tietkiem().mark_no_spend(day.isoformat(), now.date())
    if job == "xoa_cuoi":
        return chitieu_commands.xoa_cuoi([])
    if job == "khac":
        return unsure(text)
    return advance(a, chat, now)




def quick(text, now):
    """Việc hiểu được bằng luật, không cần AI: "hôm nay không tiêu gì", "hôm qua ko tiêu". None nếu không phải."""
    bare = plain(text.strip())
    if len(bare) <= 40 and not parse_amount(text) and NO_SPEND.search(bare):
        day = now.date() - timedelta(days=1 if "hom qua" in bare else 0)
        return features.tietkiem().mark_no_spend(day.isoformat(), now.date())
    return None


def cannot_answer(text):
    """Câu hỏi ngoài sổ chi tiêu mà AI không trả lời được (bận, hết lượt, chưa bật): nói thật và đưa các màn hình có sẵn."""
    quoted = html.escape(text.strip()[:80])
    notice = budget_service.notice() if ai_client.key() else ""  # AI hạ bậc theo hạn mức: nói ra, không im lặng
    return (f"🤔 Mình chưa trả lời được «{quoted}»: câu này ngoài sổ chi tiêu, mà AI đang bận hoặc chưa bật. Bạn thử lại "
            "sau ít phút, hoặc xem số liệu có sẵn:" + (f"\n{notice}" if notice else ""),
            [[("💰 Tiền của tôi", "m:tien"), ("💳 Sổ nợ", "no:xem")], [("📊 Chi tiêu tháng", "bc:thang"), chitieu_ctx.BACK]])


MAN_TOPIC = {"no": "no", "du_phong": "du_phong", "dau_tu": "dau_tu", "tai_san": "tai_san", "ke_hoach": "ke_hoach",
             "chia_luong": "ke_hoach", "ngan_sach": "ngan_sach", "chi_tieu": "chi_tieu", "tiet_kiem": "tai_san"}


def remember_turn(chat, a, now):
    """Ghi nhãn của lượt vừa hiểu vào trí nhớ ngắn (docs/thiet-ke-planner.md mục 5): chỉ ý định và chủ đề, không có chữ nào của người
    dùng hay của AI. Planner (PR 3.4) đọc để hiểu câu nối tiếp ("còn tháng trước thì sao?")."""
    job = a["viec"]
    if job in ("hoi", "tra_loi", "xem"):
        intent = "xem" if job == "xem" else "hoi_so"
        topic = "chi_tieu" if job == "hoi" else MAN_TOPIC.get(a.get("man"), "chung")
    elif job == "tro_chuyen":
        intent, topic = "tro_chuyen", "chung"
    elif job == "khac":
        intent, topic = "ngoai_pham_vi", "chung"
    else:
        intent, topic = "ghi_viec", "chung"
    memory_repo.remember(chat, intent, topic, [], now)


def understand(text, now, chat, question=False):
    """Hiểu một tin tự do. Trả câu trả lời; None nếu là khoản chi thường (để ghi như cũ). question: tin là câu hỏi,
    AI bận thì trả lời bằng sổ chi tiêu như trước."""
    try:
        a = ask_ai(text, now.date())  # số liệu cá nhân chỉ đi qua planner (đã che tên), không kèm theo đường hiểu một việc
    except Exception as e:
        print(f"[lỗi] AI hiểu câu: {e!r}", file=sys.stderr)
        if question:
            if features.phantich().about_spending(text, now.date()):
                return features.phantich().hoi(text, now.date())  # câu hỏi về chi tiêu đã ghi: sổ trả lời được
            return cannot_answer(text)  # ngoài sổ chi tiêu: nói thật, không đem tổng chi ra đáp
        if parse_amount(text) and re.match(r"tra (?:no|gop|tien)(?!\w)", plain(text.strip())):
            return None  # "trả nợ chú Tư 5tr": ghi như trước, sổ nợ tự trừ
        return unsure(text, down=True)
    remember_turn(chat, a, now)
    return handle(a, text, now, chat)


# ---- Trả lời câu bot đang hỏi dở ---------------------------------------------------------





def parse_value(f, text):
    """Đọc câu trả lời ngắn cho trường đang hỏi bằng code (không cần AI); None nếu không đọc được."""
    t = text.strip()
    if not t or "\n" in t or len(t) > 60:
        return None
    bare = plain(t)
    for value, label in choices(f):
        if bare in (plain(str(label)), plain(str(value))):
            return value
    kind = f["kieu"]
    if kind == "tien":
        found = parse_amount(t)
        if found and only_filler(t[:found[1]] + " " + t[found[2]:]):
            return int(found[0])
        return None
    if kind == "so":
        m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(%|chi|luong|cay|thang|cp|co phieu|ccq)?(?:\s*/\s*nam| mot nam| moi nam)?", bare)
        if not m:
            return None
        x = float(m[1].replace(",", "."))
        return x * 10 if m[2] in ("luong", "cay") and f["ten"] == "chi" else x
    if kind == "chu":
        if parse_amount(t) or t.endswith("?") or len(t) > 40:
            return None  # có số tiền hay là câu hỏi: không phải tên
        return t.upper() if f["ten"] == "ma" else t
    if kind == "ngay":
        when, _ = chitieu_ctx.parse_date(t, chitieu_ctx.today())
        return when.isoformat() if when != chitieu_ctx.today() or "hom nay" in bare else None
    return None


def on_reply(text, now, chat):
    """Tin nhắn khi bot đang hỏi dở hoặc đang chờ lời sửa. Trả câu trả lời; None nếu không có việc dở hoặc tin là
    một khoản chi thường (ghi như cũ)."""
    st = state(chat)
    if not st:
        return None
    if "\n" in text.strip():  # nhiều dòng là nhiều khoản chi: bỏ việc đang dở, ghi như thường
        forget(chat)
        return None
    if st.get("sua_khoan"):  # đang chờ số tiền/ngày mới của một khoản đã ghi (nút ✏️ → Sửa số tiền, Sửa ngày)
        return edit_reply(st["sua_khoan"], text, now, chat)
    a = st["viec"]
    f = None
    if st.get("hoi"):
        f = missing(a) if a["viec"] == "quy" else field(a["viec"], st["hoi"])
        v = parse_value(f, text) if f else None
        if v is not None:
            a[f["ten"]] = v
            return advance(a, chat, now)
    if not ai_client.key():
        forget(chat)
        return None
    try:
        b = ask_ai(text, now.date(), context=(a, f["hoi"] if f else None))
    except Exception as e:
        print(f"[lỗi] AI hiểu câu trả lời: {e!r}", file=sys.stderr)
        if f:
            text_q, rows = question(a, f)
            return "⚠️ Chưa hiểu, trả lời ngắn giúp nhé.\n" + text_q, rows
        return "⚠️ AI đang bận nên chưa sửa được. Bấm ✅ trên thẻ nếu vẫn đúng, hoặc nhắn lại sau."
    if b["viec"] == a["viec"]:
        if st.get("the"):
            kho.delete(keys.card(st['the']))  # thẻ cũ thay bằng thẻ đã sửa
        return advance({**a, **b}, chat, now)
    forget(chat)
    return handle(b, text, now, chat)


# ---- Ảnh, nút bấm, thử câu ---------------------------------------------------------------

PHOTO_JOBS = ("quy", "vang", "co_phieu")


def from_photo(raw, chat, now):
    """Việc AI đọc được từ ảnh (lệnh quỹ, đơn mua vàng, kết quả lệnh cổ phiếu): hỏi trường thiếu rồi xin xác nhận.
    None nếu không dùng được."""
    a = clean(raw) if isinstance(raw, dict) else {"viec": "khac"}
    if a["viec"] not in PHOTO_JOBS:
        return None
    a["_anh"] = True
    return advance(a, chat, now)


def on_button(arg, message, now):
    """Nút "y:...": ok/sua/huy thẻ xác nhận, tl/bo trả lời câu đang hỏi, them bắt đầu thêm bằng nút."""
    kind, _, rest = arg.partition(":")
    chat = (message.get("chat") or {}).get("id")
    if kind == "them":
        if not rest:
            return None, ("send", lambda: ("➕ <b>Thêm gì?</b> Bấm một loại, bot sẽ hỏi từng bước. Hoặc cứ nhắn câu "
                                           "thường, ví dụ «gửi tiết kiệm VCB 50tr lãi 4,7% 6 tháng».", ADD_MENU))
        job, _, preset = rest.partition(":")
        if job not in JOBS:
            return None, None
        extra = {"ma": preset.upper()} if preset and job == "sua_ccq" else {}
        if preset.isdigit() and job in ("doi_chieu", "doi_chieu_sl"):
            from interface.doichieu import reconcile as doichieu
            found = next(((it, v, u) for it, v, u in doichieu.items(now.date()) if str(it["id"]) == preset), None)
            if not found:
                return "Ngăn này không còn trong tài sản", None
            it, value, unit = found
            extra = {"muc": int(preset), "_hoi": f"{doichieu.name(it)} thật là bao nhiêu? (bot đang tính "
                                                 f"{doichieu.amount_text(value, unit)})"}
        if preset.isdigit() and job == "doi_xong":
            order = switch_order({"lenh": int(preset)})
            extra = {"lenh": int(preset), **({"ngay_ban": order["ban"]} if order and order.get("ban") else {})}
        if preset == "chinh" and job == "tai_khoan":
            main = features.taisan().main_account()
            extra = {"ten": main["ten"], "chinh": True} if main else {"chinh": True}
        return None, ("send", lambda: start(job, chat, now, **extra))
    if kind == "thoi":
        forget(chat)
        return "Đã bỏ", ("edit", lambda: "Đã bỏ, không ghi gì.")
    if kind in ("tl", "bo"):
        st = state(chat)
        name, _, index = rest.partition(":")
        if not st or st.get("hoi") != name:
            return "Câu hỏi này đã cũ", None
        a = st["viec"]
        f = missing(a) if a["viec"] == "quy" else field(a["viec"], name)
        if kind == "bo":
            a.setdefault("_bo", []).append(name)
        else:
            opts = choices(f)
            if not index.isdigit() or int(index) >= len(opts):
                return "Lựa chọn này đã cũ", None
            a[name] = opts[int(index)][0]
        return None, ("edit", lambda: advance(a, chat, now))
    cid, _, option = rest.partition(":")
    a = kho.get(keys.card(cid))
    if a is None:
        return "Thẻ này đã xử lý hoặc hết hạn", None
    if kind == "huy":
        kho.delete(keys.card(cid))
        return "Đã bỏ", ("edit", lambda: "Đã bỏ, không ghi gì.")
    if kind == "so" and a.get("viec") == "_so":
        fixed = resolve_amount(a, option)
        if fixed is None:
            return "Lựa chọn này đã cũ", None
        kho.delete(keys.card(cid))
        return "Đã ghi", ("edit", lambda: chitieu_bot.record_text(fixed, now))
    if kind == "kp" and a.get("viec") == "_xoa":  # "🔁 Ghi lại": khôi phục khoản vừa xóa nhầm
        kho.delete(keys.card(cid))
        e = a["e"]
        if not ledger_repo.find(e["ngay"][:7], e["id"]):
            ledger_repo.save(e)
        return "Đã ghi lại", ("edit", lambda: chitieu_ctx.entries_message([e], now.date()))
    if kind == "thu" and a.get("viec") == "_chi":  # "mẹ cho 500k": hóa ra là tiền về
        kho.delete(keys.card(cid))
        return "Đã ghi thu", ("edit", lambda: chitieu_bot.record_text("+ " + a["cau"], now))
    if kind == "suaok" and a.get("viec") == "_sua":  # sửa thành số rất lớn: đã xác nhận
        kho.delete(keys.card(cid))
        return "Đã sửa", ("edit", lambda: apply_edit(a["ref"], a["doi"], now, confirmed=True))
    if kind == "luong" and a.get("viec") == "_luong":
        kho.delete(keys.card(cid))
        return "Đã cập nhật", ("edit", lambda: update_salary(a["tien"]))
    if kind == "kep" and a.get("viec") == "_chi":  # bấm lần hai mới ghi
        held = risk.held_lines(a["cau"], now.date(), lambda line: chitieu_ctx.parse_line(line, now.date()))
        total = vnd(sum(amount for _, amount, _ in held))
        common.put_card(cid, {**a, "kep_xong": True})  # lần sau "ok" gõ chữ là bấm "Chắc chắn, ghi"
        return None, ("edit", lambda: (f"⚠️ Chắc chắn ghi <b>{total}</b>?\n«{html.escape(a['cau'][:80])}»",
                                       [[("✅ Chắc chắn, ghi", f"y:chi:{cid}"), ("❌ Không ghi", f"y:huy:{cid}")]]))
    if kind == "chi" and a.get("viec") == "_chi":
        kho.delete(keys.card(cid))
        text = parse_rules.resolve_vague(a["cau"], option, now.date()) if a.get("mohu") else a["cau"]
        return "Đã ghi", ("edit", lambda: chitieu_bot.record_text(text, now))
    if kind == "nguon":
        a["san"] = not a.get("san")
        return None, ("edit", lambda: card(a, chat, cid))
    if kind == "sua":
        kho.put(chat_key(chat), {"viec": a, "sua": True, "the": cid}, STATE_SECONDS)
        return None, ("send", lambda: "✏️ Sửa chỗ nào? Nhắn phần đúng, ví dụ «giá 2tr5», «6 tháng» hay «ngày 9/11».")
    if kind == "ok" and a.get("viec") == "_nhieu":
        kho.delete(keys.card(cid))
        forget(chat)
        return "Đang làm…", ("edit", lambda: run_many(a["ds"], now, chat))
    if kind == "ok" and a.get("viec") in JOBS:
        kho.delete(keys.card(cid))
        forget(chat)
        return "Đang ghi…", ("edit", lambda: run(a, now, chat, option or None))
    return None, None


def try_text(text, day):
    """Thử hiểu một câu mà không ghi gì (trang tình trạng ?hieu=...): cho biết bot sẽ làm gì với câu đó."""
    text = (text or "").strip()[:200]
    if not text:
        return "Thêm câu cần thử: ?hieu=mua 2 chỉ vàng nhẫn hết 27tr"
    used = kho.command("INCR", keys.ai_usage(day))
    kho.command("EXPIRE", keys.ai_usage(day), 2 * 86400)
    if used > TRY_LIMIT:
        return f"Hôm nay đã thử {TRY_LIMIT} câu, mai thử tiếp."
    lines = [f"Câu: {text}"]
    if features.phantich().is_question(text) and not beyond_spending(text):
        return "\n".join(lines + ["→ Câu hỏi về chi tiêu: trả lời bằng sổ chi tiêu như trước (không qua bộ hiểu câu)."])
    if not wants(text):
        return "\n".join(lines + ["→ Khoản chi/thu thường: ghi ngay như trước (không hỏi AI)."])
    try:
        system = prompt(day, personal=False)
        out, model = ai_client.chat(system, text, timeout=15, budget=25)
    except Exception as e:
        return "\n".join(lines + [f"→ AI lỗi: {e}"])
    a = clean(ai_client.first_json(out) or {}, text)
    lines += [f"AI ({model}) trả: {out.strip()[:300]}", f"Việc sau khi kiểm tra: {a}"]
    if a["viec"] in JOBS:
        f = missing(a)
        lines.append("→ Bot hỏi tiếp: " + f["hoi"].format(**fund_names()) if f else "→ " + (
            "Thẻ xác nhận: " if needs_card(a) else "Làm luôn: ") + re.sub(r"<[^>]+>", "", describe(a)))
    else:
        lines.append({"chi": "→ Ghi như khoản chi thường.", "hoi": "→ Trả lời bằng sổ chi tiêu.",
                      "khac": "→ Bot báo chưa hiểu và gợi ý cách nhắn."}.get(a["viec"], f"→ Làm luôn: {a['viec']}"))
    return "\n".join(lines)

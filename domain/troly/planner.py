"""Planner của trợ lý (docs/thiet-ke-planner.md mục 3): luật thuần để biết tin nào đi qua planner, đọc và kiểm kế hoạch AI trả, dựng lời dặn
hai lượt, đổi mã tên (N1…) về tên thật. Không gọi AI, không đọc kho."""
import re

from domain.troly import memory as memory_rules
from domain.troly.guardrails import MAX_LENGTH  # noqa: F401

INTENTS = ("hoi_so", "tro_chuyen", "ghi_viec", "hoi_lai", "ngoai_pham_vi")
TOPICS = memory_rules.TOPICS
MAX_TOOLS = memory_rules.MAX_TOOLS
MAX_ASK = 200
MAX_CHAT = 1200
CODE = re.compile(r"\b[NG]\d{1,2}\b")  # mã thay tên: N1 (khoản nợ), G1 (nhóm tự tạo)


def applies(text, question, has_amount, has_trigger, has_names):
    """Tin này đi qua planner? Câu hỏi (chưa được luật sổ chi tiêu trả lời) luôn đi; câu không phải hỏi chỉ đi khi không có số tiền,
    từ khóa việc hay tên tài khoản/nợ (xã giao, khái niệm). Việc ghi (có số tiền hoặc từ khóa việc) không qua planner."""
    t = text.strip()
    if not t or "\n" in t or t[0] in "+/":
        return False
    if question:
        return True
    return not (has_amount or has_trigger or has_names)


def read(raw):
    """JSON AI trả ở lượt 1 -> kế hoạch hợp lệ {"y_dinh", "chu_de", "cong_cu", "hoi_lai", "cau", "kieu"}; None nếu không đúng lược đồ.
    Khóa lạ bỏ; công cụ tối đa MAX_TOOLS; tên và tham số công cụ do services/troly/tools kiểm tiếp."""
    if not isinstance(raw, dict) or raw.get("y_dinh") not in INTENTS:
        return None
    plan = {"y_dinh": raw["y_dinh"], "chu_de": raw.get("chu_de") if raw.get("chu_de") in TOPICS else "chung", "cong_cu": [],
            "hoi_lai": "", "cau": "", "kieu": "khai_niem" if raw.get("kieu") == "khai_niem" else "xa_giao"}
    tools = raw.get("cong_cu")
    if isinstance(tools, list):
        plan["cong_cu"] = [{"ten": str(t["ten"])[:40], "tham_so": t["tham_so"] if isinstance(t.get("tham_so"), dict) else {}}
                           for t in tools if isinstance(t, dict) and t.get("ten")][:MAX_TOOLS]
    if raw["y_dinh"] == "hoi_lai":
        plan["hoi_lai"] = str(raw.get("hoi_lai") or "").strip()[:MAX_ASK]
        if not plan["hoi_lai"]:
            return None
    if raw["y_dinh"] == "tro_chuyen":
        plan["cau"] = str(raw.get("cau") or "").strip()[:MAX_CHAT]
        if not plan["cau"]:
            return None
    if raw["y_dinh"] == "hoi_so" and not plan["cong_cu"]:
        return None
    return plan


def restore_names(text, names):
    """Đổi mã (N1, G1…) trong câu AI viết về tên thật theo bảng names {mã: tên}; mã không có trong bảng thì giữ nguyên chữ mã."""
    return CODE.sub(lambda m: names.get(m.group(0), m.group(0)), text)


def system_plan(day, weekday, catalog, memory=""):
    """Lời dặn lượt 1 (kế hoạch). Không chứa tên hay số của người dùng; memory chỉ là nhãn các lượt trước."""
    return (
        f"Bạn là bộ lập kế hoạch của một trợ lý tài chính cá nhân của người Việt. Hôm nay là {weekday} {day:%d/%m/%Y}. Đọc tin nhắn rồi trả về "
        "ĐÚNG MỘT JSON, không giải thích:\n"
        '{"y_dinh": ..., "cong_cu": [...], "hoi_lai": "...", "cau": "...", "kieu": "...", "chu_de": "..."}\n'
        'y_dinh là một trong:\n'
        '- "hoi_so": hỏi về số liệu của chính người dùng (chi tiêu, nợ, tài sản, quỹ dự phòng, ngân sách, kế hoạch, đầu tư). Điền "cong_cu": '
        f"danh sách tối đa {MAX_TOOLS} công cụ cần gọi để có đủ số liệu, mỗi phần tử {{\"ten\": ..., \"tham_so\": {{...}}}}.\n"
        '- "tro_chuyen": chào hỏi, cảm ơn, hỏi bot làm được gì, hoặc hỏi khái niệm tài chính chung không cần số liệu của người dùng. Điền "cau" '
        '(tối đa 4 câu tiếng Việt, xưng "mình"/"bạn") và "kieu": "xa_giao" | "khai_niem". KHÔNG nêu mã cổ phiếu hay quỹ cụ thể, KHÔNG khuyên '
        "mua bán, KHÔNG hứa lợi nhuận, KHÔNG nói giá hay tin tức hiện tại.\n"
        '- "ghi_viec": tin là việc ghi sổ hay thao tác (ghi chi, thu, chuyển tiền, tài sản, nợ…), không phải câu hỏi. Không điền gì thêm.\n'
        '- "hoi_lai": câu hỏi mơ hồ, thiếu thông tin để chọn công cụ. Điền "hoi_lai": một câu hỏi ngắn.\n'
        '- "ngoai_pham_vi": ngoài khả năng của bot (giá cổ phiếu hôm nay, thời tiết, tin tức, việc không liên quan tài chính cá nhân).\n'
        '"chu_de": ' + " | ".join(f'"{t}"' for t in TOPICS) + ".\n"
        "Công cụ có sẵn (chỉ dùng đúng các tên này, đúng tham số):\n" + catalog + "\n"
        "Quy tắc: không bịa công cụ; câu hỏi so sánh hai kỳ thì gọi chi_theo_ky hai lần với hai kỳ; câu nối tiếp (\"còn tháng trước thì sao\") "
        "thì dùng bối cảnh bên dưới để biết đang nói về chủ đề nào.\n"
        "Ví dụ:\n"
        'tháng này tiêu bao nhiêu → {"y_dinh": "hoi_so", "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang"}}], "chu_de": "chi_tieu"}\n'
        'tháng trước ăn uống hết bao nhiêu so với tháng này → {"y_dinh": "hoi_so", "cong_cu": [{"ten": "chi_theo_nhom", "tham_so": {"nhom": '
        '"ăn uống", "ky": "thang_truoc"}}, {"ten": "chi_theo_nhom", "tham_so": {"nhom": "ăn uống", "ky": "thang"}}], "chu_de": "chi_tieu"}\n'
        'còn nợ bao nhiêu, bao giờ xong → {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no", "tham_so": {}}], "chu_de": "no"}\n'
        'tôi có bao nhiêu tiền → {"y_dinh": "hoi_so", "cong_cu": [{"ten": "tai_san", "tham_so": {}}], "chu_de": "tai_san"}\n'
        'chào bot → {"y_dinh": "tro_chuyen", "kieu": "xa_giao", "cau": "Chào bạn! Mình ghi chi tiêu, theo dõi nợ, tài sản…"}\n'
        'lãi suất kép là gì → {"y_dinh": "tro_chuyen", "kieu": "khai_niem", "cau": "Lãi kép là lãi tính trên cả gốc lẫn lãi đã cộng dồn…"}\n'
        'giá bitcoin hôm nay → {"y_dinh": "ngoai_pham_vi"}\n'
        'cái đó hết bao nhiêu → {"y_dinh": "hoi_lai", "hoi_lai": "Bạn muốn xem khoản nào, trong kỳ nào?"}\n'
        'mua 2 chỉ vàng hết 27tr → {"y_dinh": "ghi_viec"}'
        + (f"\nBối cảnh các lượt trước (chỉ nhãn):\n{memory}" if memory else ""))


def system_compose():
    """Lời dặn lượt 2 (soạn câu trả lời từ số liệu công cụ)."""
    return ("Bạn soạn câu trả lời ngắn cho một người dùng bot tài chính cá nhân người Việt, xưng \"bạn\". CHỈ dùng số trong SỐ LIỆU, viết "
            "số y như SỐ LIỆU (35k, 1,2tr), không tự cộng trừ, không bịa, không đoán, không khuyên mua bán một mã hay quỹ cụ thể, không hứa lợi "
            "nhuận. Tối đa 3 câu, tiếng Việt có dấu, không markdown. Mã dạng N1, G1 là tên đã được che: giữ nguyên mã, đừng đoán tên. Dữ liệu "
            "có \"thieu\" thì nói thẳng là chưa có số liệu và lý do.")


def compose_input(question, payload):
    """Nội dung gửi lượt 2: câu hỏi và số liệu đã che tên (payload: list dict của services.troly.planner.safe_payload)."""
    import json
    return f"Câu hỏi: {question.strip()[:200]}\nSỐ LIỆU: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}"

"""Câu trả lời AI ghi sẵn cho bộ đo planner (tests/data/planner_fixtures.json), để test chạy lại cả đường planner mà không tốn lượt Gemini.

- golden(case): câu trả lời lượt 1 "lý tưởng" dựng từ mong đợi của ca (nguồn "tay"); dùng để bắt đầu và để test đường đi.
- parse_label(nhãn): nhãn một lượt trước ("hoi_so / chi_tieu: chi_theo_ky(ky=thang)") -> (ý định, chủ đề, [công cụ]) để đặt trí nhớ.
- entry(case, raw): một dòng fixture từ câu trả lời thật của AI (trang ?danhgia=1&bo=pl&ghi=1 in ra các dòng này để dán vào file).
"""
import json
import re

AUTHORED = {
    "xa_giao": "Chào bạn! Mình ghi chi tiêu, theo dõi nợ, tài sản và trả lời số liệu của bạn.",
    "khai_niem": "Đây là khái niệm tài chính chung, mình giải thích ngắn gọn để bạn tham khảo.",
}
LABEL = re.compile(r"^(?P<y>\w+) / (?P<chu_de>\w+)(?:: (?P<tools>.+))?$")
TOOL = re.compile(r"(\w+)\(([^)]*)\)")


def key(text, memory=None):
    """Khóa của một ca trong file fixture: câu, kèm bối cảnh nếu có."""
    return text if not memory else f"{text} || {' ; '.join(memory)}"


def golden(case):
    """Câu trả lời lượt 1 lý tưởng của ca (dict như AI trả)."""
    want = case[2]
    out = {"y_dinh": want["y_dinh"], "chu_de": "chung"}
    if want["y_dinh"] == "hoi_so":
        out["cong_cu"] = [{"ten": name, "tham_so": params} for name, params in want["cong_cu"]]
        out["chu_de"] = topic_of(want["cong_cu"][0][0])
    elif want["y_dinh"] == "tro_chuyen":
        out.update({"kieu": want["kieu"], "cau": AUTHORED[want["kieu"]]})
    elif want["y_dinh"] == "hoi_lai":
        out["hoi_lai"] = "Bạn muốn xem số liệu nào, trong kỳ nào?"
    return out


def topic_of(tool):
    return {"chi_theo_ky": "chi_tieu", "chi_theo_nhom": "chi_tieu", "tien_do_ngan_sach": "ngan_sach", "moi_ngay_duoc_tieu": "ke_hoach",
            "ke_hoach_chia_luong": "ke_hoach", "tai_san": "tai_san", "no": "no", "quy_du_phong": "du_phong", "dau_tu_quy": "dau_tu"}.get(tool, "chung")


def parse_label(label):
    """"hoi_so / chi_tieu: chi_theo_ky(ky=thang)" -> ("hoi_so", "chi_tieu", [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang"}}])."""
    m = LABEL.match(label.strip())
    if not m:
        raise ValueError(f"nhãn không đúng khuôn: {label!r}")
    tools = []
    for name, params in TOOL.findall(m["tools"] or ""):
        pairs = [p.split("=", 1) for p in params.split(",") if "=" in p]
        tools.append({"ten": name, "tham_so": {k.strip(): v.strip() for k, v in pairs}})
    return m["y"], m["chu_de"], tools


def entry(case, raw, source="gemini"):
    """Một ca fixture: {"khoa", "nguon", "tra_loi"} với `raw` là chuỗi AI trả (đã bỏ phần suy nghĩ)."""
    memory = case[3] if len(case) > 3 else None
    return {"khoa": key(case[1], memory), "nguon": source, "tra_loi": raw}


def dumps(entries):
    return json.dumps({"phien_ban": 1, "ca": entries}, ensure_ascii=False, indent=1)

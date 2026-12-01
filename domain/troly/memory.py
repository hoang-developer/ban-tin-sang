"""Trí nhớ hội thoại ngắn của trợ lý (docs/thiet-ke-planner.md mục 5): tối đa MAX_TURNS lượt, hết hạn TTL_SECONDS sau lượt gần nhất,
chỉ lưu NHÃN (ý định, chủ đề, công cụ và tham số), không bao giờ lưu chữ người dùng gõ hay chữ AI viết. Dùng để hiểu "còn tháng
trước thì sao?" thừa kế chủ đề của lượt trước. Thuần."""
from datetime import datetime

MAX_TURNS = 6
TTL_SECONDS = 30 * 60
INTENTS = ("hoi_so", "tro_chuyen", "ghi_viec", "hoi_lai", "xem", "ngoai_pham_vi")
TOPICS = ("chi_tieu", "no", "tai_san", "du_phong", "ngan_sach", "dau_tu", "ke_hoach", "chung")
MAX_TOOLS = 3
MAX_PARAM = 30  # độ dài tối đa một tham số chữ (ví dụ tên nhóm "ăn uống"): không đủ chỗ cho câu tự do


def clean_params(params):
    """Tham số công cụ chỉ giữ số và chữ ngắn (khóa chữ thường), bỏ mọi thứ khác."""
    out = {}
    for key, value in (params or {}).items():
        if not isinstance(key, str) or not key.isidentifier() or isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            out[key] = value
        elif isinstance(value, str) and value.strip() and len(value.strip()) <= MAX_PARAM:
            out[key] = value.strip()
    return out


def turn(intent, topic, tools, now):
    """Một lượt đã chuẩn hóa: nhãn lạ thành "chung"/bỏ, công cụ tối đa MAX_TOOLS."""
    return {"luc": now.isoformat(timespec="seconds"), "y_dinh": intent if intent in INTENTS else "ngoai_pham_vi",
            "chu_de": topic if topic in TOPICS else "chung",
            "cong_cu": [{"ten": str(t["ten"])[:40], "tham_so": clean_params(t.get("tham_so"))}
                        for t in (tools or []) if isinstance(t, dict) and t.get("ten")][:MAX_TOOLS]}


def alive(turns, now):
    """Các lượt còn hiệu lực: cả bộ nhớ hết hạn TTL_SECONDS sau lượt gần nhất."""
    if not turns:
        return []
    try:
        age = (now - datetime.fromisoformat(turns[-1]["luc"])).total_seconds()
    except (KeyError, TypeError, ValueError):
        return []
    return list(turns) if 0 <= age <= TTL_SECONDS else []


def add(turns, new, now):
    """Thêm một lượt vào bộ nhớ còn hiệu lực, giữ MAX_TURNS lượt gần nhất."""
    return (alive(turns, now) + [new])[-MAX_TURNS:]


def summary(turns, now):
    """Bản tóm tắt cho lời dặn của AI (chỉ nhãn), một dòng mỗi lượt; "" khi không còn gì."""
    lines = []
    for t in alive(turns, now):
        tools = ", ".join(f"{c['ten']}({', '.join(f'{k}={v}' for k, v in c['tham_so'].items())})" for c in t.get("cong_cu", []))
        lines.append(f"- {t['y_dinh']} / {t['chu_de']}" + (f": {tools}" if tools else ""))
    return "\n".join(lines)

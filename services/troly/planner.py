"""Planner hai lượt (docs/thiet-ke-planner.md mục 3): lượt 1 AI lập kế hoạch (JSON, không kèm số liệu cá nhân), code chạy công cụ chỉ đọc
(services/troly/tools.py), lượt 2 AI soạn câu từ số liệu đã che tên. Trả dữ liệu; chữ mẫu và nút do presentation/interface dựng."""
from domain.chitieu import classify
from domain.chitieu.categories import CATEGORIES
from domain.common.dates import WEEKDAYS
from domain.troly import memory as memory_rules
from domain.troly import planner as rules
from infrastructure import ai
from repositories.troly import memory as memory_repo
from services.troly import tools

PLAN_TOKENS, COMPOSE_TOKENS = 400, 500
COMPOSE_MIN_SECONDS = 10  # còn ít hơn ngần này giây trong hạn của lượt xử lý thì khỏi gọi lượt 2, dùng câu mẫu
DEFAULT_GROUPS = {classify.bare(label) for label, _ in CATEGORIES.values()} | {"Tổng chi", "Chi hằng ngày"}


def plan(text, day, now, chat):
    """Lượt 1: kế hoạch hợp lệ (domain.troly.planner.read). Lỗi AI, JSON hỏng hay sai lược đồ thì ném RuntimeError (nơi gọi xuống bậc
    dự phòng, không thử lại để tiết kiệm lượt AI)."""
    memory = memory_rules.summary(memory_repo.load(chat, now), now)
    system = rules.system_plan(day, WEEKDAYS[day.weekday()], tools.catalog(), memory)
    out, _ = ai.chat(system, text.strip()[:300], max_tokens=PLAN_TOKENS, timeout=15, budget=25, use="ke_hoach")
    parsed = rules.read(ai.first_json(out))
    if parsed is None:
        raise RuntimeError(f"AI trả kế hoạch không đúng lược đồ: {out[:100]!r}")
    return parsed


def run_tools(plan_, day):
    """Chạy các công cụ của kế hoạch (tối đa 3, bỏ công cụ lỗi hay tên lạ)."""
    return tools.run_plan(plan_["cong_cu"], day)


def mask_group(name, names):
    """Tên nhóm gửi AI: nhóm có sẵn giữ nguyên; nhóm do người dùng tự đặt (có thể chứa tên riêng) đổi thành mã G1, G2…"""
    if name in DEFAULT_GROUPS:
        return name
    for code, real in names.items():
        if real == name:
            return code
    code = f"G{sum(1 for c in names if c.startswith('G')) + 1}"
    names[code] = name
    return code


def safe_payload(results):
    """(dữ liệu gửi AI ở lượt 2, bảng {mã: tên thật}). Chỉ số liệu tổng hợp; tên khoản nợ đã là mã N1…; tên nhóm tự đặt đổi thành mã;
    tham số "nhom" (chữ người dùng gõ) bỏ khỏi dữ liệu."""
    names, payload = {}, []
    for r in results:
        item = {"cong_cu": r["ten"], "tham_so": {k: v for k, v in r["tham_so"].items() if k != "nhom"}}
        names.update(r.get("nhan") or {})
        if r.get("thieu"):
            item["thieu"] = r["thieu"]
        else:
            data = r["so_lieu"]
            if r.get("nhom"):
                item["nhom"] = mask_group(r["nhom"], names)
            if isinstance(data.get("ngan_sach"), list):
                data = {**data, "ngan_sach": [{**x, "nhom": mask_group(x["nhom"], names)} for x in data["ngan_sach"]]}
            item["so_lieu"] = data
        payload.append(item)
    return payload, names


def compose(text, results):
    """Lượt 2: (câu AI viết còn mã che tên, bảng {mã: tên thật}); câu rỗng nếu không gọi được vì hết thời gian. Nơi gọi lọc rào chắn trên câu
    còn mã rồi mới đổi mã về tên thật (restore_names), nên tên riêng không bị coi là mã chứng khoán."""
    left = ai.time_left()
    payload, names = safe_payload(results)
    if left is not None and left < COMPOSE_MIN_SECONDS:
        return "", names
    out, _ = ai.chat(rules.system_compose(), rules.compose_input(text, payload), max_tokens=COMPOSE_TOKENS, timeout=15, budget=20, use="soan")
    return out.strip(), names

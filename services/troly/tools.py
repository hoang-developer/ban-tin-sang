"""Công cụ chỉ đọc cho planner (docs/thiet-ke-planner.md mục 4): mỗi công cụ tái dùng service sẵn có và trả DỮ LIỆU có cấu trúc, không
dựng chữ (câu mẫu do presentation/troly/tools_view.py dựng). Tên riêng (khoản nợ) trả bằng mã N1, N2… cùng bảng "nhan" mã -> tên để
code đổi lại sau khi AI viết câu; số tiền là số nguyên đồng. Thiếu dữ liệu thì trả {"thieu": lý do}, không suy đoán.

Tham số qua danh sách trắng (check_params): công cụ không bao giờ nhận câu tự do của người dùng."""
import re
import sys
from datetime import timedelta

from domain.chitieu import classify, flow
from domain.chitieu import period as periods
from domain.chitieu.kinds import NOT_SPEND
from domain.no import debt as debt_rules
from repositories.chitieu import groups as groups_repo
from repositories.chitieu import ledger as ledger_repo

PERIODS = ("ngay", "tuan", "thang", "thang_truoc")
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MAX_NAME = 30


def parse_period(value, day):
    """"thang" | "thang_truoc" | "tuan" | "ngay" | "YYYY-MM" -> bộ kỳ (từ, tới, tên, từ trước, tới trước, tên trước) của domain.chitieu.period;
    None nếu không hợp lệ."""
    value = str(value or "thang")
    if value in PERIODS:
        return periods.period("thangtruoc" if value == "thang_truoc" else value, day)
    if MONTH.match(value):
        year, month = int(value[:4]), int(value[5:])
        if (year, month) > (day.year, day.month):
            return None
        return periods.full_month(year, month, day)
    return None


def check_params(spec, params):
    """Tham số đã qua danh sách trắng: khóa lạ bỏ; "ky" phải hợp lệ; "nhom" là chữ ngắn. None nếu thiếu tham số bắt buộc hay sai."""
    params = params if isinstance(params, dict) else {}
    out = {}
    for name, kind in spec.items():
        raw = params.get(name)
        if name == "ky":
            out[name] = str(raw) if raw is not None and (str(raw) in PERIODS or MONTH.match(str(raw))) else "thang"
        elif name == "nhom":
            text = str(raw or "").strip()
            if not text or len(text) > MAX_NAME:
                return None
            out[name] = text
    return out


def period_items(ky, day):
    """(bộ kỳ, các khoản của kỳ, các khoản kỳ trước) hoặc None nếu kỳ không hợp lệ."""
    period = parse_period(ky, day)
    if not period:
        return None
    start, end, _, prev_start, prev_end, _ = period
    return period, ledger_repo.between(start, end), ledger_repo.between(prev_start, prev_end)


def logged_days(items):
    return len({e["ngay"] for e in items if e["nhom"] not in NOT_SPEND})


def chi_theo_ky(day, ky="thang"):
    got = period_items(ky, day)
    if not got:
        return {"thieu": "kỳ không hợp lệ"}
    (start, end, _, ps, pe, _), items, prev = got
    if not items:
        return {"thieu": "chưa có khoản nào trong kỳ này"}
    debt = flow.debt_group_of(groups_repo.config())
    days = (end - start).days + 1
    spent = flow.spent(items, debt)
    return {"ky": ky, "tu": start.isoformat(), "den": end.isoformat(),
            "so_lieu": {"chi": round(spent), "thu": round(flow.income(items)), "tra_goc_no": round(flow.repaid(items, debt)),
                        "lai_lo_dau_tu": round(flow.invest(items)), "so_khoan": len(flow.spending(items, debt)),
                        "so_ngay": days, "so_ngay_co_ghi": logged_days(items), "tb_moi_ngay": round(spent / days),
                        "chi_ky_truoc": round(flow.spent(prev, debt))}}


def chi_theo_nhom(day, nhom, ky="thang"):
    cfg = groups_repo.config()
    code = classify.find_group(nhom, cfg)
    if not code:
        return {"thieu": "không có nhóm tên này"}
    got = period_items(ky, day)
    if not got:
        return {"thieu": "kỳ không hợp lệ"}
    (start, end, _, _, _, _), items, prev = got
    debt = flow.debt_group_of(cfg)
    mine = [e for e in flow.spending(items, debt) if e["nhom"] == code]
    total = flow.spent(items, debt)
    spent = sum(e["tien"] for e in mine)
    return {"ky": ky, "nhom": classify.bare(classify.name(code, cfg)),
            "so_lieu": {"chi": round(spent), "so_khoan": len(mine), "ty_le_tren_tong_chi": round(spent / total * 100) if total else 0,
                        "chi_ky_truoc": round(sum(e["tien"] for e in flow.spending(prev, debt) if e["nhom"] == code))}}


def tien_do_ngan_sach(day):
    from services.chitieu import budget
    rows = budget.all_progress(day)
    if not rows:
        return {"thieu": "chưa đặt ngân sách nào (/ngansach)"}
    cfg = groups_repo.config()
    return {"so_lieu": {"ngan_sach": [{"nhom": {"tong": "Tổng chi", "hangngay": "Chi hằng ngày"}.get(code) or classify.bare(
        classify.name(code, cfg)), "da_chi": round(spent), "han_muc": round(limit), "phan_tram": round(spent / limit * 100)}
        for code, spent, limit in rows]}}


def moi_ngay_duoc_tieu(day):
    from services.kehoach import plan
    s = plan.spendable_safe(day)
    if not s:
        return {"thieu": "chưa tính được (cần ghi lương hoặc đặt ngân sách tổng)"}
    return {"so_lieu": {"moi_ngay": round(s["per_day"]), "hom_nay_con": round(s["today_left"]), "da_chi_ky": round(s["spent"]),
                        "han_muc_ky": round(s["limit"])}, "co_so": s["basis"]}


def ke_hoach_chia_luong(day):
    from services.kehoach import plan
    n = plan.numbers(day)
    if not n["income"]:
        return {"thieu": "chưa biết thu của kỳ này (ghi lương hoặc /luong)"}
    return {"so_lieu": {"thu": round(n["income"]), "no_can_tra": round(n["debt_need"]), "chi_tieu_du_kien": round(n["spend"]),
                        "quy_du_phong_can_nap": round(n["fund_target"]), "phan_du": None if n["left"] is None else round(n["left"])},
            "co_so_thu": n["income_basis"] or "lương đã ghi"}


def tai_san(day):
    from services.taisan import valuation
    v = valuation.valuation(day)
    if not v["rows"]:
        return {"thieu": "chưa khai báo tài sản nào (/taisan)"}
    kinds = {}
    for kind, _, _, value, cost, _ in v["rows"]:
        if kind != "no":
            kinds[kind] = kinds.get(kind, 0) + round(value)
    return {"so_lieu": {"theo_loai": kinds, "tong_tai_san": round(v["assets"]), "tong_no": round(v["debts"]),
                        "tai_san_rong": round(v["net"])}}


def no(day):
    from services.no import debt as debt_service
    items = debt_service.active()
    if not items:
        return {"thieu": "không có khoản nợ nào đang trả"}
    names, rows = {}, []
    for i, d in enumerate(items, 1):
        code = f"N{i}"
        names[code] = d["ten"]
        s = debt_rules.schedule(d, day)
        rows.append({"ma": code, "con": round(d["tien"]), "moi_thang": round(d.get("thang") or 0), "lai_nam": d.get("lai"),
                     "du_kien_xong": s[1] if s else None})
    return {"so_lieu": {"tong_con": round(sum(d["tien"] for d in items)), "moi_thang": round(sum(r["moi_thang"] for r in rows)),
                        "khoan_no": rows}, "nhan": names}


def quy_du_phong(day):
    from services.duphong import reserve
    f = reserve.status(day)
    if not f.monthly:
        return {"thieu": "chưa tính được (cần ghi chép thêm ngày)"}
    return {"so_lieu": {"so_du": round(f.balance), "muc_tieu": round(f.target), "so_thang_chi": f.months,
                        "chi_thiet_yeu_moi_thang": round(f.monthly), "can_nap_moi_thang": round(f.per_month),
                        "han": f.deadline.isoformat(), "du_cho_bao_nhieu_thang": round(f.covered, 1)}}


def dau_tu_quy(day):
    from services.dautu import status as dautu_status
    from repositories.dautu import fund as dautu_fund
    cfg = dautu_fund.load()
    if not cfg.get("ma") or cfg.get("tat"):
        return {"thieu": "chưa bật đầu tư quỹ mở (/dautu)"}
    s = dautu_status.status(cfg)
    gain = s["value"] - s["invested"] if s["invested"] else 0
    return {"quy": cfg["ma"], "so_lieu": {"gia_tri": round(s["value"]), "da_mua": round(s["invested"]), "lai_lo": round(gain),
                                          "ke_hoach_thang": round(s["plan"]), "nen_mua": round(s["buy"]), "quy_cho": round(s["cash"])}}


TOOLS = {
    "chi_theo_ky": {"mo_ta": "chi, thu, trả nợ, lãi/lỗ đầu tư, trung bình mỗi ngày của một kỳ", "tham_so": {"ky": "ky"}, "ham": chi_theo_ky},
    "chi_theo_nhom": {"mo_ta": "chi của một nhóm (ăn uống, đi lại…) trong một kỳ", "tham_so": {"nhom": "chu", "ky": "ky"},
                      "ham": chi_theo_nhom},
    "tien_do_ngan_sach": {"mo_ta": "đã chi so với hạn mức các ngân sách đã đặt", "tham_so": {}, "ham": tien_do_ngan_sach},
    "moi_ngay_duoc_tieu": {"mo_ta": "mỗi ngày được tiêu bao nhiêu, hôm nay còn bao nhiêu", "tham_so": {}, "ham": moi_ngay_duoc_tieu},
    "ke_hoach_chia_luong": {"mo_ta": "chia lương kỳ này: thu, nợ, chi tiêu dự kiến, quỹ dự phòng, phần dư", "tham_so": {},
                            "ham": ke_hoach_chia_luong},
    "tai_san": {"mo_ta": "tài sản theo loại, tổng nợ, tài sản ròng", "tham_so": {}, "ham": tai_san},
    "no": {"mo_ta": "các khoản nợ đang trả: còn bao nhiêu, mỗi tháng, bao giờ xong", "tham_so": {}, "ham": no},
    "quy_du_phong": {"mo_ta": "quỹ dự phòng: số dư, mục tiêu, cần nạp mỗi tháng", "tham_so": {}, "ham": quy_du_phong},
    "dau_tu_quy": {"mo_ta": "đầu tư quỹ mở định kỳ: giá trị, lãi/lỗ, nên mua tháng này", "tham_so": {}, "ham": dau_tu_quy},
}


def catalog():
    """Danh mục công cụ cho lời dặn của AI (tĩnh, không có dữ liệu cá nhân): một dòng mỗi công cụ."""
    lines = []
    for name, tool in TOOLS.items():
        params = ", ".join(f"{p}: {'thang|thang_truoc|tuan|ngay|YYYY-MM' if kind == 'ky' else 'tên nhóm'}"
                           for p, kind in tool["tham_so"].items())
        lines.append(f"- {name}({params}): {tool['mo_ta']}")
    return "\n".join(lines)


def run(name, params, day):
    """Chạy một công cụ trong danh mục: kết quả dict ({"thieu": …} khi chưa đủ dữ liệu), None nếu tên lạ, tham số sai hay công cụ lỗi
    (lỗi chỉ ghi stderr, người gọi bỏ công cụ đó)."""
    tool = TOOLS.get(name)
    clean = check_params(tool["tham_so"], params) if tool else None
    if clean is None:
        return None
    try:
        result = tool["ham"](day, **clean)
    except Exception as e:
        print(f"[lỗi] công cụ {name}: {e!r}", file=sys.stderr)
        return None
    return {"ten": name, "tham_so": clean, **result}


def run_plan(plan, day, limit=3):
    """Chạy các công cụ trong kế hoạch [{ten, tham_so}] (tối đa `limit`, bỏ tên lạ, tham số sai, trùng lặp): danh sách kết quả."""
    out, seen = [], set()
    for item in (plan or [])[:limit * 2]:
        if not isinstance(item, dict):
            continue
        key = (item.get("ten"), repr(sorted((item.get("tham_so") or {}).items())) if isinstance(item.get("tham_so"), dict) else "")
        if key in seen:
            continue
        seen.add(key)
        got = run(item.get("ten"), item.get("tham_so"), day)
        if got:
            out.append(got)
        if len(out) >= limit:
            break
    return out

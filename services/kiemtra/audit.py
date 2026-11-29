"""Quét dữ liệu tìm nghi vấn do các lỗi cũ (chỉ đọc, không ghi gì). Trả dữ liệu có cấu trúc."""
import sys
from datetime import timedelta

from domain.kiemtra import audit as rules
from repositories.chitieu import ledger as ledger_repo
from repositories.dautu import fund as dautu_fund
from repositories.doichieu import reconcile as reconcile_repo
from repositories.taisan import assets as assets_repo

MONTHS_BACK = 24  # quét sổ chi tiêu lùi tối đa ngần này tháng


def all_entries(day):
    out, ym = [], day.replace(day=1)
    for _ in range(MONTHS_BACK):
        out += ledger_repo.load(ym.strftime("%Y-%m"))
        ym = (ym - timedelta(days=1)).replace(day=1)
    return out


def reconciled_months():
    """{mã ngăn: {các tháng đã đối chiếu}} từ các lần đối chiếu đã lưu."""
    out = {}
    for ym, month in reconcile_repo.load_all().items():
        for item_id in month.get("muc", {}):
            out.setdefault(str(item_id), set()).add(ym)
    return out


def wait_check(data):
    """(số dư quỹ chờ, tiền đã ghi nhận để vào, phần dư) nếu có quỹ chờ đầu tư; None nếu không có."""
    wait = next((it for it in data["items"] if it["loai"] == "tien" and it.get("dautu")), None)
    cfg = dautu_fund.load()
    if not wait or not cfg.get("ma"):
        return None
    inflow = sum(cfg.get("nap", {}).values()) + sum(cfg.get("ngoai", {}).values())
    return wait["tien"], inflow, rules.wait_excess(wait["tien"], inflow)


def scan(day):
    """{"backdated": [khoản], "reset_savings": [sổ], "wait": (số dư, đã ghi nhận, dư) hoặc None, "scanned": số khoản}."""
    entries = all_entries(day)
    data = assets_repo.load()
    try:
        wait = wait_check(data)
    except Exception as e:
        print(f"[lỗi] kiểm tra quỹ chờ: {e!r}", file=sys.stderr)
        wait = None
    return {"backdated": rules.backdated(entries), "reset_savings": rules.reset_savings(data["items"], reconciled_months()),
            "wait": wait, "scanned": len(entries)}

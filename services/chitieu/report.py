"""Số liệu báo cáo chi tiêu một kỳ: các khoản, kỳ trước để so sánh, tiến độ ngân sách (chỉ báo cáo tháng này)."""
from domain.chitieu import period as periods
from domain.chitieu import flow
from domain.chitieu.kinds import NOT_SPEND
from repositories.chitieu import groups as groups_repo
from repositories.chitieu import ledger as ledger_repo
from services.chitieu import budget


def logged_days(items):
    """Số ngày có ghi ít nhất một khoản chi (không tính thu nhập): để báo cáo nói rõ "ghi N/M ngày"."""
    return len({e["ngay"] for e in items if e["nhom"] not in NOT_SPEND})


def report_data(kind, day):
    """{"kind", "period": (từ, tới, tên, từ trước, tới trước, tên trước), "items", "prev_total", "logged", "prev_logged",
    "budget"}."""
    period = periods.period(kind, day)
    start, end, _, prev_start, prev_end, _ = period
    items = ledger_repo.between(start, end)
    debt = flow.debt_group_of(groups_repo.config())
    prev = ledger_repo.between(prev_start, prev_end) if items else []
    return {"kind": kind, "period": period, "items": items, "prev_total": flow.spent(prev, debt) if items else 0,
            "logged": logged_days(items), "prev_logged": logged_days(prev),
            "budget": budget.all_progress(day) if kind == "thang" and items else []}

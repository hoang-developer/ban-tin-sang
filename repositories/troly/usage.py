"""Bộ đếm lượt gọi AI mỗi ngày: một chỗ cho mọi chức năng (docs/thiet-ke-planner.md mục 7). Ngày tính theo ngày hạn mức của Gemini gói miễn phí
(nửa đêm giờ Thái Bình Dương, xấp xỉ 15 giờ trước giờ Việt Nam)."""
from datetime import timedelta

from infrastructure import kho
from repositories import keys

DAY_SHIFT = timedelta(hours=15)
KEEP_SECONDS = 3 * 86400


def quota_day(now):
    return (now - DAY_SHIFT).date().isoformat()


def _count(key):
    if not kho.ready():
        return 0
    try:
        return int(kho.command("GET", key) or 0)
    except (TypeError, ValueError):
        return 0


def used(now):
    """Số lượt AI thành công hôm nay (0 nếu chưa có kho)."""
    return _count(keys.ai_calls(quota_day(now)))


def limit_hits(now):
    """Số lần nhà cung cấp báo hết lượt (429) hôm nay."""
    return _count(keys.ai_limit_hits(quota_day(now)))


def _bump(key):
    if kho.ready():
        kho.command("INCR", key)
        kho.command("EXPIRE", key, KEEP_SECONDS)


def record(now):
    _bump(keys.ai_calls(quota_day(now)))


def record_limit_hit(now):
    _bump(keys.ai_limit_hits(quota_day(now)))

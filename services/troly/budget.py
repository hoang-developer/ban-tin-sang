"""Nối bộ đếm lượt AI (repositories/troly/usage.py) với máy khách AI: mỗi lượt thành công được đếm, và việc kém ưu tiên bị từ chối khi hạn mức
hao dần (domain/troly/budget.py). Đếm hay đọc kho lỗi thì cho qua, không chặn người dùng."""
import sys

from domain.troly import budget as rules
from infrastructure import ai, clock
from repositories.troly import usage


def level(now=None):
    """Bậc dùng AI hôm nay (0-3); 0 nếu chưa có kho hay đọc lỗi."""
    now = now or clock.now_vn()
    try:
        return rules.level(usage.used(now), ai.daily_limit())
    except Exception as e:
        print(f"[lỗi] đọc lượt AI đã dùng: {e!r}", file=sys.stderr)
        return 0


def allows(use, now=None):
    return rules.allows(use, level(now))


def notice(now=None):
    return rules.notice(level(now))


def gate(use):
    lvl = level()
    if not rules.allows(use, lvl):
        raise RuntimeError(rules.refusal(use, lvl))


def on_result(result):
    now = clock.now_vn()
    usage.record(now) if result == "ok" else usage.record_limit_hit(now)


def install():
    """Cài móc đếm và chặn vào ai.chat (gọi nhiều lần vẫn một lần)."""
    ai.gate, ai.on_result = gate, on_result


def status_text(now=None):
    """Dòng tình trạng cho trang cài đặt: lượt đã dùng, hạn mức, số lần báo hết lượt."""
    now = now or clock.now_vn()
    used, limit = usage.used(now), ai.daily_limit()
    text = f"đã gọi AI {used}/{limit} lượt hôm nay (bậc {rules.level(used, limit)})"
    hits = usage.limit_hits(now)
    return text + (f", nhà cung cấp báo hết lượt {hits} lần" if hits else "")

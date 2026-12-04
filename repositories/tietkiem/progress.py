"""ProgressRepo: cấu hình "tiết kiệm từ khi dùng bot" (khóa keys.SAVINGS) và cờ mừng mốc thành tích.

{"bat_dau", "khong_tieu": [ngày ISO], "nhac": bool, "da_chuyen": đồng,
"chuyen_ky": {"ky": "YYYY-MM", "tien": đồng đã chuyển trong tháng kế hoạch đó}}. bat_dau thiếu: ngày ghi đầu tiên trong sổ.
Khóa "moc", "moc_tay" của bản cũ (mốc cố định) bị bỏ khi đọc.
"""
from domain.tietkiem.progress import with_defaults
from repositories import keys, store

FIVE_YEARS = 5 * 365 * 86400


def load():
    return with_defaults(store.get(keys.SAVINGS, {}))


def save(cfg):
    store.put(keys.SAVINGS, {k: v for k, v in cfg.items() if not k.startswith("_")})


def claim_streak_mark(n):
    """True nếu đây là lần đầu báo mốc chuỗi n ngày (và đánh dấu đã báo)."""
    return store.put_new(keys.savings_streak_milestone(n), True, FIVE_YEARS)


def claim_month_win(ym):
    """True nếu đây là lần đầu mừng tháng ym chi lặt vặt ít hơn tháng trước (và đánh dấu đã mừng)."""
    return store.put_new(keys.savings_month_win(ym), True, FIVE_YEARS)

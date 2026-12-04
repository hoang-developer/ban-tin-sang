"""Tiết kiệm từ khi dùng bot: chi lặt vặt mỗi ngày so với mốc trước khi dùng bot, chuỗi ngày ghi chép, mốc thành tích.

- Mốc của mỗi người: chi lặt vặt (mỗi khoản dưới 1 triệu, không tính thu nhập, trả nợ) trung bình mỗi ngày trong BASE_DAYS
  ngày tính được đầu tiên của chính người đó. Trước đó chưa có mốc nên chưa có số "đã bớt" ("đang đo mốc, còn N ngày").
  Tự đặt: /tietkiem moc 300k (cờ moc_tay); /tietkiem moc tudo về tự đo.
- Ngày tính được: có ít nhất một khoản lặt vặt, hoặc bấm "Hôm nay không tiêu". Ngày chỉ có khoản lớn hay trả nợ thì vẫn
  giữ chuỗi ngày ghi chép nhưng không cộng mốc vào số đã bớt (không phải tiết kiệm). Bớt được = mốc − chi lặt vặt của ngày
  đó. Ngày không ghi gì thì bỏ qua. Hôm nay chưa hết ngày nên chưa cộng vào số đã bớt.
- Chuỗi ngày ghi chép: ghi bù ngày hôm qua thì chuỗi vẫn giữ. Nghiên cứu (Silverman & Barasch 2023) cho thấy chuỗi bị đứt
  làm giảm động lực, cho sửa lại thì đỡ; nên bot không nhấn vào chuyện đứt chuỗi, chỉ hiện chuỗi hiện tại và kỷ lục.
- Đã để dành thật: tiền nạp quỹ dự phòng và góp đầu tư từ ngày bắt đầu (trả gốc nợ chỉ trả lại tiền đã tiêu, không tính).
  "Đã bớt" chỉ để động viên; số gợi ý chuyển đi (movable) lấy từ phần dư của kế hoạch chia lương, do service tính.
Luật thuần: không kho, không chữ hiển thị.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

BASE_DAYS = 14  # số ngày tính được đầu tiên dùng để đo mốc
SMALL = 1_000_000  # khoản lặt vặt: dưới 1 triệu (khoản lớn, thất thường không tính, giống cách tính mốc)
STREAK_MARKS = (7, 30, 100, 365)
SAVED_MARKS = (1_000_000, 5_000_000, 10_000_000, 20_000_000, 50_000_000, 100_000_000)


def with_defaults(stored):
    """Cấu hình đầy đủ: {"moc", "moc_tay", "bat_dau", "khong_tieu", "nhac", "da_chuyen", "chuyen_ky"} cộng các giá trị đã
    lưu. moc chỉ có nghĩa khi moc_tay: mốc lưu từ bản cũ (mặc định chung của một người) bị bỏ, bot đo lại từ sổ của bạn.
    bat_dau None: service lấy ngày ghi đầu tiên."""
    stored = dict(stored or {})
    if not stored.get("moc_tay"):
        stored.pop("moc", None)
    return {"moc": None, "moc_tay": False, "bat_dau": None, "khong_tieu": [], "nhac": True, "da_chuyen": 0,
            "chuyen_ky": None, **stored}


def is_debt(entry, debt_group):
    """Khoản trả nợ (đánh dấu nợ, hoặc thuộc nhóm trả nợ): không tính vào chi lặt vặt."""
    return bool(entry.get("no")) or (debt_group is not None and entry["nhom"] == debt_group)


def collect_days(cfg, today, entries, debt_group, income_code):
    """({ngày: chi lặt vặt}, {ngày có ghi}, {ngày tính được}) từ các khoản đã ghi và các ngày bấm "không tiêu".
    Ngày có ghi dùng cho chuỗi; ngày tính được (có khoản lặt vặt hoặc bấm không tiêu) dùng cho mốc và số đã bớt."""
    small, logged = {}, set()
    for e in entries:
        if e["nhom"] in income_code:  # nhóm không phải chi tiêu (thu nhập, lãi/lỗ đầu tư)
            continue
        d = date.fromisoformat(e["ngay"])
        logged.add(d)
        if e["tien"] < SMALL and not is_debt(e, debt_group):
            small[d] = small.get(d, 0) + e["tien"]
    marked = {date.fromisoformat(x) for x in cfg["khong_tieu"] if cfg["bat_dau"] <= x <= today.isoformat()}
    return small, logged | marked, set(small) | marked


def streaks(logged, today):
    """(chuỗi hiện tại, kỷ lục). Hôm nay chưa ghi thì chuỗi tính tới hôm qua (vẫn còn, chưa đứt)."""
    d = today if today in logged else today - timedelta(days=1)
    current = 0
    while d in logged:
        current += 1
        d -= timedelta(days=1)
    best = run = 0
    prev = None
    for d in sorted(logged):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return current, best


@dataclass
class Progress:
    base: int | None  # mốc chi lặt vặt mỗi ngày; None: đang đo mốc (chưa đủ BASE_DAYS ngày tính được)
    start: date
    saved: float  # đã bớt so với mốc từ ngày bắt đầu (âm: chi hơn mốc)
    days: int  # số ngày có ghi đã qua
    elapsed: int  # số ngày đã qua từ ngày bắt đầu (không tính hôm nay)
    month_saved: float
    month_days: int
    avg: float | None  # chi lặt vặt trung bình mỗi ngày tính được đã qua; None nếu chưa có ngày nào
    spent_today: float
    today_logged: bool
    yesterday_logged: bool
    streak: int
    best: int
    real: dict  # {"duphong", "dautu", "tra_no"}: tiền đã để dành thật
    weeks: list  # [(thứ Hai, chi TB/ngày, số ngày)] 4 tuần gần nhất
    movable: int  # phần dư của kế hoạch chia lương chưa chuyển đi, làm tròn 100k (service tính, mặc định 0)
    cfg: dict = field(repr=False, default_factory=dict)
    base_left: int = 0  # số ngày tính được còn thiếu để đo xong mốc (0 khi đã có mốc)
    auto: bool = True  # mốc do bot đo (False: bạn tự đặt)
    logged_days: int = 0  # số ngày có ghi (kể cả ngày chỉ có khoản lớn) đã qua
    cmp_from: date | None = None  # ngày đầu của đoạn so với mốc: sau BASE_DAYS ngày dùng để đo mốc (mốc tự đặt: từ ngày bắt đầu)
    cmp_days: int = 0  # số ngày tính được trong đoạn so với mốc (đã qua, không tính hôm nay)
    cmp_saved: float = 0  # tổng (mốc − chi lặt vặt) của các ngày trong đoạn đó (âm: chi hơn mốc)

    @property
    def measuring(self):
        return self.base is None

    @property
    def real_total(self):
        return sum(self.real.values())


def measure_base(cfg, past_counted, small):
    """(mốc, tự đo?): mốc tự đặt, hoặc trung bình chi lặt vặt BASE_DAYS ngày tính được đầu tiên; None nếu chưa đủ ngày."""
    if cfg.get("moc_tay") and cfg.get("moc"):
        return cfg["moc"], False
    if len(past_counted) < BASE_DAYS:
        return None, True
    first = past_counted[:BASE_DAYS]
    base = round(sum(small.get(d, 0) for d in first) / BASE_DAYS)
    return (base or None), True


def build_progress(cfg, today, small, logged, real, counted=None):
    """counted: các ngày tính được (mặc định: mọi ngày có ghi, cho nơi gọi chưa tách)."""
    counted = logged if counted is None else counted
    past = sorted(d for d in counted if d < today)  # hôm nay chưa hết ngày: chưa cộng
    base, auto = measure_base(cfg, past, small)
    saved = sum(base - small.get(d, 0) for d in past) if base else 0
    month = [d for d in past if d.month == today.month and d.year == today.year]
    start = date.fromisoformat(cfg["bat_dau"])
    elapsed = max(0, (today - start).days)  # số ngày đã qua (không tính hôm nay)
    current, best = streaks(logged, today)
    spent_past = sum(small.get(d, 0) for d in past)
    compared = (past[BASE_DAYS:] if auto else past) if base else []  # 14 ngày đo mốc cộng lại ≈ 0 theo cách tính: không so
    weeks = []
    for i in range(4):  # 4 tuần gần nhất (thứ Hai–Chủ nhật), chỉ ngày đã qua và tính được
        monday = today - timedelta(days=today.weekday() + 7 * i)
        days = [d for d in past if monday <= d < monday + timedelta(days=7)]
        if days:
            weeks.append((monday, sum(small.get(d, 0) for d in days) / len(days), len(days)))
    return Progress(
        base=base, start=start, saved=saved, days=len(past), elapsed=elapsed,
        month_saved=sum(base - small.get(d, 0) for d in month) if base else 0, month_days=len(month),
        avg=spent_past / len(past) if past else None, spent_today=small.get(today, 0),
        today_logged=today in logged, yesterday_logged=today - timedelta(days=1) in logged,
        streak=current, best=best, real=real, weeks=weeks,
        movable=0, cfg=cfg, base_left=0 if base else BASE_DAYS - len(past), auto=auto,
        logged_days=sum(1 for d in logged if d < today),
        cmp_from=compared[0] if compared else None, cmp_days=len(compared),
        cmp_saved=sum(base - small.get(d, 0) for d in compared))


def week_part(base, small, counted, monday, today):
    """(số ngày tính được từ thứ Hai tới hôm nay, số đã bớt trong các ngày đó)."""
    days = [d for d in counted if monday <= d <= today]
    return len(days), sum(base - small.get(d, 0) for d in days)


def reached_streak_marks(p):
    return [n for n in STREAK_MARKS if p.streak >= n]


def reached_saved_marks(p):
    return [m for m in SAVED_MARKS if p.saved >= m]


@dataclass
class Milestones:
    """Mốc thành tích vừa đạt lần đầu (mỗi mốc chỉ báo một lần)."""
    streak: list = field(default_factory=list)
    saved: list = field(default_factory=list)


@dataclass
class NoSpend:
    """Kết quả đánh dấu một ngày không tiêu gì."""
    status: str  # "ngoai_pham_vi" | "da_co_chi" | "ok"
    when: str = ""  # "hôm nay" | "hôm qua"
    progress: Progress | None = None
    milestones: Milestones | None = None


@dataclass
class PeriodInfo:
    """Số đã bớt cho dòng tổng kết tuần/tháng. week_days/week_saved chỉ có khi là tổng kết tuần."""
    progress: Progress
    week_days: int | None = None
    week_saved: float | None = None


@dataclass
class InvestMove:
    """Kết quả chuyển phần đã bớt vào quỹ chờ đầu tư."""
    fund: str
    left: float
    notes: list

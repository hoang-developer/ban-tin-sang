"""Tiết kiệm từ khi dùng bot: chi lặt vặt mỗi ngày của tháng này so với tháng trước, chuỗi ngày ghi chép, mừng khi chi ít hơn.

- So từng tháng (thay cho "mốc" cố định đo từ 14 ngày đầu): trung bình chi lặt vặt mỗi ngày tính được của
  tháng này (các ngày đã trọn, chưa tính hôm nay) so với tháng trước. Chi lặt vặt = khoản dưới 1 triệu, không tính thu nhập và
  trả nợ. Dùng trung bình mỗi ngày nên tháng chưa hết, tháng ngắn hay ngày không ghi không làm lệch. Tháng trước phải có ít nhất
  MIN_PREV_DAYS ngày tính được mới so (không thì "chưa có tháng trước để so"); tháng này phải có ít nhất MIN_THIS_DAYS ngày.
- Ngày tính được: có ít nhất một khoản lặt vặt, hoặc bấm "Hôm nay không tiêu". Ngày chỉ có khoản lớn hay trả nợ thì vẫn
  giữ chuỗi ngày ghi chép nhưng không tính vào trung bình. Ngày không ghi gì thì bỏ qua.
- Mừng: một lần mỗi tháng, khi tháng này (từ MIN_WIN_DAYS ngày tính được) chi lặt vặt mỗi ngày ít hơn tháng trước.
- Chuỗi ngày ghi chép: ghi bù ngày hôm qua thì chuỗi vẫn giữ. Nghiên cứu (Silverman & Barasch 2023) cho thấy chuỗi bị đứt
  làm giảm động lực, cho sửa lại thì đỡ; nên bot không nhấn vào chuyện đứt chuỗi, chỉ hiện chuỗi hiện tại và kỷ lục.
- Đã để dành thật: tiền nạp quỹ dự phòng và góp đầu tư từ ngày bắt đầu (trả gốc nợ chỉ trả lại tiền đã tiêu, không tính).
  Số gợi ý chuyển đi (movable) lấy từ phần dư của kế hoạch chia lương, do service tính.
Luật thuần: không kho, không chữ hiển thị.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

SMALL = 1_000_000  # khoản lặt vặt: dưới 1 triệu (khoản lớn, thất thường không tính)
MIN_PREV_DAYS = 7  # tháng trước cần ngần này ngày tính được mới đủ làm mốc so
MIN_THIS_DAYS = 3  # tháng này cần ngần này ngày tính được mới hiện so sánh
MIN_WIN_DAYS = 7  # tháng này cần ngần này ngày tính được mới mừng
NEAR = 1000  # lệch dưới ngần này đồng mỗi ngày thì coi là ngang nhau
STREAK_MARKS = (7, 30, 100, 365)


def with_defaults(stored):
    """Cấu hình đầy đủ: {"bat_dau", "khong_tieu", "nhac", "da_chuyen", "chuyen_ky"} cộng các giá trị đã lưu. Khóa "moc", "moc_tay" của bản
    cũ (mốc cố định) bị bỏ. bat_dau None: service lấy ngày ghi đầu tiên."""
    stored = dict(stored or {})
    stored.pop("moc", None)
    stored.pop("moc_tay", None)
    return {"bat_dau": None, "khong_tieu": [], "nhac": True, "da_chuyen": 0, "chuyen_ky": None, **stored}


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


def first_of_month(day):
    return day.replace(day=1)


def previous_month(day):
    """Ngày đầu của tháng trước."""
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


@dataclass
class Progress:
    start: date
    days: int  # số ngày tính được đã qua (không tính hôm nay)
    elapsed: int  # số ngày đã qua từ ngày bắt đầu (không tính hôm nay)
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
    logged_days: int = 0  # số ngày có ghi (kể cả ngày chỉ có khoản lớn) đã qua
    this_from: date | None = None  # ngày đầu của đoạn tháng này được so (đầu tháng, hoặc ngày bắt đầu nếu muộn hơn)
    this_days: int = 0  # số ngày tính được của tháng này (đã qua)
    this_avg: float | None = None  # chi lặt vặt TB mỗi ngày tính được của tháng này
    prev_month: date | None = None  # ngày đầu của tháng trước
    prev_days: int = 0  # số ngày tính được của tháng trước
    prev_avg: float | None = None  # chi lặt vặt TB mỗi ngày tính được của tháng trước

    @property
    def measuring(self):
        """Chưa có tháng trước đủ ngày để so."""
        return self.prev_days < MIN_PREV_DAYS

    @property
    def comparable(self):
        return not self.measuring and self.this_days >= MIN_THIS_DAYS

    @property
    def diff(self):
        """Mỗi ngày tháng này chi ít hơn tháng trước bao nhiêu (âm: nhiều hơn); None nếu chưa so được."""
        return self.prev_avg - self.this_avg if self.comparable else None

    @property
    def real_total(self):
        return sum(self.real.values())


def month_stats(small, counted, first, last):
    """(số ngày tính được trong [first, last], chi lặt vặt TB mỗi ngày; None nếu không có ngày nào)."""
    days = [d for d in counted if first <= d <= last]
    return len(days), (sum(small.get(d, 0) for d in days) / len(days) if days else None)


def build_progress(cfg, today, small, logged, real, counted=None):
    """counted: các ngày tính được (mặc định: mọi ngày có ghi, cho nơi gọi chưa tách)."""
    counted = logged if counted is None else counted
    past = sorted(d for d in counted if d < today)  # hôm nay chưa hết ngày: chưa cộng
    start = date.fromisoformat(cfg["bat_dau"])
    elapsed = max(0, (today - start).days)  # số ngày đã qua (không tính hôm nay)
    current, best = streaks(logged, today)
    spent_past = sum(small.get(d, 0) for d in past)
    this_first = first_of_month(today)
    prev_first = previous_month(today)
    this_days, this_avg = month_stats(small, past, this_first, today)
    prev_days, prev_avg = month_stats(small, past, prev_first, this_first - timedelta(days=1))
    weeks = []
    for i in range(4):  # 4 tuần gần nhất (thứ Hai–Chủ nhật), chỉ ngày đã qua và tính được
        monday = today - timedelta(days=today.weekday() + 7 * i)
        days = [d for d in past if monday <= d < monday + timedelta(days=7)]
        if days:
            weeks.append((monday, sum(small.get(d, 0) for d in days) / len(days), len(days)))
    return Progress(
        start=start, days=len(past), elapsed=elapsed, avg=spent_past / len(past) if past else None,
        spent_today=small.get(today, 0), today_logged=today in logged, yesterday_logged=today - timedelta(days=1) in logged,
        streak=current, best=best, real=real, weeks=weeks, movable=0, cfg=cfg,
        logged_days=sum(1 for d in logged if d < today),
        this_from=max(this_first, start), this_days=this_days, this_avg=this_avg,
        prev_month=prev_first, prev_days=prev_days, prev_avg=prev_avg)


def week_part(small, counted, monday, today):
    """(số ngày tính được từ thứ Hai tới hôm nay, chi lặt vặt TB mỗi ngày trong các ngày đó; None nếu không có ngày nào)."""
    days = [d for d in counted if monday <= d <= today]
    return len(days), (sum(small.get(d, 0) for d in days) / len(days) if days else None)


def reached_streak_marks(p):
    return [n for n in STREAK_MARKS if p.streak >= n]


def month_win(p):
    """Tháng này đã chi lặt vặt mỗi ngày ít hơn tháng trước (từ MIN_WIN_DAYS ngày tính được, lệch từ NEAR đồng)?"""
    return bool(p.comparable and p.this_days >= MIN_WIN_DAYS and p.diff >= NEAR)


@dataclass
class Milestones:
    """Mốc thành tích vừa đạt lần đầu (mỗi mốc chỉ báo một lần): chuỗi ngày, và tháng này ít hơn tháng trước (tháng ISO "YYYY-MM")."""
    streak: list = field(default_factory=list)
    month: str | None = None


@dataclass
class NoSpend:
    """Kết quả đánh dấu một ngày không tiêu gì."""
    status: str  # "ngoai_pham_vi" | "da_co_chi" | "ok"
    when: str = ""  # "hôm nay" | "hôm qua"
    progress: Progress | None = None
    milestones: Milestones | None = None


@dataclass
class PeriodInfo:
    """Dòng tổng kết tuần/tháng. week_days/week_avg chỉ có khi là tổng kết tuần."""
    progress: Progress
    week_days: int | None = None
    week_avg: float | None = None


@dataclass
class InvestMove:
    """Kết quả chuyển phần đã bớt vào quỹ chờ đầu tư."""
    fund: str
    left: float
    notes: list

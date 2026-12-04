"""Tiết kiệm từ khi dùng bot: dựng tin Telegram (HTML) và nút từ kết quả của service. Không logic nghiệp vụ, không đọc kho."""
from datetime import timedelta

from domain.common.format import short as format_short
from domain.tietkiem import progress as rules
from presentation.chitieu.view import BACK

USAGE = ("💚 /tietkiem: chi lặt vặt mỗi ngày của tháng này so với tháng trước, chuỗi ngày ghi chép, đã để dành thật\n"
         "/tietkiem khongtieu: hôm nay không tiêu gì (giữ chuỗi; ghi bù hôm qua: /tietkiem khongtieu hôm qua)\n"
         "/tietkiem batdau 04/11: ngày bắt đầu tính\n"
         "/tietkiem nhac tat (hoặc bat): nhắc 21h khi hôm đó chưa ghi gì")
MOC_GONE = ("Bot không còn dùng mốc cố định: mỗi tháng được so với tháng trước (chi lặt vặt trung bình mỗi ngày). "
            "Muốn đổi ngày bắt đầu: /tietkiem batdau dd/mm")


def money(x):
    return format_short(x) if abs(x) >= 1000 else "0đ"


def month_name(day):
    return f"tháng {day.month}"


def milestone_lines(m, p):
    """Các dòng 🎉 cho mốc vừa đạt (m: Milestones)."""
    out = [f"🎉 Ghi chép {n} ngày liên tiếp! Kỷ lục: {p.best} ngày" for n in m.streak]
    if m.month:
        out.append(f"🎉 {month_name(p.this_from).capitalize()} chi lặt vặt ít hơn {month_name(p.prev_month)}: TB {money(p.this_avg)}/ngày so với "
                   f"{money(p.prev_avg)}/ngày ({(p.this_avg - p.prev_avg) / p.prev_avg * 100:+.0f}%)! Phần chi bớt đi chuyển vào quỹ thì thành "
                   "tiền để dành thật: /tietkiem")
    return out


def measuring_text(p):
    """Câu khi chưa có tháng trước đủ ngày để so."""
    if not p.prev_days:
        return "chưa có tháng trước để so"
    return f"{month_name(p.prev_month)} mới có {p.prev_days}/{rules.MIN_PREV_DAYS} ngày ghi, chưa đủ để so"


def compare_phrase(p):
    """"ít hơn 35k/ngày" | "nhiều hơn 10k/ngày" | "ngang tháng trước"; None nếu chưa so được."""
    if not p.comparable:
        return None
    if abs(p.diff) < rules.NEAR:
        return f"ngang {month_name(p.prev_month)}"
    return f"{'ít hơn' if p.diff > 0 else 'nhiều hơn'} {money(abs(p.diff))}/ngày"


def compare_line(p):
    """Câu so với tháng trước: "Tháng này (từ 01/12) chi lặt vặt TB 180k/ngày, tháng trước 215k/ngày → ít hơn 35k/ngày".
    None nếu chưa so được (chưa có tháng trước đủ ngày, hoặc tháng này mới có vài ngày)."""
    phrase = compare_phrase(p)
    if not phrase:
        return None
    return (f"💚 Tháng này (từ {p.this_from:%d/%m}) chi lặt vặt TB {money(p.this_avg)}/ngày, "
            f"{month_name(p.prev_month)} {money(p.prev_avg)}/ngày → {phrase}")


def after_record_lines(p, m, brief=False, first=True):
    """Dòng thêm dưới tin "Đã ghi": chuỗi, chi lặt vặt hôm nay; kèm chúc mừng khi chạm mốc. Câu so với tháng trước (compare_line) chỉ hiện ở
    lần ghi đầu tiên của ngày (first), các lần sau trong ngày bỏ đi cho tin ngắn gọn.
    brief: tin đã có dòng "hôm nay còn được tiêu" (con số chung) nên không hiện thêm chi lặt vặt hôm nay cho đỡ rối.
    Chưa có tháng trước để so thì chỉ có chuỗi ngày."""
    line = f"🔥 {p.streak} ngày" + ("" if brief else f" · hôm nay đã chi lặt vặt {money(p.spent_today)}")
    compare = compare_line(p) if first else None
    return [line] + ([compare] if compare else []) + milestone_lines(m, p)


def home_line(p):
    """Dòng màn hình tổng quan (/menu)."""
    phrase = compare_phrase(p)
    head = (f"{month_name(p.this_from).capitalize()} chi lặt vặt {phrase} so với {month_name(p.prev_month)}" if phrase
            else measuring_text(p).capitalize() if p.measuring else f"{month_name(p.this_from).capitalize()} mới ghi {p.this_days} ngày")
    return (f"💚 {head}" + (f" · để dành thật {money(p.real_total)}" if p.real_total else "")
            + f" · 🔥 {p.streak} ngày")


def buttons(p, day, invest_fund=None):
    rows = []
    quick = []
    if not p.today_logged:
        quick.append(("🙅 Hôm nay không tiêu", f"tk:khong:{day.isoformat()}"))
    yesterday = day - timedelta(days=1)
    if not p.yesterday_logged and yesterday >= p.start:
        quick.append(("↩️ Hôm qua không tiêu", f"tk:khong:{yesterday.isoformat()}"))
    if quick:
        rows.append(quick)
    if p.movable:
        move = []
        if invest_fund:
            move.append((f"📈 {money(p.movable)} → quỹ chờ {invest_fund}", f"tk:chuyen:dt:{p.movable}"))
        move.append((f"🛟 {money(p.movable)} → quỹ dự phòng", f"tk:chuyen:dp:{p.movable}"))
        rows.append(move)
    rows.append([("🔄 Cập nhật", "tk:xem"), BACK])
    return rows


def view_text(p, day, invest_fund=None):
    """(tin, nút) của màn hình /tietkiem. invest_fund: mã quỹ chờ đang bật (hiện nút chuyển vào quỹ chờ), hoặc None."""
    lines = [f"💚 <b>Tiết kiệm từ {p.start:%d/%m/%Y}</b> · chi lặt vặt (khoản dưới 1tr) mỗi ngày, so từng tháng"]
    if p.measuring:
        lines.append(f"Bot so tháng này với tháng trước: {measuring_text(p)} (cần {rules.MIN_PREV_DAYS} ngày ghi). "
                     f"{month_name(p.this_from).capitalize()} đã ghi {p.this_days} ngày"
                     + (f", TB {money(p.this_avg)}/ngày" if p.this_avg is not None else ""))
    else:
        phrase = compare_phrase(p)
        if phrase:
            diff = (p.this_avg - p.prev_avg) / p.prev_avg * 100 if p.prev_avg else 0
            lines.append(f"{'🟢' if p.diff >= rules.NEAR else '🔴' if p.diff <= -rules.NEAR else '⬜'} "
                         f"<b>{month_name(p.this_from).capitalize()} {phrase}</b> ({diff:+.0f}%)")
            lines.append(f"   {month_name(p.this_from).capitalize()}: TB {money(p.this_avg)}/ngày ({p.this_days} ngày) · "
                         f"{month_name(p.prev_month)}: TB {money(p.prev_avg)}/ngày ({p.prev_days} ngày)")
        else:
            lines.append(f"{month_name(p.this_from).capitalize()} mới ghi {p.this_days} ngày trọn vẹn (hôm nay chưa tính), đủ "
                         f"{rules.MIN_THIS_DAYS} ngày bot mới so với {month_name(p.prev_month)} (TB {money(p.prev_avg)}/ngày)")
        if p.this_avg is not None and not phrase:
            lines[-1] += f" · {month_name(p.this_from)} TB {money(p.this_avg)}/ngày"
        today_mark = "⬜" if not p.today_logged else "🟢" if p.spent_today <= p.prev_avg else "🔴"
        lines.append(f"{today_mark} Hôm nay {money(p.spent_today)} (TB {month_name(p.prev_month)} {money(p.prev_avg)}/ngày)")
    lines.append(f"🔥 {p.streak} ngày · 🏆 kỷ lục {p.best} · ghi {p.logged_days}/{p.elapsed} ngày")
    if p.weeks:
        lines.append("📅 " + " · ".join(f"{m:%d/%m} {money(avg)}/ngày" for m, avg, _ in p.weeks))
    r = p.real
    parts = [f"{label} {money(r[k])}" for k, label in (("duphong", "quỹ dự phòng"), ("dautu", "góp đầu tư"),
                                                       ("tra_no", "trả nợ")) if r[k]]
    lines.append(f"✅ <b>Để dành thật {money(p.real_total)}</b>" + (f" ({' · '.join(parts)})" if parts else ""))
    if p.movable:
        lines.append(f"💡 Phần dư của kế hoạch chia lương tháng này còn {money(p.movable)} chưa chuyển đi "
                     "(chi ít hơn tháng trước chỉ để động viên, không phải tiền có sẵn)")
    return "\n".join(lines), buttons(p, day, invest_fund)


def no_spend_text(r):
    if r.status == "ngoai_pham_vi":
        return "Chỉ đánh dấu được hôm nay hoặc hôm qua"
    if r.status == "da_co_chi":
        return f"{r.when.capitalize()} đã có khoản chi, ngày đó đã được tính rồi"
    return "\n".join([f"✅ Đã ghi {r.when} không tiêu gì · 🔥 {r.progress.streak} ngày"]
                     + milestone_lines(r.milestones, r.progress))


def reminder_view(p, day):
    """(tin nhắc 21h, nút) khi hôm nay chưa ghi gì."""
    goal = (f"giữ chuỗi 🔥 {p.streak} ngày" if p.streak else "bắt đầu chuỗi ngày ghi chép mới") + (
        f" · tháng này chi lặt vặt {compare_phrase(p)} so với {month_name(p.prev_month)}" if compare_phrase(p) else "")
    text = f"📝 Hôm nay chưa ghi khoản chi nào: ghi nốt để {goal}"
    return text, [[("🙅 Hôm nay không tiêu", f"tk:khong:{day.isoformat()}"), ("💚 Tiết kiệm", "tk:xem")]]


def period_text(info):
    """Dòng thêm vào tổng kết tuần/tháng: chi lặt vặt TB của tuần (tuần) và so tháng này với tháng trước."""
    p = info.progress
    head = (f"Tuần này chi lặt vặt TB {money(info.week_avg)}/ngày ({info.week_days}/7 ngày tính được)"
            if info.week_avg is not None else None)
    phrase = compare_phrase(p)
    month = (f"{month_name(p.this_from)} {phrase} so với {month_name(p.prev_month)}" if phrase
             else measuring_text(p) if p.measuring else None)
    return "💚 " + " · ".join(x for x in (head, month, f"🔥 {p.streak} ngày") if x)


def invest_move_note(m, amount):
    """Câu báo sau khi chuyển phần dư vào quỹ chờ đầu tư."""
    return f"Đã chuyển {money(amount)} vào quỹ chờ {m.fund} ({money(m.left)})" + "".join(f" · {x[2:]}" for x in m.notes)

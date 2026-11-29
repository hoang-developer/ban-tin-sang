"""Sổ thu chi: ghi các khoản trong tin nhắn (xếp nhóm bằng từ khóa, cụm đã học, AI), nhớ nhóm người dùng chọn,
xếp lại khoản đang ở Khác, các khoản gần đây."""
from datetime import timedelta

from domain.chitieu import classify
from domain.chitieu import learn as learn_rules
from domain.chitieu import parse
from domain.chitieu.kinds import DAU_TU, INCOME, OTHER
from repositories.chitieu import groups as groups_repo
from repositories.chitieu import ledger as ledger_repo
from services.chitieu import ai_sort


def add(text, now):
    """Ghi mọi khoản trong tin nhắn (mỗi dòng một khoản); trả về các khoản đã ghi."""
    learned = groups_repo.learned()
    cfg = groups_repo.config()
    entries = [e for e in (parse.parse_line(line, now.date(), learned, cfg) for line in text.splitlines()) if e]
    chosen = [(e["ghichu"], e["nhom"]) for e in entries if e.get("_chon") and e["nhom"] != OTHER]
    if chosen:
        learn_all(chosen)
    ai_sort.ask_ai(entries, learned)
    for e in entries:
        e["id"] = ledger_repo.next_id()
        e["gio"] = now.strftime("%H:%M")
        e["luc"] = now.isoformat(timespec="seconds")  # lúc ghi (ngày "ngay" có thể là ngày khác): nút ↩️ Hoàn tác dùng được 24 giờ
        ledger_repo.save(e)
    return entries


def update(reference, changes):
    """Sửa số tiền ("tien") hoặc ngày ("ngay") của một khoản đã ghi (nhóm, ghi chú, mã giữ nguyên; đổi sang tháng khác thì khoản
    chuyển sang sổ tháng đó). Trả (trạng thái, khoản): "ok" | "khong_con" | "dau_tu" | "tra_no" (khoản trả nợ gắn sổ nợ không đổi số
    tiền được: xóa rồi ghi lại để dư nợ tính đúng)."""
    e = find(reference)
    if not e:
        return "khong_con", None
    if e["nhom"] == DAU_TU:
        return "dau_tu", e
    if e.get("no") and "tien" in changes:
        return "tra_no", e
    changed = dict(e)
    if "tien" in changes:
        changed["tien"] = -changes["tien"] if e.get("hoan") else changes["tien"]  # hoàn tiền là khoản số âm
    if "ngay" in changes:
        changed["ngay"] = changes["ngay"]
    if changed["ngay"][:7] != e["ngay"][:7]:
        ledger_repo.remove(e["ngay"][:7], e["id"])
    ledger_repo.save(changed)
    return "ok", changed


def latest(day):
    """Khoản ghi sau cùng (mã lớn nhất) của tháng này và tháng trước, None nếu chưa có khoản nào. Khác recent(): khoản ghi bù
    ngày cũ ("hôm qua phở 50k") vẫn là khoản vừa ghi."""
    prev = (day.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    items = ledger_repo.load(prev) + ledger_repo.load(day.strftime("%Y-%m"))
    return max(items, key=lambda e: e["id"], default=None)


def recent(day, limit):
    """Các khoản mới nhất của tháng này và tháng trước."""
    prev = (day.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    items = ledger_repo.load(prev) + ledger_repo.load(day.strftime("%Y-%m"))
    return sorted(items, key=lambda e: (e["ngay"], e.get("gio", ""), e["id"]), reverse=True)[:limit]


def learn_all(pairs):
    """Nhớ nhóm người dùng chọn cho các ghi chú [(ghi chú, mã)]."""
    pairs = [(learn_rules.learn_key(note), code) for note, code in pairs if note]
    if not pairs:
        return
    groups_repo.save_learned(learn_rules.merge_learned(groups_repo.learned(), pairs))


def learn(note, code):
    learn_all([(note, code)])


def tidy(day):
    """Xếp lại các khoản đang ở Khác (tháng này và tháng trước) theo từ khóa, cụm từ đã học mới nhất.
    Trả về số khoản đã chuyển nhóm."""
    table = classify.rules(groups_repo.learned(), groups_repo.config())
    prev = (day.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    moved = 0
    debt = classify.find_group("trả nợ", groups_repo.config())
    for e in ledger_repo.load(prev) + ledger_repo.load(day.strftime("%Y-%m")):
        # tiền trả nợ, đóng thẻ do AI lỡ xếp vào nhóm khác (nhà cửa...): đưa về nhóm Trả nợ, chưa có thì về Khác
        if e.get("ai") and e["nhom"] not in (OTHER, INCOME, debt) and classify.is_debt_payment(e["ghichu"]):
            e["nhom"] = debt or OTHER
            e.pop("ai", None)
            ledger_repo.save(e)
        if learn_rules.pending(e) and e["ghichu"]:
            code = classify.pick(e["ghichu"], table)
            if code != OTHER:
                e["nhom"] = code
                ledger_repo.save(e)
                moved += 1
    return moved


def find(reference):
    """'2026-11:12' -> khoản đó, None nếu đã xóa."""
    ym, _, rid = reference.partition(":")
    return ledger_repo.find(ym, rid)

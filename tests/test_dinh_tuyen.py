"""Bộ ca định tuyến bằng luật (tests/data/dinh_tuyen.py): ~120 tin đi qua đúng bot.respond khi AI không có, đo phần code quyết (ghi ngay, hỏi lại,
không ghi). Miễn phí, chạy mỗi lần; tin nào bot xử sai ngoài đời thì thêm một ca vào file dữ liệu."""
import unittest

from tests import harness as h
from tests.data.dinh_tuyen import CASES

DAY = (2026, 11, 20)


def kind(reply, entries_before, entries_after):
    """Phân loại cách bot xử một tin theo chữ trả lời và sổ."""
    rules = (("giống tin bot đã gửi", "dan_lai"), ("nghe như một dự định", "du_dinh"), ("câu hỏi giả định", "gia_dinh"),
             ("số rất lớn", "kep"), ("khoản lớn", "lon"), ("là bao nhiêu?", "so"), ("hay khoản chi?", "thu_chi"),
             ("chưa tới", "ngay"), ("chưa trả lời được", "ngoai"), ("AI đang bận", "ai_ban"))
    if entries_after > entries_before:
        return "ghi"
    if reply.startswith("🔎"):
        return "hoi"
    for text, name in rules:  # "chưa trả lời được" đứng trước "AI đang bận" vì câu báo ngoài sổ cũng nhắc AI bận
        if text in reply:
            return name
    if "không tiêu gì" in reply:
        return "ghi"
    return "khac"


class DinhTuyen(unittest.TestCase):
    def test_ca_dinh_tuyen(self):
        wrong = []
        for group, text, want in CASES:
            h.reset()
            h.at(*DAY, 10)
            reply, _ = h.say(text)
            entries = h.month_entries()
            got = kind(reply, 0, len(entries))
            expected = want if isinstance(want, str) else "ghi"
            problem = None
            if got != expected:
                problem = f"loại {got!r}, mong {expected!r}: {reply[:80]!r}"
            elif isinstance(want, tuple):
                amounts = [e["tien"] for e in entries]
                if amounts != want[1]:
                    problem = f"số tiền {amounts}, mong {want[1]}"
                elif len(want) > 2 and entries and entries[0]["nhom"] != want[2]:
                    problem = f"nhóm {entries[0]['nhom']!r}, mong {want[2]!r}"
                elif len(want) > 3 and entries and entries[0]["ngay"][5:] != want[3]:
                    problem = f"ngày {entries[0]['ngay'][5:]}, mong {want[3]}"
            elif want != "ghi" and entries:
                problem = f"đã ghi {len(entries)} khoản dù phải chờ hỏi"
            if problem:
                wrong.append(f"[{group}] {text!r}: {problem}")
        self.maxDiff = None
        self.assertEqual(wrong, [], "\n" + "\n".join(wrong))

    def test_so_ca_va_phu_het_cac_nhom(self):
        self.assertGreaterEqual(len(CASES), 120)
        groups = {g for g, _, _ in CASES}
        self.assertTrue({"chi", "khong_dau", "ngay", "so_mo_ho", "lon", "kep", "du_dinh", "gia_dinh", "dan_lai", "thu", "nhieu_dong",
                         "hoi", "ngoai", "ai_ban"} <= groups)
        texts = [t for _, t, _ in CASES]
        self.assertEqual(len(texts), len(set(texts)), "câu trùng trong bộ ca")


class KhiAIBan(unittest.TestCase):
    """Bot hỏi lại bằng nút khi cần AI mà AI không có: số rất lớn vẫn bấm hai lần, khoản thu có nút riêng."""

    def setUp(self):
        h.reset()
        h.at(*DAY, 10)

    def test_so_rat_lon_khi_ai_ban_bam_hai_lan(self):
        _, buttons = h.say("chuyển 60tr cho mẹ")
        self.assertNotIn("y:chi:1", buttons)
        self.assertNotIn("y:thu:1", buttons)  # khoản lớn: không có đường ghi một chạm
        _, confirm, buttons = h.press(h.button(buttons, "y:kep:"))
        self.assertIn("Chắc chắn ghi 60.000.000đ", confirm)
        self.assertEqual(h.month_entries(), [])
        h.press(h.button(buttons, "y:chi:"))
        self.assertEqual([e["tien"] for e in h.month_entries()], [60_000_000])

    def test_khoan_thu_khi_ai_ban_co_nut_ghi_thu(self):
        _, buttons = h.say("nhận lương 19tr")
        _, done, _ = h.press(h.button(buttons, "y:thu:"))
        self.assertIn("Đã ghi 19.000.000đ", done)
        self.assertEqual([(e["tien"], e["nhom"]) for e in h.month_entries()], [(19_000_000, "thu")])

    def test_hoi_loi_khuyen_khong_bi_tra_bang_so_cai(self):
        for text in ("có nên mua laptop không", "nếu mình mua laptop 20tr thì còn bao nhiêu"):
            reply, _ = h.say(text)
            self.assertNotIn("Không có khoản nào khớp", reply, text)


if __name__ == "__main__":
    unittest.main()

"""Sửa khoản đã ghi (PR 2.5): nút ✏️ thêm sửa số tiền và ngày; "sửa thành 40k" ngay sau khi ghi sửa khoản vừa ghi (15 phút)."""
import unittest
from datetime import date

from tests import harness as h

from domain.chitieu import edit
from repositories.chitieu import ledger as ledger_repo

DAY = date(2026, 11, 20)


class DocCauSua(unittest.TestCase):
    def test_tra_loi_theo_truong(self):
        self.assertEqual(edit.read_change("40k", DAY, "tien"), {"tien": 40_000})
        self.assertEqual(edit.read_change("hôm qua", DAY, "ngay"), {"ngay": "2026-11-19"})
        self.assertEqual(edit.read_change("ngày 18/11", DAY, "ngay"), {"ngay": "2026-11-18"})
        self.assertIsNone(edit.read_change("abc", DAY, "tien"))
        self.assertIsNone(edit.read_change("40k", DAY, "ngay"))  # đang hỏi ngày mà nhắn số tiền
        self.assertIsNone(edit.read_change("27/11/2026", DAY, "ngay"))  # ngày chưa tới

    def test_cau_sua_nhanh(self):
        self.assertEqual(edit.quick_change("sửa thành 40k", DAY), {"tien": 40_000})
        self.assertEqual(edit.quick_change("nhầm, 40k", DAY), {"tien": 40_000})
        self.assertEqual(edit.quick_change("sua thanh 1tr2", DAY), {"tien": 1_200_000})
        self.assertEqual(edit.quick_change("sửa ngày 18/11", DAY), {"ngay": "2026-11-18"})
        self.assertEqual(edit.quick_change("sửa lại hôm qua", DAY), {"ngay": "2026-11-19"})
        self.assertIsNone(edit.quick_change("cà phê 35k", DAY))
        self.assertIsNone(edit.quick_change("sửa thành abc", DAY))
        self.assertIsNone(edit.quick_change("sửa xe 500k", DAY))  # "sửa xe" là khoản chi, không phải câu sửa
        self.assertIsNone(edit.quick_change("sửa nhà 2tr", DAY))


class TrenBot(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def amounts(self):
        return sorted(e["tien"] for e in h.month_entries())

    def test_sua_thanh_sua_khoan_vua_ghi(self):
        h.say("cà phê 35k")
        text, buttons = h.say("sửa thành 40k")
        self.assertIn("✏️ Đã sửa", text)
        self.assertIn("40.000đ", text)
        self.assertEqual(self.amounts(), [40_000])  # không ghi thêm khoản mới
        self.assertTrue(any(b.startswith("xoa:") for b in buttons))

    def test_sua_ngay_khoan_vua_ghi(self):
        h.say("cà phê 35k")
        text, _ = h.say("sửa ngày hôm qua")
        self.assertIn("hôm qua", text)
        self.assertEqual([e["ngay"] for e in h.month_entries()], ["2026-11-19"])

    def test_sua_ngay_sang_thang_khac_chuyen_so(self):
        h.at(2026, 11, 2, 10)
        h.say("cà phê 35k")
        h.say("sửa ngày 30/10")
        self.assertEqual(h.month_entries(), [])
        self.assertEqual([e["ngay"] for e in ledger_repo.load("2026-10")], ["2026-10-30"])

    def test_sau_15_phut_khong_sua_nhanh(self):
        h.say("cà phê 35k")
        h.at(2026, 11, 20, 10, 20)
        text = h.say("sửa thành 40k")[0]
        self.assertIn("Không có khoản nào vừa ghi trong 15 phút", text)
        self.assertEqual(self.amounts(), [35_000])  # và cũng không bị ghi thành khoản chi mới "40k"

    def test_chua_ghi_gi_khong_ghi_cau_sua_thanh_khoan_chi(self):
        text, _ = h.say("sửa thành 40k")
        self.assertIn("Không có khoản nào vừa ghi", text)
        self.assertEqual(h.month_entries(), [])

    def picker(self):
        """Bấm ✏️ trên tin vừa ghi (có bàn phím thật của tin đó): (các nút của khung chọn)."""
        from interface.chitieu import bot
        _, first = h.say("cà phê 35k")
        keyboard = {"inline_keyboard": [[{"text": "x", "callback_data": data} for data in first]]}
        message = {"chat": {"id": h.CHAT}, "text": "x", "reply_markup": keyboard}
        _, action = bot.on_button(h.button(first, "doi:"), message, h.CLOCK["now"])
        return [data for row in h.parts(action[1]())[1:] for data in (row if isinstance(row, list) else [row])] \
            if False else h.parts(action[1]())[1]

    def test_nut_sua_so_tien(self):
        picker = self.picker()
        self.assertTrue(any(b.startswith("sua:") and b.endswith(":tien") for b in picker))
        self.assertTrue(any(b.startswith("sua:") and b.endswith(":ngay") for b in picker))
        _, body, _ = h.press(next(b for b in picker if b.endswith(":tien")))
        self.assertIn("Nhắn số tiền đúng", body)
        text, _ = h.say("45k")
        self.assertIn("✏️ Đã sửa", text)
        self.assertEqual(self.amounts(), [45_000])

    def test_nut_sua_ngay_nhac_lai_khi_khong_doc_duoc(self):
        h.say("cà phê 35k")
        h.press("sua:2026-11:1:ngay")
        text, _ = h.say("không biết")
        self.assertIn("chưa đọc được", text)
        text, _ = h.say("18/11")
        self.assertIn("✏️ Đã sửa", text)
        self.assertEqual([e["ngay"] for e in h.month_entries()], ["2026-11-18"])

    def test_khoan_tra_no_khong_doi_so_tien(self):
        ledger_repo.save({"id": ledger_repo.next_id(), "ngay": "2026-11-20", "gio": "10:00", "nhom": "khac", "tien": 1_000_000,
                          "ghichu": "trả nợ", "no": 1, "luc": "2026-11-20T10:00:00+07:00"})
        text = h.say("sửa thành 2tr")[0]
        self.assertIn("không đổi số tiền được", text)
        self.assertEqual(self.amounts(), [1_000_000])

    def test_hoan_tien_giu_dau_am(self):
        h.say("hoàn tiền áo 50k")
        self.assertEqual(self.amounts(), [-50_000])
        h.say("sửa thành 70k")
        self.assertEqual(self.amounts(), [-70_000])

    def test_khong_sua_dong_dau_tu(self):
        ledger_repo.save({"id": ledger_repo.next_id(), "ngay": "2026-11-20", "gio": "10:00", "nhom": "dau_tu", "tien": 5_000,
                          "ghichu": "lãi/lỗ bán", "luc": "2026-11-20T10:00:00+07:00"})
        text = h.say("sửa thành 9k")[0]
        self.assertIn("không sửa tay được", text)

    def test_sua_xe_khong_bi_hieu_la_cau_sua(self):
        h.say("cà phê 35k")
        text, _ = h.say("sửa xe 500k")
        self.assertNotIn("Đã sửa", text)
        self.assertEqual(self.amounts(), [35_000])  # khoản cà phê vừa ghi không bị đổi thành 500k


if __name__ == "__main__":
    unittest.main()

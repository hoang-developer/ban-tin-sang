"""Hoàn tác (PR 2.4): nút ↩️ Hoàn tác dưới tin "Đã ghi" xóa đúng khoản đó theo mã (kể cả khi đã ghi khoản khác sau), dùng được
24 giờ; /xoa xóa khoản ghi sau cùng (kể cả ghi bù ngày cũ) và có nút ghi lại."""
import unittest
from datetime import timedelta

from tests import harness as h

from interface.chitieu import commands
from repositories.chitieu import ledger as ledger_repo


class HoanTac(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def amounts(self):
        return sorted(e["tien"] for e in h.month_entries())

    def test_nut_ten_hoan_tac_va_ghi_gio_ghi(self):
        text, buttons = h.say("cà phê 35k")
        self.assertTrue(any(b.startswith("xoa:") for b in buttons))
        e = h.month_entries()[0]
        self.assertEqual(e["luc"], "2026-11-20T10:00:00+07:00")

    def test_hoan_tac_dung_khoan_du_da_ghi_khoan_khac_sau(self):
        _, first = h.say("cà phê 35k")
        h.say("phở 50k")
        h.say("xăng 80k")
        toast, body, buttons = h.press(h.button(first, "xoa:"))
        self.assertEqual(toast, "Đã xóa")
        self.assertIn("↩️ Đã hoàn tác", body)
        self.assertEqual(self.amounts(), [50_000, 80_000])  # đúng khoản cà phê, không phải khoản cuối
        self.assertTrue(any(b.startswith("y:kp:") for b in buttons))

    def test_ghi_lai_sau_khi_hoan_tac_nham(self):
        _, first = h.say("cà phê 35k")
        _, _, buttons = h.press(h.button(first, "xoa:"))
        self.assertEqual(h.month_entries(), [])
        _, body, again = h.press(h.button(buttons, "y:kp:"))
        self.assertIn("Đã ghi 35.000đ", body)
        self.assertEqual(self.amounts(), [35_000])
        self.assertTrue(any(b.startswith("xoa:") for b in again))
        toast, _, _ = h.press(h.button(buttons, "y:kp:"))  # bấm lần hai: thẻ đã dùng
        self.assertIn("đã xử lý", toast)
        self.assertEqual(self.amounts(), [35_000])

    def test_qua_24_gio_khong_hoan_tac(self):
        _, buttons = h.say("cà phê 35k")
        h.at(2026, 11, 21, 10, 5)
        toast, _, _ = h.press(h.button(buttons, "xoa:"))
        self.assertIn("Quá 24 giờ", toast)
        self.assertEqual(self.amounts(), [35_000])  # vẫn xóa tay được ở /lichsu
        _, rows = h.say("/lichsu")
        h.press(h.button(rows, "xls:"))
        self.assertEqual(h.month_entries(), [])

    def test_khoan_cu_chua_co_gio_ghi_van_hoan_tac_duoc(self):
        ledger_repo.save({"id": ledger_repo.next_id(), "ngay": "2026-11-19", "gio": "09:00", "nhom": "an", "tien": 20_000, "ghichu": "cũ"})
        self.assertFalse(commands.undo_expired("2026-11:1", h.CLOCK["now"]))

    def test_nhieu_khoan_hoan_tac_tung_khoan(self):
        _, buttons = h.say("cà phê 35k\nphở 50k")
        h.press(h.button(buttons, "xoa:"))
        self.assertEqual(self.amounts(), [50_000])

    def test_xoa_lay_khoan_ghi_sau_cung_ke_ca_ghi_bu_ngay_cu(self):
        h.say("cà phê 35k")
        h.say("hôm qua phở 50k")  # ngày cũ hơn nhưng ghi sau cùng
        text, buttons = h.say("/xoa")
        self.assertIn("phở", text)
        self.assertEqual(self.amounts(), [35_000])
        h.press(h.button(buttons, "y:kp:"))
        self.assertEqual(self.amounts(), [35_000, 50_000])

    def test_khoan_tra_no_xoa_khong_co_nut_ghi_lai(self):
        self.assertIsNone(commands.restore_button({"no": 3, "id": 1, "ngay": "2026-11-20", "tien": 1}))


if __name__ == "__main__":
    unittest.main()

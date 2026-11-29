"""Chiều tiền (PR 2.3): câu nghe như tiền về không ghi thẳng thành chi, hỏi "đây là khoản thu?"; "tăng lương" là thông tin."""
import unittest

from tests import harness as h

from domain.chitieu import direction
from domain.luong.salary import Salary
from repositories.luong import salary as salary_repo


class Luat(unittest.TestCase):
    def test_nghe_nhu_tien_ve(self):
        for line in ("mẹ cho 500k", "me cho 500k", "ba cho 1tr", "chị cho em 200k", "được cho 1tr", "được tặng 300k",
                     "bán đồ cũ 2tr", "thanh lý laptop 5tr", "tiền lãi 300k", "nhận lãi 120k", "lì xì 200k", "khách trả 1tr"):
            self.assertTrue(direction.looks_incoming(line), line)

    def test_chieu_chi_khong_bi_nham(self):
        for line in ("cho mẹ 500k", "trả lãi 200k", "đóng lãi 300k", "cho con 200k", "cà phê 35k", "mua đồ cũ 100k",
                     "bán 500 FPT giá 120", "chi cho con 200k", "tra lai 200k"):
            self.assertFalse(direction.looks_incoming(line), line)

    def test_tang_luong(self):
        for line in ("tôi vừa được tăng lương lên 25tr", "tang luong len 25tr", "nâng lương 30tr", "điều chỉnh lương 28tr"):
            self.assertTrue(direction.salary_raise(line), line)
        self.assertFalse(direction.salary_raise("lương 25tr"))
        self.assertFalse(direction.salary_raise("nhận lương tháng 11 19tr"))


class TrenBot(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def test_me_cho_hoi_chieu_roi_ghi_thu(self):
        text, buttons = h.say("mẹ cho 500k")
        self.assertIn("là khoản thu", text)
        self.assertEqual(h.month_entries(), [])
        _, text, _ = h.press(h.button(buttons, "y:thu:"))
        self.assertIn("Đã ghi 500.000đ", text)
        self.assertEqual([(e["tien"], e["nhom"]) for e in h.month_entries()], [(500_000, "thu")])

    def test_van_co_the_ghi_la_chi(self):
        _, buttons = h.say("mẹ cho 500k")
        h.press(h.button(buttons, "y:chi:"))
        self.assertEqual([(e["tien"], e["nhom"] != "thu") for e in h.month_entries()], [(500_000, True)])

    def test_khong_ghi(self):
        _, buttons = h.say("bán đồ cũ 2tr")
        h.press(h.button(buttons, "y:huy:"))
        self.assertEqual(h.month_entries(), [])

    def test_co_dau_cong_hoac_nhom_thu_ghi_thang(self):
        for line in ("+ mẹ cho 500k", "lương 20tr", "được cho 1tr"):  # "được cho" đã là từ khóa Thu nhập
            self.assertIn("Đã ghi", h.say(line)[0], line)
        self.assertEqual(sorted(e["nhom"] for e in h.month_entries()), ["thu", "thu", "thu"])

    def test_cho_me_van_la_chi(self):
        text, _ = h.say("cho mẹ 500k")
        self.assertIn("Đã ghi 500.000đ", text)
        self.assertNotEqual(h.month_entries()[0]["nhom"], "thu")

    def test_tang_luong_cap_nhat_luong_du_kien(self):
        salary_repo.save(Salary(10, 20_000_000))
        text, buttons = h.say("tôi vừa được tăng lương lên 25tr")
        self.assertIn("25.000.000đ", text)
        self.assertEqual(h.month_entries(), [])
        _, text, _ = h.press(h.button(buttons, "y:luong:"))
        self.assertIn("cập nhật thành 25.000.000đ", text)
        self.assertEqual(salary_repo.load(), Salary(10, 25_000_000))

    def test_tang_luong_chua_co_ngay_thi_huong_dan(self):
        _, buttons = h.say("tôi vừa được tăng lương lên 25tr")
        _, text, _ = h.press(h.button(buttons, "y:luong:"))
        self.assertIn("/luong", text)
        self.assertIsNone(salary_repo.load())

    def test_nhieu_dong_khong_hoi(self):
        text, _ = h.say("cà phê 35k\nmẹ cho 500k")
        self.assertIn("Đã ghi 2 khoản", text)  # tin nhiều dòng: giữ cách ghi cũ


if __name__ == "__main__":
    unittest.main()

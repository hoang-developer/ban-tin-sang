"""Trả lời ngắn với thẻ (PR 2.6): "ok", "đúng", "nhầm", "thôi", "hủy" gõ chữ như bấm nút của thẻ gần nhất còn hạn."""
import unittest

from tests import harness as h


class TraLoiNgan(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def amounts(self):
        return sorted(e["tien"] for e in h.month_entries())

    def test_ok_ghi_khoan_lon(self):
        h.say("tiền nhà 3tr")  # chi lớn: thẻ "Kiểm tra lại trước khi ghi"
        self.assertEqual(h.month_entries(), [])
        text, _ = h.say("ok")
        self.assertIn("Đã ghi 3.000.000đ", text)
        self.assertEqual(self.amounts(), [3_000_000])

    def test_cac_cach_noi_dong_y(self):
        for word in ("ok", "Đúng", "đúng rồi", "ghi đi", "OKE", "dung roi", "ok."):
            h.reset()
            h.at(2026, 11, 20, 10)
            h.say("tiền nhà 3tr")
            h.say(word)
            self.assertEqual(self.amounts(), [3_000_000], word)

    def test_thoi_huy_bo_the(self):
        for word in ("thôi", "hủy", "nhầm", "không", "Thoi", "bỏ"):
            h.reset()
            h.at(2026, 11, 20, 10)
            h.say("tiền nhà 3tr")
            text, _ = h.say(word)
            self.assertIn("Đã bỏ", text, word)
            self.assertEqual(h.month_entries(), [], word)

    def test_the_da_xu_ly_thi_ok_khong_lam_gi_them(self):
        h.say("tiền nhà 3tr")
        h.say("ok")
        text, _ = h.say("ok")  # không còn thẻ nào chờ: như tin thường
        self.assertNotIn("Đã ghi", text)
        self.assertEqual(self.amounts(), [3_000_000])

    def test_khong_co_the_thi_giu_cach_cu(self):
        text, _ = h.say("ok")
        self.assertNotIn("Đã ghi", text)  # như tin thường (không có số tiền: AI hiểu hoặc báo chưa đọc được)
        self.assertEqual(h.month_entries(), [])

    def test_the_het_han_30_phut_khong_ap(self):
        h.say("tiền nhà 3tr")
        h.at(2026, 11, 20, 10, 40)
        text, _ = h.say("ok")
        self.assertNotIn("Đã ghi", text)
        self.assertEqual(h.month_entries(), [])

    def test_the_can_chon_thi_bao_bam_nut(self):
        h.say("mẹ cho 500k")  # thu hay chi: không đoán
        text, _ = h.say("ok")
        self.assertIn("cần chọn một nút", text)
        self.assertEqual(h.month_entries(), [])
        text, _ = h.say("thôi")  # nhưng hủy thì được
        self.assertIn("Đã bỏ", text)

    def test_so_mo_ho_phai_chon_nut(self):
        h.say("mua laptop 35")
        text, _ = h.say("đúng")
        self.assertIn("cần chọn một nút", text)
        self.assertEqual(h.month_entries(), [])

    def test_so_rat_lon_ok_hai_lan(self):
        h.say("tiền nhà 50tr")
        text, _ = h.say("ok")
        self.assertIn("Chắc chắn ghi", text)
        self.assertEqual(h.month_entries(), [])
        text, _ = h.say("ok")
        self.assertIn("Đã ghi 50.000.000đ", text)

    def test_tang_luong_ok_cap_nhat(self):
        from domain.luong.salary import Salary
        from repositories.luong import salary as salary_repo
        salary_repo.save(Salary(10, 20_000_000))
        h.say("tôi vừa được tăng lương lên 25tr")
        text, _ = h.say("ok")
        self.assertIn("25.000.000đ", text)
        self.assertEqual(salary_repo.load().amount, 25_000_000)

    def test_ghi_lai_sau_xoa(self):
        h.say("cà phê 35k")
        h.say("/xoa")
        self.assertEqual(h.month_entries(), [])
        h.say("ok")  # thẻ gần nhất là thẻ "Ghi lại"
        self.assertEqual(self.amounts(), [35_000])


if __name__ == "__main__":
    unittest.main()

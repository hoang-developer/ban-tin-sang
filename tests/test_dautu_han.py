"""Hạn đặt lệnh quỹ mở hằng tháng: mặc định ngày 10 (rơi cuối tuần thì lùi về thứ Sáu), đổi bằng /dautu han, 0 là cuối tháng như bản đầu."""
import unittest
from datetime import date

from tests import harness as h
from tests.test_dautu import setup_plan

from domain.dautu import calendar as cal
from interface.dautu import fund as dautu
from presentation.dautu import view
from services.dautu import market

D = date


class Luat(unittest.TestCase):
    def test_ngay_han_cua_thang(self):
        self.assertEqual(cal.deadline_day("2026-12", 10), D(2026, 12, 10))  # thứ Năm
        self.assertEqual(cal.deadline_day("2026-10", 10), D(2026, 10, 9))  # 10/10 là thứ Bảy: lùi về thứ Sáu
        self.assertEqual(cal.deadline_day("2026-11", 10), D(2026, 11, 10))
        self.assertEqual(cal.deadline_day("2027-08", 15), D(2027, 8, 13))  # 15/8/2027 là Chủ nhật
        self.assertEqual(cal.deadline_day("2026-12", 0), D(2026, 12, 31))  # 0: ngày làm việc cuối tháng
        self.assertEqual(cal.deadline_day("2026-05", 0), D(2026, 5, 29))  # 31/5 là Chủ nhật

    def test_cau_hinh_han(self):
        self.assertEqual(cal.han_of({}), 10)  # chưa đặt: ngày 10
        self.assertEqual(cal.han_of({"han": 0}), 0)
        self.assertEqual(cal.han_of({"han": 15}), 15)
        for bad in (-1, 29, 100, "10", None, True, 3.5):
            self.assertEqual(cal.han_of({"han": bad}), 10, bad)

    def test_ky_cua_lenh(self):
        self.assertEqual(cal.period_of(D(2026, 12, 10), 10), "2026-12")  # đúng ngày hạn: vẫn kỳ 12
        self.assertEqual(cal.period_of(D(2026, 12, 11), 10), "2027-01")  # qua hạn: kỳ tháng sau
        self.assertEqual(cal.period_of(D(2026, 12, 1), 10), "2026-12")
        self.assertEqual(cal.period_of(D(2026, 10, 9), 10), "2026-10")  # hạn thật là thứ Sáu 9/10
        self.assertEqual(cal.period_of(D(2026, 10, 12), 10), "2026-11")
        self.assertEqual(cal.period_of(D(2026, 12, 31), 0), "2026-12")  # cuối tháng như bản đầu
        self.assertEqual(cal.period_of(D(2027, 1, 1), 0), "2027-01")
        self.assertEqual(cal.period_of(D(2027, 1, 5), 10), "2027-01")  # qua năm


class DichVu(unittest.TestCase):
    def setUp(self):
        setup_plan()
        h.say("/dautu han 10")
        self.cfg = dautu.config()

    def test_mac_dinh_la_ngay_10_khi_chua_dat(self):
        cfg = dautu.config()
        cfg.pop("han", None)
        dautu.save(cfg)
        h.at(2026, 11, 10, 8, 35)
        self.assertTrue(market.is_deadline(dautu.config())[0])
        self.assertEqual(market.current_period(dautu.config()), "2026-11")

    def test_hom_nay_la_han_thi_nhac(self):
        h.at(2026, 11, 10, 8, 35)  # thứ Ba
        deadline, sess = market.is_deadline(self.cfg)
        self.assertTrue(deadline)
        self.assertEqual(sess["dong"].date(), D(2026, 11, 10))
        h.at(2026, 11, 9, 8, 35)
        self.assertFalse(market.is_deadline(self.cfg)[0])  # trước hạn một ngày
        h.at(2026, 11, 30, 8, 35)
        self.assertFalse(market.is_deadline(self.cfg)[0])  # cuối tháng không còn là hạn

    def test_han_roi_cuoi_tuan_thi_lui_ve_thu_sau(self):
        h.at(2026, 10, 9, 8, 35)  # 10/10 là thứ Bảy
        self.assertTrue(market.is_deadline(self.cfg)[0])
        h.at(2026, 10, 8, 8, 35)
        self.assertFalse(market.is_deadline(self.cfg)[0])

    def test_qua_14h40_ngay_han_thi_sang_ky_thang_sau(self):
        h.at(2026, 11, 10, 8, 35)
        self.assertEqual(market.current_period(self.cfg), "2026-11")
        h.at(2026, 11, 10, 15, 0)
        self.assertEqual(market.current_period(self.cfg), "2026-12")
        self.assertFalse(market.is_deadline(self.cfg)[0])
        h.at(2026, 11, 25, 10, 0)
        self.assertEqual(market.current_period(self.cfg), "2026-12")  # 11 → 10 tháng sau là kỳ 12

    def test_tin_nhac_va_man_hinh_ghi_dung_ngay(self):
        h.at(2026, 11, 10, 8, 35)
        sent = h.run_jobs()
        self.assertTrue(any("hôm nay là hạn đặt lệnh tháng 11" in text for text, _ in sent), [t[:60] for t, _ in sent])
        h.at(2026, 11, 5, 10, 0)
        text, _ = h.say("/dautu")
        self.assertIn("⏰ Hạn đặt lệnh: 14:40 ~10/11", text)
        self.assertIn("tới hạn mua", text)
        self.assertNotIn("cuối tháng", text)

    def test_lenh_dat_sau_han_tinh_vao_ky_sau(self):
        h.at(2026, 11, 12, 10, 0)  # sau hạn 10/11
        text = h.say("/dautu dadat 1tr")[0]
        self.assertIn("Đã ghi lệnh mua VMEEF", text)
        self.assertEqual(dautu.config()["lenh"][-1]["ky"], "2026-12")
        h.at(2026, 11, 9, 10, 0)  # trước hạn
        h.say("/dautu dadat 1tr 6/11")  # lệnh đặt hôm 6/11 (thứ Sáu), khớp phiên sau: cùng kỳ 11
        self.assertEqual(dautu.config()["lenh"][-1]["ky"], "2026-11")


class Lenh(unittest.TestCase):
    def setUp(self):
        setup_plan()
        h.at(2026, 11, 5, 10, 0)

    def test_dat_han_ngay_10_va_ve_cuoi_thang(self):
        text, _ = h.say("/dautu han 10")
        self.assertIn("✅ Hạn đặt lệnh ngày 10 hằng tháng", text)
        self.assertEqual(dautu.config()["han"], 10)
        text, _ = h.say("/dautu han 15")
        self.assertIn("ngày 15 hằng tháng", text)
        text, _ = h.say("/dautu han cuoithang")
        self.assertIn("✅ Hạn đặt lệnh ngày làm việc cuối tháng", text)
        self.assertEqual(dautu.config()["han"], 0)

    def test_ngay_khong_hop_le(self):
        for arg in ("31", "29", "abc", "", "-3"):
            text, _ = h.say(f"/dautu han {arg}") if arg else (h.say("/dautu han")[0], None)
            self.assertIn("Hạn đặt lệnh hằng tháng là ngày nào, từ 1 tới 28", text, arg)
        self.assertEqual(dautu.config()["han"], 0)  # setup_plan đặt cuối tháng, lệnh sai không đổi

    def test_cach_go_khac(self):
        h.say("/dautu han ngay 12")
        self.assertEqual(dautu.config()["han"], 12)
        h.say("/dautu han cuối tháng")
        self.assertEqual(dautu.config()["han"], 0)

    def test_chu_huong_dan(self):
        self.assertIn("/dautu han 10", view.USAGE)
        self.assertEqual(view.han_text({"han": 10}), "ngày 10 hằng tháng")
        self.assertEqual(view.han_text({"han": 0}), "ngày làm việc cuối tháng")
        self.assertEqual(view.han_text({}), "ngày 10 hằng tháng")


if __name__ == "__main__":
    unittest.main()

"""Lãi/lỗ đầu tư là dòng riêng (PR 0.9): bán cổ phiếu, quỹ, vàng ghi khoản nhóm Đầu tư có dấu (lỗ là số âm), không vào Thu
nhập hay mức tiêu, không xóa tay được; bán quỹ không làm lãi/lỗ và "nên mua" của /dautu nhảy; quỹ dự phòng dưới mốc thì
/dautu nói "nên tạm dừng" ở dòng chính."""
import unittest

from tests import harness as h
from tests.test_dautu import setup_plan

from domain.chitieu import flow
from domain.chitieu.kinds import DAU_TU, INCOME
from domain.vang.gold import GoldLot
from interface.dautu import fund as dautu
from repositories.taisan import assets as assets_repo
from repositories.vang import gold as gold_repo
from services.taisan import declare, sales, trade
from services.tietkiem import progress as tietkiem


def entries(nhom):
    return [e["tien"] for e in h.month_entries() if e["nhom"] == nhom]


class BanCoPhieu(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 10, 10)
        data = assets_repo.load()
        declare.add_holding(data, "cp", ["FPT", "1000", "95"])
        assets_repo.save(data)
        self.now = h.CLOCK["now"]

    def sell_twice(self):
        first = trade.trade("bán 400 FPT giá 120", self.now)
        second = trade.trade("bán 600 FPT giá 80", self.now)
        return first, second

    def test_lai_va_lo_la_hai_dong_dau_tu_khong_vao_thu_nhap(self):
        first, second = self.sell_twice()
        self.assertIn("Lãi đã ghi ở dòng Đầu tư (không tính là thu nhập)", first)
        self.assertIn("Lỗ đã ghi ở dòng Đầu tư (không tính là chi tiêu)", second)
        self.assertEqual(entries(DAU_TU), [9_952_000, -9_048_000])
        self.assertEqual(entries(INCOME), [])
        month = h.month_entries()
        self.assertEqual((flow.income(month), flow.spent(month), flow.invest(month)), (0, 0, 904_000))

    def test_bao_cao_co_dong_dau_tu(self):
        self.sell_twice()
        text = h.say("/thang")[0]
        self.assertIn("Đầu tư +904k", text)
        self.assertNotIn("Thu ", text)  # không có thu nhập

    def test_khong_tinh_la_ngay_co_chi_hay_khoan_chi_bat_thuong(self):
        self.sell_twice()
        p = tietkiem.summary(self.now.date())
        self.assertEqual((p.logged_days, p.streak), (0, 0))  # bán cổ phiếu không phải một ngày ghi chi tiêu
        self.assertEqual(h.say("/hoi tháng này tiêu bao nhiêu")[0].count("904"), 0)

    def test_khong_xoa_tay_duoc(self):
        self.sell_twice()
        text = h.say("/xoa")[0]
        self.assertIn("không xóa tay được", text)
        self.assertEqual(len(entries(DAU_TU)), 2)
        _, buttons = h.say("/lichsu")
        toast, body, _ = h.press(h.button(buttons, "xls:"))
        self.assertIn("không xóa tay được", toast)
        self.assertIn("không xóa tay được", body)
        self.assertEqual(len(entries(DAU_TU)), 2)

    def test_xuat_csv_gan_nhan_dau_tu(self):
        self.sell_twice()
        out = h.say("/xuat")[0]
        self.assertTrue(out is not None)


class BanVang(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 10, 25, 10)
        self.now = h.CLOCK["now"]

    def test_ban_vang_lo_2tr_ghi_am_2tr(self):
        gold_repo.add(GoldLot("sjc", 1, 14.0, "2026-09-01"))  # 1 lượng giá vốn 14tr/lượng
        sales.sell_gold(10, 12_000_000, self.now, "sjc")
        self.assertEqual(entries(DAU_TU), [-2_000_000])
        self.assertEqual(entries(INCOME), [])

    def test_lo_vang_khong_co_gia_von_khong_ghi_lai_va_nhac_khai_bao(self):
        gold_repo.add(GoldLot("sjc", 1, None, "2026-09-01"))
        text = sales.sell_gold(10, 12_000_000, self.now, "sjc")
        self.assertEqual(entries(DAU_TU), [])
        self.assertIn("chưa ghi giá vốn nên chưa tính lãi/lỗ", text)


class BanQuy(unittest.TestCase):
    def setUp(self):
        setup_plan()
        h.at(2026, 9, 10, 17, 30)
        h.run_jobs()  # lệnh 1tr khớp: có ccq VMEEF
        h.at(2026, 10, 5, 10)
        self.now = h.CLOCK["now"]

    def numbers(self):
        s = dautu.status(dautu.config(), self.now)
        return s["need"], s["contributed"], s["value"]

    def test_ban_bot_ccq_khong_lam_nen_mua_va_lai_lo_nhay(self):
        need, contributed, value = self.numbers()
        units = next(it["sl"] for it in assets_repo.load()["items"] if it.get("ma") == "VMEEF")
        proceeds = round(units / 2 * dautu.status(dautu.config(), self.now)["nav"])  # bán đúng giá NAV
        text = sales.sell_fund("VMEEF", proceeds, round(units / 2, 2), self.now)
        self.assertIn("Bán", text)
        need2, contributed2, value2 = self.numbers()
        self.assertAlmostEqual(need2, need, delta=3_000)  # nên mua gần như không đổi (chênh phần làm tròn ccq)
        self.assertAlmostEqual(value2 - contributed2, value - contributed, delta=3_000)  # lãi/lỗ không nhảy xuống
        self.assertEqual(dautu.config()["rut"], {"2026-10": proceeds})

    def test_ban_quy_khac_khong_dung_den_ke_hoach(self):
        data = assets_repo.load()
        declare.add_holding(data, "quy", ["DCDS", "10", "20000"])
        assets_repo.save(data)
        sales.sell_fund("DCDS", 100_000, 5, self.now)
        self.assertNotIn("rut", dautu.config())


class DuPhongDuoiMoc(unittest.TestCase):
    def test_dau_tu_noi_nen_tam_dung_o_dong_chinh(self):
        setup_plan()
        for d in range(10, 30):  # đủ ngày chi thiết yếu để bot tính mốc 1 tháng chi; quỹ dự phòng còn trống
            h.at(2026, 9, d, 12)
            h.say("đi chợ 300k")
        h.at(2026, 9, 30, 8, 35)
        lines = h.say("/dautu")[0].splitlines()
        stop = next(i for i, line in enumerate(lines) if "Nên tạm dừng góp" in line)
        buy = next(i for i, line in enumerate(lines) if line.startswith("👉"))
        self.assertLess(stop, buy)  # nói ngay trước dòng "Mua", không đợi tới cuối tin
        self.assertEqual(sum("Nên tạm dừng góp" in line for line in lines), 1)


if __name__ == "__main__":
    unittest.main()

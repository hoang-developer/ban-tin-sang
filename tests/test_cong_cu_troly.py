"""Công cụ chỉ đọc của planner (PR 3.3): danh sách trắng, dữ liệu có cấu trúc, mã thay tên, câu mẫu đúng số, thiếu dữ liệu thì nói thiếu."""
import json
import unittest
from datetime import date

from tests import harness as h
from tests.test_dongtien import set_main

from domain.luong.salary import Salary
from presentation.troly import tools_view as view
from repositories.luong import salary as salary_repo
from services.no import debt as debt_service
from services.troly import tools

DAY = date(2026, 11, 20)


class DanhSachTrang(unittest.TestCase):
    def test_tham_so(self):
        spec = tools.TOOLS["chi_theo_nhom"]["tham_so"]
        self.assertEqual(tools.check_params(spec, {"nhom": " ăn uống ", "ky": "thang_truoc", "la": 1}), {"nhom": "ăn uống", "ky": "thang_truoc"})
        self.assertEqual(tools.check_params(spec, {"nhom": "ăn", "ky": "2026-10"})["ky"], "2026-10")
        self.assertEqual(tools.check_params(spec, {"nhom": "ăn", "ky": "hôm kia nhé"})["ky"], "thang")  # kỳ lạ: mặc định
        self.assertIsNone(tools.check_params(spec, {"ky": "thang"}))  # thiếu nhóm
        self.assertIsNone(tools.check_params(spec, {"nhom": "x" * 31}))  # nhóm dài như câu tự do
        self.assertEqual(tools.check_params({}, {"ky": "thang", "x": 1}), {})  # công cụ không tham số: bỏ hết

    def test_ky(self):
        self.assertEqual(tools.parse_period("thang", DAY)[0], date(2026, 11, 1))
        self.assertEqual(tools.parse_period("thang_truoc", DAY)[:2], (date(2026, 10, 1), date(2026, 10, 31)))
        self.assertEqual(tools.parse_period("2026-09", DAY)[:2], (date(2026, 9, 1), date(2026, 9, 30)))
        self.assertIsNone(tools.parse_period("2027-01", DAY))  # tương lai
        self.assertIsNone(tools.parse_period("2026-13", DAY))
        self.assertEqual(tools.parse_period(None, DAY)[0], date(2026, 11, 1))

    def test_ten_la_va_loi_cong_cu(self):
        self.assertIsNone(tools.run("xoa_het", {}, DAY))
        original = tools.TOOLS["no"]["ham"]
        self.addCleanup(tools.TOOLS["no"].__setitem__, "ham", original)
        tools.TOOLS["no"]["ham"] = lambda day: (_ for _ in ()).throw(RuntimeError("hỏng"))
        self.assertIsNone(tools.run("no", {}, DAY))

    def test_danh_muc_tinh_khong_co_du_lieu_ca_nhan(self):
        text = tools.catalog()
        self.assertEqual(len(text.splitlines()), len(tools.TOOLS))
        self.assertIn("chi_theo_ky(ky:", text)

    def test_ke_hoach_toi_da_3_cong_cu_bo_trung_va_ten_la(self):
        plan = [{"ten": "no"}, {"ten": "no"}, {"ten": "la"}, "x", {"ten": "tai_san"}, {"ten": "quy_du_phong"}, {"ten": "dau_tu_quy"}]
        self.assertEqual([r["ten"] for r in tools.run_plan(plan, DAY)], ["no", "tai_san", "quy_du_phong"])


class DuLieu(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)
        self.day = h.CLOCK["now"].date()

    def test_thieu_du_lieu_noi_thieu(self):
        for name in ("tai_san", "no", "quy_du_phong", "moi_ngay_duoc_tieu", "ke_hoach_chia_luong", "tien_do_ngan_sach", "dau_tu_quy",
                     "chi_theo_ky"):
            got = tools.run(name, {}, self.day)
            self.assertIn("thieu", got, name)
            self.assertNotIn("so_lieu", got)
            self.assertTrue(view.template(got).startswith("Chưa có số liệu"), name)

    def test_chi_theo_ky_va_nhom(self):
        h.say("cà phê 35k")
        h.say("phở 50k")
        h.say("xăng 80k")
        r = tools.run("chi_theo_ky", {"ky": "thang"}, self.day)
        self.assertEqual((r["so_lieu"]["chi"], r["so_lieu"]["so_khoan"], r["so_lieu"]["so_ngay_co_ghi"]), (165_000, 3, 1))
        g = tools.run("chi_theo_nhom", {"nhom": "ăn uống"}, self.day)
        self.assertEqual((g["nhom"], g["so_lieu"]["chi"], g["so_lieu"]["ty_le_tren_tong_chi"]), ("Ăn uống", 85_000, 52))
        self.assertIn("thieu", tools.run("chi_theo_nhom", {"nhom": "không có nhóm này"}, self.day))
        text = view.template(r)
        self.assertIn("Chi 165k (3 khoản", text)
        self.assertIn("mới ghi 1/20 ngày", text)  # nói rõ khi thiếu ngày ghi

    def test_tong_chi_khong_tinh_tra_no_va_dau_tu(self):
        from domain.chitieu.kinds import DAU_TU
        from repositories.chitieu import ledger as ledger_repo
        h.say("cà phê 35k")
        ledger_repo.save({"id": ledger_repo.next_id(), "ngay": "2026-11-20", "gio": "10:00", "nhom": DAU_TU, "tien": -120_000,
                          "ghichu": "lãi/lỗ bán", "khong_tk": True})
        r = tools.run("chi_theo_ky", {"ky": "thang"}, self.day)
        self.assertEqual((r["so_lieu"]["chi"], r["so_lieu"]["lai_lo_dau_tu"]), (35_000, -120_000))
        self.assertIn("lỗ đầu tư 120k", view.template(r))

    def test_no_dung_ma_thay_ten(self):
        debt_service.declare("chú Tư 10tr, trả 2tr/tháng, không lãi, tháng này chưa trả", self.day)
        r = tools.run("no", {}, self.day)
        self.assertEqual(r["nhan"], {"N1": "chú Tư"})
        self.assertNotIn("chú Tư", json.dumps(r["so_lieu"], ensure_ascii=False))  # phần gửi AI không có tên
        self.assertEqual((r["so_lieu"]["tong_con"], r["so_lieu"]["khoan_no"][0]["moi_thang"]), (10_000_000, 2_000_000))
        self.assertIn("chú Tư còn 10tr, trả 2tr/tháng", view.template(r))  # câu mẫu hiển thị cho người dùng: tên thật

    def test_tai_san_ke_hoach_va_moi_ngay(self):
        set_main(30_000_000)
        salary_repo.save(Salary(5, 19_000_000))
        h.say("cà phê 35k")
        ts = tools.run("tai_san", {}, self.day)
        self.assertEqual(ts["so_lieu"]["tong_tai_san"], ts["so_lieu"]["theo_loai"]["tien"])
        self.assertIn("Tài sản ròng", view.template(ts))
        plan = tools.run("ke_hoach_chia_luong", {}, self.day)
        self.assertEqual(plan["so_lieu"]["thu"], 19_000_000)
        self.assertIn("Chia lương kỳ này: thu 19tr", view.template(plan))
        per_day = tools.run("moi_ngay_duoc_tieu", {}, self.day)
        self.assertGreater(per_day["so_lieu"]["moi_ngay"], 0)
        self.assertIn("Mỗi ngày được tiêu", view.template(per_day))

    def test_ngan_sach(self):
        h.say("/ngansach ăn uống 1tr")
        h.say("phở 500k")
        r = tools.run("tien_do_ngan_sach", {}, self.day)
        self.assertEqual(r["so_lieu"]["ngan_sach"], [{"nhom": "Ăn uống", "da_chi": 500_000, "han_muc": 1_000_000, "phan_tram": 50}])
        self.assertEqual(view.template(r), "Ngân sách: Ăn uống 500k/1tr (50%).")

    def test_so_lieu_la_so_nguyen_va_chi_doc(self):
        h.say("cà phê 35k")
        before = dict(h.STORE)
        for name in tools.TOOLS:
            tools.run(name, {"nhom": "ăn uống"}, self.day)
        self.assertEqual({k: v for k, v in h.STORE.items() if not k.startswith(("chitieu:giaCache", "chitieu:gia:"))},
                         {k: v for k, v in before.items() if not k.startswith(("chitieu:giaCache", "chitieu:gia:"))})


if __name__ == "__main__":
    unittest.main()

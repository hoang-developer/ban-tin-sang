"""Tiết kiệm từ khi dùng bot: luật thuần của domain, mốc thành tích, và service qua kho giả."""
import unittest
from datetime import date, timedelta

from tests import harness as h

from domain.tietkiem.progress import (MIN_PREV_DAYS, Milestones, build_progress, collect_days, is_debt, month_win,
                                      reached_streak_marks, streaks, week_part, with_defaults)
from presentation.tietkiem import progress as pview
from repositories import keys
from repositories.tietkiem import progress as progress_repo
from services.tietkiem import progress as service

D = date


def entry(day, tien, nhom="an", **extra):
    return {"id": 1, "ngay": day, "nhom": nhom, "tien": tien, "ghichu": "x", **extra}


class Domain(unittest.TestCase):
    def test_cau_hinh_mac_dinh_va_gia_tri_da_luu_de_len(self):
        cfg = with_defaults(None)
        self.assertEqual((cfg["bat_dau"], cfg["nhac"], cfg["khong_tieu"]), (None, True, []))  # không còn mốc/ngày của riêng ai
        self.assertEqual(with_defaults({"nhac": False})["nhac"], False)

    def test_moc_cu_bi_bo_ngay_bat_dau_da_luu_van_giu(self):
        cfg = with_defaults({"moc": 323_700, "moc_tay": True, "bat_dau": "2026-11-04"})
        self.assertNotIn("moc", cfg)
        self.assertNotIn("moc_tay", cfg)
        self.assertEqual(cfg["bat_dau"], "2026-11-04")

    def test_khoan_tra_no_khong_tinh_chi_lat_vat(self):
        self.assertTrue(is_debt(entry("2026-11-05", 5, no=True), None))
        self.assertTrue(is_debt(entry("2026-11-05", 5, nhom="tra_no"), "tra_no"))
        self.assertFalse(is_debt(entry("2026-11-05", 5), None))

    def test_gom_ngay_co_ghi_va_chi_lat_vat(self):
        cfg = with_defaults({"bat_dau": "2026-11-04", "khong_tieu": ["2026-11-06", "2026-11-01", "2026-11-20"]})
        entries = [entry("2026-11-04", 35_000), entry("2026-11-04", 65_000), entry("2026-11-05", 2_000_000),  # khoản lớn
                   entry("2026-11-05", 500_000, no=True), entry("2026-11-05", 19_000_000, nhom="thu")]  # trả nợ, thu nhập
        small, logged, counted = collect_days(cfg, D(2026, 11, 10), entries, None, ("thu", "dau_tu"))
        self.assertEqual(small, {D(2026, 11, 4): 100_000})
        # ngày 5 có chi (khoản lớn, trả nợ) nên là ngày có ghi dù không có chi lặt vặt; thu nhập không tính; khong_tieu chỉ nhận trong [bắt đầu, hôm nay]
        self.assertEqual(logged, {D(2026, 11, 4), D(2026, 11, 5), D(2026, 11, 6)})
        # ngày chỉ có khoản lớn hay trả nợ (5/11) giữ chuỗi nhưng không phải ngày để cộng mốc vào số đã bớt
        self.assertEqual(counted, {D(2026, 11, 4), D(2026, 11, 6)})

    def test_chuoi_ngay(self):
        logged = {D(2026, 11, d) for d in (1, 2, 3, 5, 6, 7, 8)}
        self.assertEqual(streaks(logged, D(2026, 11, 8)), (4, 4))
        self.assertEqual(streaks(logged, D(2026, 11, 9)), (4, 4))  # hôm nay chưa ghi: chuỗi tính tới hôm qua, chưa đứt
        self.assertEqual(streaks(logged, D(2026, 11, 10)), (0, 4))
        self.assertEqual(streaks(set(), D(2026, 11, 10)), (0, 0))

    def days(self, first, count, amount):
        return {first + timedelta(days=i): amount for i in range(count)}

    def test_tien_do(self):
        cfg = with_defaults({"bat_dau": "2026-11-01"})
        small = {D(2026, 11, 1): 100_000, D(2026, 11, 2): 400_000, D(2026, 11, 3): 300_000}
        logged = {D(2026, 11, 1), D(2026, 11, 2), D(2026, 11, 3), D(2026, 11, 4)}
        p = build_progress(cfg, D(2026, 11, 4), small, logged, {"duphong": 0, "dautu": 0, "tra_no": 0})
        self.assertEqual((p.days, p.elapsed, p.streak, p.best), (3, 3, 4, 4))
        self.assertEqual((p.avg, p.spent_today, p.today_logged), (800_000 / 3, 0, True))
        self.assertEqual(p.weeks, [(D(2026, 11, 2), 350_000, 2), (D(2026, 10, 26), 100_000, 1)])  # tuần này: ngày 2, 3; tuần trước: ngày 1

    def test_so_tung_thang_tb_moi_ngay_tinh_duoc(self):
        small = {**self.days(D(2026, 11, 4), 27, 215_000), **self.days(D(2026, 12, 1), 3, 180_000), D(2026, 12, 4): 13_000}
        p = build_progress(with_defaults({"bat_dau": "2026-11-04"}), D(2026, 12, 4), small, set(small), {})
        self.assertEqual((p.prev_month, p.prev_days, p.prev_avg), (D(2026, 11, 1), 27, 215_000))
        self.assertEqual((p.this_from, p.this_days, p.this_avg), (D(2026, 12, 1), 3, 180_000))  # hôm nay chưa hết ngày: chưa tính
        self.assertEqual((p.measuring, p.comparable, p.diff), (False, True, 35_000))
        self.assertFalse(month_win(p))  # mới 3 ngày: chưa đủ để mừng
        small.update(self.days(D(2026, 12, 4), 5, 180_000))
        again = build_progress(with_defaults({"bat_dau": "2026-11-04"}), D(2026, 12, 9), small, set(small), {})
        self.assertEqual((again.this_days, month_win(again)), (8, True))

    def test_chua_co_thang_truoc_hoac_it_ngay_thi_chua_so(self):
        cfg = with_defaults({"bat_dau": "2026-11-20"})
        first_month = self.days(D(2026, 11, 20), 9, 100_000)  # tháng đầu: chưa có tháng trước
        p = build_progress(cfg, D(2026, 11, 29), first_month, set(first_month), {})
        self.assertEqual((p.prev_days, p.measuring, p.comparable, p.diff), (0, True, False, None))
        few = {**self.days(D(2026, 11, 25), MIN_PREV_DAYS - 1, 100_000), **self.days(D(2026, 12, 1), 5, 80_000)}
        p = build_progress(with_defaults({"bat_dau": "2026-11-25"}), D(2026, 12, 6), few, set(few), {})
        self.assertEqual((p.prev_days, p.measuring), (MIN_PREV_DAYS - 1, True))  # tháng trước 6 ngày: chưa đủ làm gốc
        enough = {**self.days(D(2026, 11, 24), MIN_PREV_DAYS, 100_000), **self.days(D(2026, 12, 1), 2, 80_000)}
        p = build_progress(with_defaults({"bat_dau": "2026-11-24"}), D(2026, 12, 3), enough, set(enough), {})
        self.assertEqual((p.measuring, p.this_days, p.comparable), (False, 2, False))  # tháng này mới 2 ngày: chưa so

    def test_chi_nhieu_hon_thang_truoc_khong_mung(self):
        small = {**self.days(D(2026, 11, 1), 30, 100_000), **self.days(D(2026, 12, 1), 8, 130_000)}
        p = build_progress(with_defaults({"bat_dau": "2026-11-01"}), D(2026, 12, 9), small, set(small), {})
        self.assertEqual((p.diff, month_win(p)), (-30_000, False))

    def test_dau_nam_so_voi_thang_12(self):
        small = {**self.days(D(2026, 12, 1), 31, 100_000), **self.days(D(2027, 1, 1), 8, 90_000)}
        p = build_progress(with_defaults({"bat_dau": "2026-12-01"}), D(2027, 1, 9), small, set(small), {})
        self.assertEqual((p.prev_month, p.prev_days, p.this_days, p.diff), (D(2026, 12, 1), 31, 8, 10_000))

    def test_ngay_chi_co_khoan_lon_khong_tinh_vao_trung_binh(self):
        small = self.days(D(2026, 11, 1), 10, 100_000)
        logged = set(small) | {D(2026, 11, 11)}  # ngày 11 chỉ có khoản lớn: giữ chuỗi nhưng không tính
        p = build_progress(with_defaults({"bat_dau": "2026-11-01"}), D(2026, 11, 15), small, logged, {}, counted=set(small))
        self.assertEqual((p.days, p.logged_days, p.this_days, p.this_avg), (10, 11, 10, 100_000))

    def test_hom_nay_chua_het_ngay_nen_chua_tinh(self):
        p = build_progress(with_defaults({"bat_dau": "2026-11-04"}), D(2026, 11, 4), {D(2026, 11, 4): 50_000}, {D(2026, 11, 4)}, {})
        self.assertEqual((p.days, p.this_days, p.spent_today), (0, 0, 50_000))

    def test_tuan(self):
        small = {D(2026, 11, 9): 100_000, D(2026, 11, 10): 500_000}
        self.assertEqual(week_part(small, {D(2026, 11, 8), D(2026, 11, 9), D(2026, 11, 10)}, D(2026, 11, 9), D(2026, 11, 10)),
                         (2, 300_000))  # ngày 9 và 10 trong tuần, ngày 8 ngoài tuần
        self.assertEqual(week_part({}, set(), D(2026, 11, 9), D(2026, 11, 10)), (0, None))
        week = {D(2026, 11, d) for d in range(1, 8)}  # chuỗi 7 ngày liên tiếp tới 07/11, hôm nay 07/11
        p = build_progress(with_defaults({"bat_dau": "2026-01-01"}), D(2026, 11, 7), {}, week, {})
        self.assertEqual((p.streak, reached_streak_marks(p)), (7, [7]))


class Service(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 10, 10)

    def test_moc_chi_bao_mot_lan(self):
        from services.chitieu import ledger as ledger_service
        for d in range(4, 11):  # 7 ngày liên tiếp có ghi (ghi thẳng vào sổ, không qua tin trả lời vì tin trả lời đã báo mốc)
            h.at(2026, 11, d, 9)
            ledger_service.add("cà phê 35k", h.CLOCK["now"])
        p = service.summary(D(2026, 11, 10))
        first = service.claim_milestones(p)
        self.assertEqual(first.streak, [7])
        self.assertEqual(service.claim_milestones(p), Milestones())  # báo rồi: không báo lại

    def fill_november(self):
        for d in range(1, 31):  # tháng 11: 30 ngày, mỗi ngày 100k
            h.at(2026, 11, d, 9)
            h.say("phở 100k")

    def test_tin_ghi_chi_chi_hien_cau_so_voi_o_lan_ghi_dau_tien_trong_ngay(self):
        self.fill_november()
        for d in (1, 2, 3):  # ba ngày đầu tháng 12: 60k mỗi ngày
            h.at(2026, 12, d, 9)
            h.say("phở 60k")
        h.at(2026, 12, 4, 9)
        first, _ = h.say("cà phê 35k")
        self.assertIn("Tháng này (từ 01/12) chi lặt vặt TB 60k/ngày, tháng 11 100k/ngày → ít hơn 40k/ngày", first)
        self.assertIn("🔥 34 ngày · hôm nay đã chi lặt vặt 35k", first)
        h.at(2026, 12, 4, 12)
        second, _ = h.say("trưa bún 45k")
        self.assertNotIn("Tháng này", second)  # lần ghi thứ hai trong ngày: bỏ câu so sánh
        self.assertIn("🔥 34 ngày · hôm nay đã chi lặt vặt 80k", second)
        h.at(2026, 12, 5, 9)
        self.assertIn("Tháng này", h.say("sáng phở 50k")[0])  # sang ngày mới: lại hiện ở lần ghi đầu tiên
        h.at(2026, 12, 5, 20)
        backdated, _ = h.say("hôm qua ăn tối 70k")  # ghi bù tính là lần ghi thứ hai của ngày (theo lúc ghi)
        self.assertNotIn("Tháng này", backdated)

    def test_chua_co_thang_truoc_thi_chi_co_chuoi_ngay(self):
        h.at(2026, 11, 10, 9)
        text, _ = h.say("phở 100k")
        self.assertIn("🔥 1 ngày · hôm nay đã chi lặt vặt 100k", text)
        self.assertNotIn("Tháng này", text)
        self.assertEqual(pview.home_line(service.home(D(2026, 11, 10))), "💚 Chưa có tháng trước để so · 🔥 1 ngày")

    def test_mung_mot_lan_khi_thang_nay_it_hon_thang_truoc(self):
        self.fill_november()
        for d in range(1, 8):  # 7 ngày tháng 12 chi 60k
            h.at(2026, 12, d, 9)
            h.say("phở 60k")
        h.at(2026, 12, 8, 9)
        win, _ = h.say("cà phê 35k")
        self.assertIn("🎉 Tháng 12 chi lặt vặt ít hơn tháng 11: TB 60k/ngày so với 100k/ngày (-40%)", win)
        h.at(2026, 12, 9, 9)
        self.assertNotIn("🎉 Tháng 12", h.say("phở 60k")[0])  # mừng rồi: không mừng lại trong tháng
        self.assertTrue(progress_repo.store.get(keys.savings_month_win("2026-12")))

    def test_khong_mung_khi_chi_nhieu_hon_hoac_chua_du_ngay(self):
        self.fill_november()
        for d in range(1, 7):  # mới 6 ngày, ít hơn nhưng chưa đủ 7 ngày để mừng
            h.at(2026, 12, d, 9)
            h.say("phở 60k")
        h.at(2026, 12, 7, 9)
        self.assertNotIn("🎉 Tháng", h.say("phở 60k")[0])
        h.at(2027, 1, 10, 9)  # tháng 1: chi nhiều hơn tháng 12, không mừng
        for d in range(1, 9):
            h.at(2027, 1, d, 9)
            h.say("phở 90k" if d > 1 else "phở 60k")
        h.at(2027, 1, 9, 9)
        self.assertNotIn("🎉 Tháng", h.say("phở 90k")[0])

    def test_dau_ngay_khong_tieu(self):
        h.at(2026, 11, 8, 9)
        h.say("cà phê 35k")  # ngày ghi đầu tiên: ngày bắt đầu tính
        h.at(2026, 11, 10, 10)
        self.assertEqual(service.mark_no_spend("2026-11-01", D(2026, 11, 10)).status, "ngoai_pham_vi")  # trước ngày bắt đầu
        self.assertEqual(service.mark_no_spend("2026-11-07", D(2026, 11, 10)).status, "ngoai_pham_vi")  # quá hôm qua
        h.say("cà phê 35k")
        self.assertEqual(service.mark_no_spend("2026-11-10", D(2026, 11, 10)).status, "da_co_chi")
        ok = service.mark_no_spend("2026-11-09", D(2026, 11, 10))
        self.assertEqual((ok.status, ok.when, ok.progress.streak), ("ok", "hôm qua", 3))
        self.assertEqual(progress_repo.load()["khong_tieu"], ["2026-11-09"])
        service.mark_no_spend("2026-11-09", D(2026, 11, 10))
        self.assertEqual(progress_repo.load()["khong_tieu"], ["2026-11-09"])  # bấm lại không ghi trùng

    def test_nhac_21h(self):
        self.assertIsNone(service.reminder(D(2026, 11, 10)))  # chưa ghi gì từ trước tới giờ: chưa có gì để nhắc giữ
        h.say("cà phê 35k")
        self.assertIsNone(service.reminder(D(2026, 11, 10)))  # đã ghi
        self.assertIsNotNone(service.reminder(D(2026, 11, 11)))  # hôm sau chưa ghi
        service.set_reminder(False)
        self.assertIsNone(service.reminder(D(2026, 11, 11)))  # tắt nhắc
        self.assertFalse(service.reminder_on())
        self.assertTrue(service.toggle_reminder())

    def test_ngay_bat_dau_la_ngay_ghi_dau_tien_va_duoc_nho(self):
        self.assertEqual(service.config(D(2026, 11, 10))["bat_dau"], "2026-11-10")  # chưa ghi gì: chưa nhớ
        self.assertIsNone(progress_repo.load()["bat_dau"])
        h.at(2026, 10, 25, 9)
        h.say("cà phê 35k")
        h.at(2026, 11, 10, 10)
        h.say("phở 50k")
        self.assertEqual(service.config(D(2026, 11, 10))["bat_dau"], "2026-10-25")
        self.assertEqual(progress_repo.load()["bat_dau"], "2026-10-25")  # đã nhớ

    def test_nguoi_dung_cu_van_giu_ngay_bat_dau_da_luu(self):
        progress_repo.save({"moc": 323_700, "moc_tay": True, "bat_dau": "2026-11-04", "khong_tieu": [], "nhac": True, "da_chuyen": 0})
        cfg = service.config(D(2026, 11, 10))
        self.assertEqual(cfg["bat_dau"], "2026-11-04")  # ngày giữ
        self.assertNotIn("moc", cfg)  # mốc cũ bỏ: nay so từng tháng

    def test_lenh_moc_cu_noi_la_da_bo(self):
        from interface.tietkiem import progress as tk
        for args in (["moc", "300k"], ["moc", "tudo"]):
            self.assertEqual(tk.tietkiem(args), pview.MOC_GONE)
        self.assertNotIn("moc", progress_repo.load())

    def test_phan_du_ke_hoach_la_so_goi_y_chuyen(self):
        from domain.luong.salary import Salary
        from repositories.luong import salary as salary_repo
        self.assertEqual(service.summary(D(2026, 11, 10)).movable, 0)  # chưa biết thu: không gợi ý
        salary_repo.save(Salary(5, 19_000_000))
        p = service.summary(D(2026, 11, 10))
        self.assertGreater(p.movable, 0)
        self.assertEqual(p.movable % 100_000, 0)
        before = p.movable
        service.move_to_reserve(500_000, D(2026, 11, 10))
        self.assertEqual(service.summary(D(2026, 11, 10)).movable, before - 500_000)  # đã chuyển thì trừ đi, không gợi ý lại
        self.assertEqual(service.summary(D(2026, 12, 10)).movable, service.plan_movable(service.config(D(2026, 12, 10)), D(2026, 12, 10)))

    def test_chuyen_phan_da_bot_vao_quy_du_phong(self):
        change = service.move_to_reserve(1_000_000, D(2026, 11, 10))
        self.assertEqual(change.after.balance, 1_000_000)
        self.assertEqual(progress_repo.load()["da_chuyen"], 1_000_000)
        self.assertEqual(progress_repo.load()["chuyen_ky"], {"ky": "2026-11", "tien": 1_000_000})


class Presentation(unittest.TestCase):
    def progress(self, this_avg, prev_avg, this_days=10, prev_days=30):
        p = build_progress(with_defaults({"bat_dau": "2026-11-01"}), D(2026, 12, 12), {}, set(), {"duphong": 0, "dautu": 0, "tra_no": 0})
        p.this_from, p.this_days, p.this_avg = D(2026, 12, 1), this_days, this_avg
        p.prev_month, p.prev_days, p.prev_avg = D(2026, 11, 1), prev_days, prev_avg
        return p

    def test_dong_mung_thang(self):
        p = self.progress(180_000, 215_000)
        lines = pview.milestone_lines(Milestones(streak=[7], month="2026-12"), p)
        self.assertEqual(lines[0], "🎉 Ghi chép 7 ngày liên tiếp! Kỷ lục: 0 ngày")
        self.assertEqual(lines[1], "🎉 Tháng 12 chi lặt vặt ít hơn tháng 11: TB 180k/ngày so với 215k/ngày (-16%)! "
                                   "Phần chi bớt đi chuyển vào quỹ thì thành tiền để dành thật: /tietkiem")
        self.assertEqual(len(pview.milestone_lines(Milestones(), p)), 0)

    def test_cau_so_voi_thang_truoc(self):
        self.assertEqual(pview.compare_line(self.progress(180_000, 215_000)),
                         "💚 Tháng này (từ 01/12) chi lặt vặt TB 180k/ngày, tháng 11 215k/ngày → ít hơn 35k/ngày")
        self.assertEqual(pview.compare_line(self.progress(225_000, 215_000)),
                         "💚 Tháng này (từ 01/12) chi lặt vặt TB 225k/ngày, tháng 11 215k/ngày → nhiều hơn 10k/ngày")
        self.assertIn("ngang tháng 11", pview.compare_line(self.progress(214_500, 215_000)))
        self.assertIsNone(pview.compare_line(self.progress(180_000, 215_000, this_days=2)))  # tháng này mới 2 ngày
        self.assertIsNone(pview.compare_line(self.progress(180_000, 215_000, prev_days=0)))  # chưa có tháng trước

    def test_cau_so_voi_chi_o_lan_ghi_dau_tien(self):
        p = self.progress(180_000, 215_000)
        p.streak, p.spent_today = 31, 13_000
        first = pview.after_record_lines(p, Milestones(), first=True)
        later = pview.after_record_lines(p, Milestones(), first=False)
        self.assertEqual(first[0], "🔥 31 ngày · hôm nay đã chi lặt vặt 13k")
        self.assertEqual(later, first[:1])
        self.assertEqual(len(first), 2)
        self.assertNotIn("đã bớt", "\n".join(first))
        self.assertNotIn("mốc", "\n".join(first))

    def test_man_hinh_tiet_kiem_va_tong_quan(self):
        text, _ = pview.view_text(self.progress(180_000, 215_000), D(2026, 12, 12))
        self.assertIn("Tháng 12 ít hơn 35k/ngày</b> (-16%)", text)
        self.assertIn("Tháng 12: TB 180k/ngày (10 ngày) · tháng 11: TB 215k/ngày (30 ngày)", text)
        self.assertNotIn("mốc", text.lower())
        self.assertIn("Tháng 12 chi lặt vặt ít hơn 35k/ngày so với tháng 11", pview.home_line(self.progress(180_000, 215_000)))
        waiting = self.progress(100_000, None, prev_days=3)
        self.assertIn("tháng 11 mới có 3/7 ngày ghi, chưa đủ để so", pview.view_text(waiting, D(2026, 12, 12))[0])
        self.assertIn("Tháng 11 mới có 3/7 ngày ghi, chưa đủ để so", pview.home_line(waiting))

    def test_tong_ket_tuan_va_nhac_21h(self):
        from domain.tietkiem.progress import PeriodInfo
        p = self.progress(180_000, 215_000)
        p.streak = 5
        self.assertEqual(pview.period_text(PeriodInfo(p, 5, 190_000)),
                         "💚 Tuần này chi lặt vặt TB 190k/ngày (5/7 ngày tính được) · tháng 12 ít hơn 35k/ngày so với tháng 11 · 🔥 5 ngày")
        self.assertEqual(pview.period_text(PeriodInfo(p)), "💚 tháng 12 ít hơn 35k/ngày so với tháng 11 · 🔥 5 ngày")
        text, _ = pview.reminder_view(p, D(2026, 12, 12))
        self.assertIn("giữ chuỗi 🔥 5 ngày · tháng này chi lặt vặt ít hơn 35k/ngày so với tháng 11", text)

    def test_tien(self):
        self.assertEqual(pview.money(999), "0đ")


if __name__ == "__main__":
    unittest.main()

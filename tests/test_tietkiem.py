"""Tiết kiệm từ khi dùng bot: luật thuần của domain, mốc thành tích, và service qua kho giả."""
import unittest
from datetime import date, timedelta

from tests import harness as h

from domain.tietkiem.progress import (BASE_DAYS, Milestones, build_progress, collect_days, is_debt, reached_saved_marks,
                                      reached_streak_marks, streaks, week_part, with_defaults)
from presentation.tietkiem import progress as pview
from repositories.tietkiem import progress as progress_repo
from services.tietkiem import progress as service

D = date


def entry(day, tien, nhom="an", **extra):
    return {"id": 1, "ngay": day, "nhom": nhom, "tien": tien, "ghichu": "x", **extra}


class Domain(unittest.TestCase):
    def test_cau_hinh_mac_dinh_va_gia_tri_da_luu_de_len(self):
        cfg = with_defaults(None)
        self.assertEqual((cfg["moc"], cfg["bat_dau"], cfg["moc_tay"]), (None, None, False))  # không còn mốc/ngày của riêng ai
        cfg = with_defaults({"moc": 300_000, "moc_tay": True, "nhac": False})
        self.assertEqual((cfg["moc"], cfg["nhac"], cfg["bat_dau"], cfg["khong_tieu"]), (300_000, False, None, []))

    def test_moc_luu_tu_ban_cu_khong_con_hieu_luc(self):
        self.assertIsNone(with_defaults({"moc": 323_700, "bat_dau": "2026-11-04"})["moc"])  # mặc định cũ của một người
        self.assertEqual(with_defaults({"moc": 323_700, "bat_dau": "2026-11-04"})["bat_dau"], "2026-11-04")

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

    def test_tien_do(self):
        cfg = with_defaults({"moc": 300_000, "moc_tay": True, "bat_dau": "2026-11-01"})
        small = {D(2026, 11, 1): 100_000, D(2026, 11, 2): 400_000, D(2026, 11, 3): 300_000}
        logged = {D(2026, 11, 1), D(2026, 11, 2), D(2026, 11, 3), D(2026, 11, 4)}
        p = build_progress(cfg, D(2026, 11, 4), small, logged, {"duphong": 0, "dautu": 0, "tra_no": 0})
        self.assertEqual((p.saved, p.days, p.elapsed, p.streak, p.best), (100_000, 3, 3, 4, 4))
        self.assertEqual((p.avg, p.spent_today, p.today_logged, p.measuring), (800_000 / 3, 0, True, False))
        self.assertEqual(p.weeks, [(D(2026, 11, 2), 350_000, 2), (D(2026, 10, 26), 100_000, 1)])  # tuần này: ngày 2, 3; tuần trước: ngày 1

    def test_do_moc_tu_14_ngay_dau_cua_chinh_ban(self):
        cfg = with_defaults({"bat_dau": "2026-11-01"})
        small = {D(2026, 11, d): 100_000 + d * 1_000 for d in range(1, 31)}  # mỗi ngày một ít khác nhau
        few = {D(2026, 11, d) for d in range(1, 10)}
        p = build_progress(cfg, D(2026, 11, 10), small, few, {})
        self.assertEqual((p.base, p.measuring, p.base_left, p.saved, p.month_saved), (None, True, BASE_DAYS - 9, 0, 0))
        days = {D(2026, 11, d) for d in range(1, 21)}
        p = build_progress(cfg, D(2026, 11, 21), small, days, {})
        first14 = sum(100_000 + d * 1_000 for d in range(1, 15)) / 14
        self.assertEqual((p.base, p.measuring, p.auto), (round(first14), False, True))
        self.assertEqual(p.saved, sum(round(first14) - small[D(2026, 11, d)] for d in range(1, 21)))

    def test_doan_so_voi_moc_bo_14_ngay_do_moc(self):
        cfg = with_defaults({"bat_dau": "2026-11-04"})
        small = {D(2026, 11, 4) + timedelta(days=i): 215_000 if i < 14 else 179_000 for i in range(30)}
        today = D(2026, 12, 4)
        p = build_progress(cfg, today, small, set(small), {})
        self.assertEqual((p.base, p.cmp_from, p.cmp_days, p.cmp_saved), (215_000, D(2026, 11, 18), 16, 16 * 36_000))
        self.assertEqual(p.saved, p.cmp_saved)  # 14 ngày đo mốc cộng lại bằng 0
        manual = build_progress(with_defaults({"moc": 200_000, "moc_tay": True, "bat_dau": "2026-11-04"}), today, small, set(small), {})
        self.assertEqual((manual.cmp_from, manual.cmp_days), (D(2026, 11, 4), 30))  # mốc tự đặt: so từ ngày bắt đầu
        exact = build_progress(cfg, D(2026, 11, 18), {D(2026, 11, 4) + timedelta(days=i): 100_000 for i in range(14)}, set(), {},
                               counted={D(2026, 11, 4) + timedelta(days=i) for i in range(14)})
        self.assertEqual((exact.base, exact.cmp_days, exact.cmp_from), (100_000, 0, None))  # vừa đủ 14 ngày: chưa có ngày nào để so

    def test_moc_tu_dat_thang_do(self):
        cfg = with_defaults({"moc": 250_000, "moc_tay": True, "bat_dau": "2026-11-01"})
        p = build_progress(cfg, D(2026, 11, 5), {D(2026, 11, 1): 100_000}, {D(2026, 11, 1)}, {})
        self.assertEqual((p.base, p.auto, p.saved), (250_000, False, 150_000))

    def test_ngay_chi_co_khoan_lon_khong_cong_moc(self):
        cfg = with_defaults({"moc": 300_000, "moc_tay": True, "bat_dau": "2026-11-01"})
        logged = {D(2026, 11, 1), D(2026, 11, 2)}
        p = build_progress(cfg, D(2026, 11, 5), {D(2026, 11, 1): 100_000}, logged, {}, counted={D(2026, 11, 1)})
        self.assertEqual((p.saved, p.days, p.logged_days, p.streak), (200_000, 1, 2, 0))  # ngày 2 giữ chuỗi nhưng không cộng

    def test_hom_nay_chua_het_ngay_nen_chua_cong(self):
        cfg = with_defaults({"moc": 300_000, "moc_tay": True, "bat_dau": "2026-11-04"})
        p = build_progress(cfg, D(2026, 11, 4), {D(2026, 11, 4): 50_000}, {D(2026, 11, 4)}, {})
        self.assertEqual((p.saved, p.days, p.spent_today), (0, 0, 50_000))

    def test_tuan_va_moc(self):
        small = {D(2026, 11, 9): 100_000, D(2026, 11, 10): 500_000}
        self.assertEqual(week_part(300_000, small, {D(2026, 11, 8), D(2026, 11, 9), D(2026, 11, 10)}, D(2026, 11, 9), D(2026, 11, 10)),
                         (2, (300_000 - 100_000) + (300_000 - 500_000)))  # ngày 9 bớt 200k, ngày 10 chi hơn 200k; ngày 8 ngoài tuần
        week = {D(2026, 11, d) for d in range(1, 8)}  # chuỗi 7 ngày liên tiếp tới 07/11, hôm nay 07/11
        p = build_progress(with_defaults({"moc": 100, "moc_tay": True, "bat_dau": "2026-01-01"}), D(2026, 11, 7), {}, week, {})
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

    def test_tin_ghi_chi_chi_hien_cau_so_voi_o_lan_ghi_dau_tien_trong_ngay(self):
        for d in range(1, 31):  # 30 ngày ghi: 14 ngày đầu 100k mỗi ngày, sau đó 60k
            h.at(2026, 11, d, 9)
            h.say("phở 100k" if d <= 14 else "phở 60k")
        h.at(2026, 12, 1, 9)
        first, _ = h.say("cà phê 35k")
        self.assertIn("Từ 15/11, mỗi ngày bạn chi lặt vặt ít hơn thường lệ ~40k (thường lệ 100k/ngày) → tổng ít hơn ~640k", first)
        self.assertIn("🔥 31 ngày · hôm nay đã chi lặt vặt 35k", first)
        h.at(2026, 12, 1, 12)
        second, _ = h.say("trưa bún 45k")
        self.assertNotIn("thường lệ", second)  # lần ghi thứ hai trong ngày: bỏ câu so sánh
        self.assertIn("🔥 31 ngày · hôm nay đã chi lặt vặt 80k", second)
        h.at(2026, 12, 2, 9)
        self.assertIn("thường lệ", h.say("sáng phở 50k")[0])  # sang ngày mới: lại hiện ở lần ghi đầu tiên
        h.at(2026, 12, 2, 20)
        backdated, _ = h.say("hôm qua ăn tối 70k")  # ghi bù tính là lần ghi thứ hai của ngày (theo lúc ghi)
        self.assertNotIn("thường lệ", backdated)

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
        progress_repo.save({"moc": 323_700, "bat_dau": "2026-11-04", "khong_tieu": [], "nhac": True, "da_chuyen": 0})
        cfg = service.config(D(2026, 11, 10))
        self.assertEqual((cfg["bat_dau"], cfg["moc"]), ("2026-11-04", None))  # ngày giữ, mốc cũ bỏ để đo lại

    def test_dat_moc_tay_va_ve_tu_do(self):
        service.set_base(250_000)
        self.assertEqual((progress_repo.load()["moc"], progress_repo.load()["moc_tay"]), (250_000, True))
        service.set_base(None)
        self.assertEqual((progress_repo.load()["moc"], progress_repo.load()["moc_tay"]), (None, False))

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
    def test_dong_mung_moc_da_bot(self):
        p = build_progress(with_defaults({"moc": 300_000, "moc_tay": True, "bat_dau": "2026-11-01"}), D(2026, 11, 20), {}, set(), {})
        lines = pview.milestone_lines(Milestones(streak=[7], saved=[1_000_000]), p)
        self.assertEqual(lines[0], "🎉 Ghi chép 7 ngày liên tiếp! Kỷ lục: 0 ngày")
        self.assertEqual(lines[1], "🎉 Từ 01/11 đã chi lặt vặt ít hơn trước 1tr! Chuyển vào quỹ để thành tiền để dành thật: /tietkiem")
        four_days = build_progress(with_defaults({"moc": 1_000_000, "moc_tay": True, "bat_dau": "2026-11-01"}), D(2026, 11, 5),
                                   {}, {D(2026, 11, d) for d in (1, 2, 3, 4)}, {})  # bớt đủ mốc, không chi gì: 4tr
        self.assertEqual(reached_saved_marks(four_days), [1_000_000])

    def test_cau_so_voi_thuong_le(self):
        def progress(cmp_saved, days=16):
            p = build_progress(with_defaults({"moc": 215_000, "moc_tay": True, "bat_dau": "2026-11-18"}), D(2026, 12, 4), {}, set(), {})
            p.cmp_from, p.cmp_days, p.cmp_saved = D(2026, 11, 18), days, cmp_saved
            return p
        self.assertEqual(pview.compare_line(progress(576_000)),
                         "💚 Từ 18/11, mỗi ngày bạn chi lặt vặt ít hơn thường lệ ~36k (thường lệ 215k/ngày) → tổng ít hơn ~576k")
        self.assertEqual(pview.compare_line(progress(-160_000)),
                         "💚 Từ 18/11, mỗi ngày bạn chi lặt vặt nhiều hơn thường lệ ~10k (thường lệ 215k/ngày) → tổng nhiều hơn ~160k")
        self.assertIn("ngang thường lệ", pview.compare_line(progress(8_000)))
        self.assertIsNone(pview.compare_line(progress(0, days=0)))

    def test_cau_so_voi_chi_o_lan_ghi_dau_tien(self):
        p = build_progress(with_defaults({"moc": 215_000, "moc_tay": True, "bat_dau": "2026-11-18"}), D(2026, 12, 4), {D(2026, 12, 4): 13_000},
                           {D(2026, 12, 4)}, {})
        p.cmp_from, p.cmp_days, p.cmp_saved = D(2026, 11, 18), 16, 576_000
        first = pview.after_record_lines(p, Milestones(), first=True)
        later = pview.after_record_lines(p, Milestones(), first=False)
        self.assertEqual(first[0], "🔥 1 ngày · hôm nay đã chi lặt vặt 13k")
        self.assertEqual(later, first[:1])
        self.assertEqual(len(first), 2)
        self.assertNotIn("đã bớt", "\n".join(first))  # không còn «từ dd/mm đã bớt» trong tin ghi chi

    def test_ghi_chu_so_tien(self):
        self.assertEqual(pview.saved_text(289_000), "đã bớt ~289k")
        self.assertEqual(pview.saved_text(-50_000), "đang chi hơn mốc 50k")
        self.assertEqual(pview.money(999), "0đ")


if __name__ == "__main__":
    unittest.main()

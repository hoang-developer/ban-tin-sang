"""Kiểm số trong câu AI soạn (domain/troly/verify.py, docs/thiet-ke-planner.md mục 8)."""
import unittest

from domain.troly import verify

DATA = [{"chi": 1_250_000, "thu": 0, "so_khoan": 12, "ty_le_tren_tong_chi": 33, "so_ngay": 5,
         "ngan_sach": [{"da_chi": 35_000, "han_muc": 2_000_000, "phan_tram": 2}]}]


class KiemSo(unittest.TestCase):
    def test_so_khop_dat(self):
        self.assertEqual(verify.check("Bạn chi 1,25tr trong 5 ngày, 12 khoản, chiếm 33% tổng chi.", DATA), [])

    def test_lam_tron_nho_van_dat(self):
        self.assertEqual(verify.check("Bạn chi khoảng 1,3tr?", DATA)[:1], ["1,300,000đ"])  # 4% lệch: không đạt
        self.assertEqual(verify.check("Đã chi 35k trên hạn mức 2tr.", DATA), [])
        self.assertEqual(verify.check("Đã chi 36k.", DATA), [])  # lệch ≤ 1.000đ

    def test_so_lech_bi_bat(self):
        bad = verify.check("Bạn chi 1,5tr trong 6 ngày, 40% tổng chi, 12 khoản.", DATA)
        self.assertEqual(sorted(bad), ["1,500,000đ", "40%", "6"])

    def test_cach_viet_khac_nhau_cua_mot_so_tien(self):
        for text in ("1.250.000đ", "1250000", "1,25 triệu", "1.250.000 đồng"):
            self.assertEqual(verify.check(f"Chi {text}", DATA), [], text)
        self.assertTrue(verify.check("Chi hai triệu rưỡi", DATA))

    def test_ngay_thang_va_ma_khong_bi_nham_la_so(self):
        self.assertEqual(verify.check("Từ 01/11 đến 30/11, N1 và G2 theo kỳ tháng 11.", DATA), [])

    def test_khong_co_so_lieu_thi_moi_so_deu_lech(self):
        self.assertTrue(verify.check("Bạn chi 35k", []))
        self.assertEqual(verify.check("Chưa có số liệu.", []), [])

    def test_gia_tri_bool_va_chu_khong_tinh(self):
        self.assertEqual(sorted(verify.values({"a": True, "b": "5", "c": [{"d": -7}], "e": 2.5})), [2.5, 7])


if __name__ == "__main__":
    unittest.main()

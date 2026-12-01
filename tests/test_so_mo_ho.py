"""Số tiền nói theo cách thường (PR 2.2): chục, trăm, lít, rưỡi, "1 triệu 5", nửa triệu, đô; số trơn của khoản mua sắm lớn
thì hỏi lại 35k / 350k / 35tr, còn "cà phê 35" giữ nguyên là 35k."""
import unittest

from tests import harness as h

from domain.chitieu import ambiguity
from domain.common.money import money_count, parse_amount


def value(text):
    found = parse_amount(text)
    return found[0] if found else None


class DocSo(unittest.TestCase):
    def test_cach_noi_thuong(self):
        for text, want in (("bún bò 6 chục", 60_000), ("5 chục", 50_000), ("hai chục", 20_000), ("2 trăm", 200_000),
                           ("ba trăm rưỡi", 350_000), ("1 lít", 100_000), ("2 lít", 200_000), ("lít rưỡi", 150_000),
                           ("2tr rưỡi", 2_500_000), ("2 triệu rưỡi", 2_500_000), ("1 tỷ rưỡi", 1_500_000_000),
                           ("1 triệu 5", 1_500_000), ("2 triệu 350", 2_350_000), ("3 triệu 250", 3_250_000),
                           ("nửa triệu", 500_000), ("nửa tỷ", 500_000_000), ("hai triệu", 2_000_000),
                           ("một triệu rưỡi", 1_500_000), ("5tr 20k", 5_020_000), ("lương 19tr 5", 19_500_000),
                           ("20 đô", 500_000), ("$15", 375_000), ("30 usd", 750_000)):
            self.assertEqual(value(text), want, text)

    def test_cach_doc_cu_khong_doi(self):
        for text, want in (("cà phê 35k", 35_000), ("cà phê 35", 35_000), ("mua áo 1tr2", 1_200_000), ("tiền nhà 3tr", 3_000_000),
                           ("1tr287k", 1_287_000), ("35.000đ", 35_000), ("tháng 11 19,1tr", 19_100_000), ("ăn 50k grab 30k", 30_000),
                           ("2 củ", 2_000_000)):
            self.assertEqual(value(text), want, text)

    def test_so_luong_khong_phai_tien(self):
        self.assertEqual(value("đổ 2 lít xăng 50k"), 50_000)  # 2 lít là thể tích
        self.assertEqual(value("mua 2 chục trứng 60k"), 60_000)  # 2 chục là số lượng, có giá rõ
        self.assertEqual(value("2 lít xăng"), 2_000)  # không có số khác: vẫn như cũ, không thành 200k
        self.assertEqual(value("trả 5tr 2 tháng"), 5_000_000)
        self.assertEqual(value("mua 2tr 3 gói"), 2_000_000)
        self.assertEqual(value("/dautu dadat 1tr 9/9"), 1_000_000)  # 9/9 là ngày
        self.assertEqual(value("ăn 1tr 25/11"), 1_000_000)

    def test_so_chu_ghep_khong_doc_sai(self):
        for text in ("ăn phở ba lăm nghìn", "hai mươi lăm nghìn tiền xăng", "ba mươi lăm nghìn", "hai chục lăm nghìn"):
            self.assertIsNone(parse_amount(text), text)  # không đoán: để AI hiểu, thay vì đọc "lăm nghìn" thành 5k
        self.assertEqual(value("tiền xăng năm chục"), 50_000)  # chữ số đơn vẫn đọc

    def test_dem_so_tien(self):
        self.assertEqual(money_count("hai triệu và nửa triệu"), 2)
        self.assertEqual(money_count("bún bò 6 chục"), 0)  # chục có thể là số lượng: không tính là khoản có đơn vị
        self.assertEqual(money_count("5tr 20k"), 1)  # một khoản 5,02 triệu

    def test_cac_cach_hieu_so_tron(self):
        self.assertEqual([(c, a, w) for c, a, w in ambiguity.choices("35")],
                         [("k", 35_000, "35k"), ("10", 350_000, "350k"), ("tr", 35_000_000, "35tr")])
        self.assertTrue(ambiguity.big_purchase("mua laptop"))
        self.assertTrue(ambiguity.big_purchase("mua điện thoại iPhone"))
        self.assertFalse(ambiguity.big_purchase("cà phê"))
        self.assertFalse(ambiguity.big_purchase("mua áo"))


class TrenBot(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def amounts(self):
        return sorted(e["tien"] for e in h.month_entries())

    def test_so_tron_cua_do_lon_thi_hoi(self):
        text, buttons = h.say("mua laptop 35")
        self.assertIn("35 là bao nhiêu", text)
        self.assertEqual(buttons[:3], ["y:so:1:k", "y:so:1:10", "y:so:1:tr"])
        self.assertEqual(h.month_entries(), [])  # chưa ghi

    def test_chon_35tr_ghi_dung(self):
        _, buttons = h.say("mua laptop 35")
        _, text, _ = h.press(h.button(buttons, "y:so:1:tr"))
        self.assertIn("35.000.000đ", text)
        self.assertEqual(self.amounts(), [35_000_000])  # đã chọn rõ nên không hỏi "khoản lớn" lần nữa

    def test_chon_350k(self):
        _, buttons = h.say("mua laptop 35")
        h.press(h.button(buttons, "y:so:1:10"))
        self.assertEqual(self.amounts(), [350_000])

    def test_khong_ghi(self):
        _, buttons = h.say("mua laptop 35")
        h.press(h.button(buttons, "y:huy:"))
        self.assertEqual(h.month_entries(), [])

    def test_cafe_35_van_la_35k_khong_hoi(self):
        text, _ = h.say("cà phê 35")
        self.assertIn("Đã ghi 35.000đ", text)
        self.assertEqual(self.amounts(), [35_000])

    def test_co_don_vi_hoac_do_nho_khong_hoi(self):
        for line in ("mua laptop 35tr", "mua áo 35", "mua điện thoại 15k"):
            text, buttons = h.say(line)
            self.assertNotIn("là bao nhiêu", text, line)
        # laptop 35tr là khoản lớn nên chờ xác nhận ở bước khác; áo 35 và 15k ghi ngay
        self.assertEqual(self.amounts(), [15_000, 35_000])

    def test_nhieu_dong_chi_hoi_dong_mo_ho(self):
        text, buttons = h.say("cà phê 35k\nmua laptop 35")
        self.assertIn("«mua laptop 35»", text)
        _, text, _ = h.press(h.button(buttons, "y:so:1:tr"))
        self.assertEqual(self.amounts(), [35_000, 35_000_000])

    def test_the_cu_het_han(self):
        _, buttons = h.say("mua laptop 35")
        h.press(h.button(buttons, "y:huy:"))
        toast, _, _ = h.press("y:so:1:tr")
        self.assertIn("hết hạn", toast)


if __name__ == "__main__":
    unittest.main()

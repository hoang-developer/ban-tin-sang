"""Việc tro_chuyen (PR 3.1): xã giao và giải thích khái niệm chung qua AI, có rào chắn bằng code."""
import unittest

from tests import harness as h

from domain.troly import guardrails as g
from domain.troly import spec  # noqa: F401
from interface.troly import assistant
from repositories.taisan import assets as assets_repo
from services.taisan import declare


class Rao(unittest.TestCase):
    def test_cau_binh_thuong_qua(self):
        self.assertEqual(g.screen("Lãi kép là lãi tính trên cả gốc lẫn lãi cộng dồn."), "Lãi kép là lãi tính trên cả gốc lẫn lãi cộng dồn.")
        self.assertEqual(g.screen("ETF là quỹ hoán đổi danh mục, giá theo NAV."), "ETF là quỹ hoán đổi danh mục, giá theo NAV.")
        self.assertEqual(g.screen("Ngân hàng cam kết lãi suất cố định trong kỳ hạn."), "Ngân hàng cam kết lãi suất cố định trong kỳ hạn.")

    def test_cum_hua_hen_va_keu_mua_ban_bi_chan(self):
        for text in ("Bạn nên mua FPT ngay.", "Chắc chắn lãi 20% mỗi năm.", "Quỹ này không rủi ro.", "Giá sẽ tăng mạnh.",
                     "Cam kết lợi nhuận cao.", "Nên đầu tư vào vàng.", "Bạn nên bán hết đi.", "Đảm bảo lợi nhuận mỗi tháng."):
            self.assertIsNone(g.screen(text), text)

    def test_ma_chung_khoan_chi_duoc_nhac_khi_la_ma_nguoi_dung(self):
        self.assertIsNone(g.screen("VCB là ngân hàng lớn nhất."))
        self.assertIsNone(g.screen("Nên xem HPG và FPT."))
        self.assertEqual(g.screen("Bạn đang giữ FPT, giá lên xuống theo thị trường.", ["FPT"]),
                         "Bạn đang giữ FPT, giá lên xuống theo thị trường.")
        self.assertEqual(g.tickers("GDP, CPI, ETF, USD và VND là chữ viết tắt"), set())

    def test_do_dai_va_dong_trong(self):
        long = "Câu này khá dài. " * 100
        out = g.screen(long)
        self.assertLessEqual(len(out), g.MAX_LENGTH)
        self.assertTrue(out.endswith("."))
        self.assertIsNone(g.screen("   "))
        self.assertEqual(g.screen("Dòng một.\n\n  Dòng   hai."), "Dòng một.\nDòng hai.")

    def test_chan_tin_chi_cho_khai_niem(self):
        self.assertEqual(g.reply("khai_niem", "Lạm phát là giá tăng."), ("Lạm phát là giá tăng.", g.DISCLAIMER, False))
        self.assertEqual(g.reply("xa_giao", "Chào bạn!"), ("Chào bạn!", "", False))
        body, footer, blocked = g.reply("khai_niem", "Nên mua vàng.")
        self.assertEqual((body, footer, blocked), (g.FALLBACK, "", True))


class TrenBot(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def say(self, text, reply):
        h.plan(text, {"y_dinh": "tro_chuyen", "kieu": reply["kieu"], "cau": reply["cau"]})
        return h.say(text)

    def test_xa_giao(self):
        text, buttons = self.say("chào bot", {"kieu": "xa_giao", "cau": "Chào bạn! Mình ghi chi tiêu giúp bạn."})
        self.assertEqual(text, "💬 Chào bạn! Mình ghi chi tiêu giúp bạn.")
        self.assertEqual(h.month_entries(), [])  # trò chuyện không ghi gì vào sổ

    def test_giai_thich_khai_niem_co_chan_tin(self):
        text, _ = self.say("lãi suất kép là gì", {"kieu": "khai_niem",
                                                  "cau": "Lãi kép là lãi tính trên cả gốc lẫn lãi cộng dồn."})
        self.assertIn("Lãi kép là lãi tính trên cả gốc", text)
        self.assertIn("Thông tin tổng hợp, không phải khuyến nghị đầu tư", text)
        self.assertEqual(h.month_entries(), [])

    def test_loi_khuyen_bi_giu_lai(self):
        text, _ = self.say("nên mua gì", {"kieu": "khai_niem", "cau": "Bạn nên mua FPT ngay."})
        self.assertNotIn("FPT", text)
        self.assertIn("không khuyên mua bán", text)

    def test_ma_nguoi_dung_dang_giu_duoc_nhac(self):
        data = assets_repo.load()
        declare.add_holding(data, "cp", ["FPT", "1000", "95"])
        assets_repo.save(data)
        text, _ = self.say("FPT là gì", {"kieu": "khai_niem", "cau": "FPT là mã cổ phiếu bạn đang giữ."})
        self.assertIn("FPT là mã cổ phiếu bạn đang giữ", text)

    def test_html_trong_cau_ai_duoc_escape(self):
        text, _ = self.say("chào", {"kieu": "xa_giao", "cau": "Chào <b>bạn</b> & bạn bè"})
        self.assertIn("&lt;b&gt;", text)
        self.assertIn("&amp;", text)

    def test_planner_noi_ghi_viec_thi_ask_ai_van_hieu_tro_chuyen(self):
        h.plan("chào bạn nhé", {"y_dinh": "ghi_viec"})
        h.job("chào bạn nhé", {"viec": "tro_chuyen", "kieu": "xa_giao", "cau": "Chào bạn!"})
        text, _ = h.say("chào bạn nhé")
        self.assertEqual(text, "💬 Chào bạn!")

    def test_clean_bo_cau_rong_va_kieu_la(self):
        self.assertEqual(assistant.clean({"viec": "tro_chuyen", "cau": ""}), {"viec": "khac"})
        self.assertEqual(assistant.clean({"viec": "tro_chuyen", "kieu": "x", "cau": "ok"}),
                         {"viec": "tro_chuyen", "kieu": "xa_giao", "cau": "ok"})

    def test_ai_ban_thi_van_nhu_cu(self):
        text, _ = h.say("chào bạn nhé")  # không có câu AI giả: "AI đang bận"
        self.assertIn("AI đang bận", text)


if __name__ == "__main__":
    unittest.main()

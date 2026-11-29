"""Số ước lượng nói đúng độ tin cậy (PR 0.8): dự báo ít ngày ghi, so sánh kỳ khi thiếu ngày ghi."""
import unittest

from tests import harness as h


def spend(first, last, month=11, text="cơm trưa 100k"):
    for d in range(first, last + 1):
        h.at(2026, month, d, 12)
        h.say(text)


class DuBao(unittest.TestCase):
    def setUp(self):
        h.reset()

    def forecast(self, day):
        h.at(2026, 11, day, 20)
        return h.say("/dubao tatca")[0]

    def test_duoi_3_ngay_chua_du_bao_ca_thang(self):
        spend(1, 1)
        text = self.forecast(2)
        self.assertIn("Chưa đủ ngày ghi để dự báo cả tháng", text)
        self.assertNotIn("Cả tháng ~", text)

    def test_duoi_7_ngay_uoc_rat_tho(self):
        spend(1, 5)
        text = self.forecast(6)
        self.assertIn("Cả tháng ~", text)
        self.assertIn("ước rất thô", text)

    def test_du_7_ngay_du_bao_binh_thuong(self):
        spend(1, 9)
        text = self.forecast(10)
        self.assertIn("Cả tháng ~", text)
        self.assertNotIn("ước rất thô", text)
        self.assertNotIn("Chưa đủ ngày", text)

    def test_hang_ngay_cung_noi_that_thao(self):
        spend(1, 1)
        h.at(2026, 11, 2, 20)
        text = h.say("/dubao")[0]
        self.assertIn("Chưa đủ ngày ghi để dự báo cả tháng", text)


class SoSanhKy(unittest.TestCase):
    def setUp(self):
        h.reset()

    def test_thieu_ngay_ghi_khong_bao_giam_manh(self):
        spend(2, 4, text="cơm trưa 100k")  # tuần trước (thứ Hai 02/11 tới thứ Tư 04/11): đủ 3 ngày, 300k
        h.at(2026, 11, 11, 12)
        h.say("cơm trưa 100k")  # tuần này chỉ ghi một ngày trong 3 ngày
        text = h.say("/tuan")[0]
        self.assertIn("ghi 1/3 ngày", text)
        self.assertNotIn("🔻", text)
        self.assertIn("Chưa đủ ngày có ghi để so với", text)

    def test_thieu_ngay_nhung_du_3_ngay_ghi_so_tb_moi_ngay(self):
        spend(2, 8, text="cơm trưa 100k")  # tuần trước 02/11–08/11: 7 ngày
        h.at(2026, 11, 14, 12)
        spend(9, 11, text="cơm trưa 100k")  # tuần này 09/11–14/11: ghi 3/6 ngày
        h.at(2026, 11, 14, 20)
        text = h.say("/tuan")[0]
        self.assertIn("ghi 3/6 ngày", text)
        self.assertIn("0% TB/ngày có ghi so với", text)  # 100k/ngày ghi so với 100k/ngày ghi: không đổi, không "giảm 50%"

    def test_ghi_du_ngay_so_tong_nhu_cu(self):
        spend(2, 4, text="cơm trưa 100k")
        spend(9, 11, text="cơm trưa 200k")
        h.at(2026, 11, 11, 20)
        text = h.say("/tuan")[0]
        self.assertNotIn("ghi ", text.split("Chi ")[1].split("\n")[0])  # đủ ngày: không thêm "ghi N/M ngày"
        self.assertIn("🔺100% so với", text)


if __name__ == "__main__":
    unittest.main()

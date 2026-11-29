"""Nhận định, khuyến nghị và cảnh báo nói đúng dữ liệu (PR 0.10): đếm Mua/Giữ/Bán, nhận định tự gửi chỉ nêu ngành, chân tin,
VN-Index báo cả chiều hồi, tin từ khóa không bị mất, vàng không bị tính bằng 0."""
import io
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr
from datetime import date, datetime, timedelta
from unittest import mock

from tests import harness as h
from tests.test_nhandinh import sample

from domain.canhbao import rules as alert_rules
from domain.common.dates import VN_TZ
from domain.nhandinh import rules
from domain.vang.gold import GoldLot
from infrastructure import ai as ai_client
from interface.nhandinh import analysis
from presentation.canhbao import view as alert_view
from presentation.nhandinh import view
from repositories.vang import gold as gold_repo
from services.canhbao import checks
from services.nhandinh import ai as ai_service
from services.taisan import valuation

NOW = datetime(2026, 11, 16, 10, 0, tzinfo=VN_TZ)


class KhuyenNghiCTCK(unittest.TestCase):
    def rows(self, reports):
        return rules.rec_rows({"AAA": reports}, {"AAA": 100000.0})

    def test_ba_ctck_ba_quan_diem_khong_thanh_ba_mua(self):
        row = self.rows([{"firm": "HSC", "type": "BUY", "targetPrice": 120, "reportDate": "2026-11-12"},
                         {"firm": "VCI", "type": "HOLD", "targetPrice": 100, "reportDate": "2026-11-10"},
                         {"firm": "SSI", "type": "SELL", "targetPrice": 80, "reportDate": "2026-11-03"}])[0]
        self.assertEqual(row["phan_bo"], [("Mua", 1), ("Giữ", 1), ("Bán", 1)])
        self.assertEqual(row["muc_tieu"], 100_000)  # trung bình ba báo cáo
        self.assertEqual(rules.rec_line(row), "<b>AAA</b> · 3 CTCK: 1 Mua · 1 Giữ · 1 Bán · mục tiêu TB 100k (+0%) · mới nhất 12/11")
        self.assertNotIn("MUA", rules.rec_line(row))

    def test_moi_ctck_chi_tinh_bao_cao_moi_nhat(self):
        row = self.rows([{"firm": "HSC", "type": "SELL", "targetPrice": 80, "reportDate": "2026-11-12"},
                         {"firm": "HSC", "type": "BUY", "targetPrice": 150, "reportDate": "2026-10-20"},
                         {"firm": "VCI", "type": "ACCUMULATE", "targetPrice": 100, "reportDate": "2026-11-01"}])[0]
        self.assertEqual((row["so"], row["phan_bo"], row["muc_tieu"]), (2, [("Mua", 1), ("Bán", 1)], 90_000))

    def test_loai_khuyen_nghi_duoc_gom(self):
        reports = [{"firm": f"F{i}", "type": t, "targetPrice": 100} for i, t in
                   enumerate(("STRONG_BUY", "OUTPERFORM", "NEUTRAL", "REDUCE"))]
        self.assertEqual(self.rows(reports)[0]["phan_bo"], [("Mua", 2), ("Giữ", 1), ("Bán", 1)])


class NhanDinhTuGui(unittest.TestCase):
    def setUp(self):
        h.reset()
        self.real = ai_client.chat
        self.addCleanup(lambda: setattr(ai_client, "chat", self.real))
        self.seen = []

        def fake(system, text, **kw):
            self.seen.append((system, text))
            return "🔥 Thép +1,0% (110 tỷ)\n🎯 AAA +4,0%: 2 CTCK khuyến nghị Mua\n⚠️ AAA giảm mạnh\n⚠️ Ngành thép chững lại", "m"

        ai_client.chat = fake

    def test_ai_chi_nhan_so_lieu_nganh(self):
        text = ai_service.ai_input(sample(), sectors_only=True)
        self.assertIn("Thép +1,0%", text)
        for banned in ("AAA", "BBB", "KHUYẾN NGHỊ", "TIN (", "MÃ GTGD"):
            self.assertNotIn(banned, text)

    def test_tu_gui_bo_dong_nhac_ma_va_khuyen_nghi(self):
        lines = ai_service.ai_lines(sample(), auto=True)
        self.assertEqual(lines, ["🔥 Thép +1,0% (110 tỷ)", "⚠️ Ngành thép chững lại"])
        self.assertNotIn("mã", self.seen[0][0].lower().split("không nhắc")[0])  # lời dặn AI không có yêu cầu nêu mã
        self.assertNotIn("🎯", self.seen[0][0])

    def test_hoi_thi_van_co_ma(self):
        lines = ai_service.ai_lines(sample())
        self.assertIn("🎯 AAA +4,0%: 2 CTCK khuyến nghị Mua", lines)

    def test_ban_nhan_dinh_co_chan_tin_va_khong_ma_khi_tu_gui(self):
        ai_client.chat = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bận"))  # không có AI: bản số liệu
        with redirect_stderr(io.StringIO()):
            auto, _ = analysis.brief(NOW, sample(), auto=True)
            asked, _ = analysis.brief(NOW, sample())
        self.assertIn(rules.DISCLAIMER, auto)
        self.assertNotIn("AAA", auto)
        self.assertNotIn("CTCK", auto)
        self.assertIn(rules.DISCLAIMER, asked)
        self.assertIn("🎯 AAA", asked)


class VnIndexHaiChieu(unittest.TestCase):
    T = [1763078400, int(datetime(2026, 11, 16, tzinfo=VN_TZ).timestamp()) + 36000]

    def test_giam_roi_hoi_deu_bao(self):
        state = {}
        self.assertEqual(alert_rules.index_alert(state, NOW, self.T, [1000.0, 984.0])[1], True)  # −1,6%
        self.assertEqual(alert_rules.index_alert(state, NOW, self.T, [1000.0, 980.0])[1], False)  # −2,0%: chưa đủ 1,5% từ lần báo
        self.assertEqual(alert_rules.index_alert(state, NOW, self.T, [1000.0, 1016.0])[1], True)  # hồi +1,6%
        self.assertEqual(alert_rules.index_alert(state, NOW, self.T, [1000.0, 1017.0])[1], False)

    def test_sang_ngay_moi_tinh_lai(self):
        state = {}
        alert_rules.index_alert(state, NOW, self.T, [1000.0, 1020.0])
        t2 = [self.T[0], self.T[1] + 86400]
        self.assertTrue(alert_rules.index_alert(state, NOW + timedelta(days=1), t2, [1000.0, 1020.0])[1])


class TinTuKhoa(unittest.TestCase):
    def feed(self, count):
        xml = "<c>" + "".join(f"<item><title>Lãi suất {i}</title><link>http://x/{i}</link></item>" for i in range(count)) + "</c>"

        def items(url, n):
            if "tuoitre" in url or "vnexpress" in url:
                raise RuntimeError("down")  # chỉ một nguồn trả tin
            return ET.fromstring(xml).findall("item")

        return items

    def test_qua_5_tin_gom_va_chi_danh_dau_tin_da_gui(self):
        state = {}
        with mock.patch("infrastructure.marketdata.feed_items", self.feed(8)), redirect_stderr(io.StringIO()):
            alerts, note = checks.check_news(state, NOW, ["lãi suất"])
            news = [a for a in alerts if a["kind"] == "news"]
            self.assertEqual(len(news), 5)
            self.assertEqual([a for a in alerts if a["kind"] == "news_more"], [{"kind": "news_more", "count": 3}])
            self.assertEqual(len(state["news_seen"]), 5)  # 3 tin chưa gửi chưa bị coi là đã báo
            self.assertIn("còn 3", note)
            alerts2, _ = checks.check_news(state, NOW, ["lãi suất"])  # lần sau: 3 tin còn lại
        self.assertEqual(len([a for a in alerts2 if a["kind"] == "news"]), 3)
        self.assertFalse([a for a in alerts2 if a["kind"] == "news_more"])

    def test_chu_dong_tin_khac(self):
        self.assertIn("+3 tin khác", alert_view.alert_text({"kind": "news_more", "count": 3}))


class VangKhongBangKhong(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 16, 10)

    def value(self):
        with mock.patch("services.taisan.valuation.prices", lambda kind, codes, fresh=False: ({}, None, True)):
            v = valuation.valuation(date(2026, 11, 16))
        return v, [r for r in v["rows"] if r[0] == "vang"]

    def test_dung_gia_sjc_gan_nhat_da_luu(self):
        gold_repo.add(GoldLot("sjc", 0.5, 130.0, "2026-09-01"))
        from infrastructure import kho
        from repositories import keys
        kho.put(keys.GOLD_HISTORY, {"2026-11-10": 150.0, "2026-11-14": 152.0})
        v, rows = self.value()
        self.assertEqual(rows[0][3], 0.5 * 152.0 * 1e6)
        self.assertTrue(any("ngày 14/11" in n for n in v["notes"]))

    def test_khong_co_gia_luu_thi_dung_gia_von(self):
        gold_repo.add(GoldLot("nhan", 0.2, 125.0, "2026-10-01"))
        v, rows = self.value()
        self.assertEqual(rows[0][3], 0.2 * 125.0 * 1e6)
        self.assertTrue(any("giá vốn" in n for n in v["notes"]))

    def test_khong_gia_khong_von_noi_that(self):
        gold_repo.add(GoldLot("nhan", 0.2, None, "2026-10-01"))
        v, rows = self.value()
        self.assertEqual(rows[0][3], 0)
        self.assertTrue(any("chưa tính được" in n for n in v["notes"]))


if __name__ == "__main__":
    unittest.main()

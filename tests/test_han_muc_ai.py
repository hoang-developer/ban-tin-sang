"""Bộ đếm lượt AI và hạ bậc theo hạn mức (domain/troly/budget.py, repositories/troly/usage.py, services/troly/budget.py,
docs/thiet-ke-planner.md mục 7)."""
import io
import json
import os
import unittest
import urllib.error
import urllib.request

from tests import harness as h

from domain.troly import budget
from infrastructure import ai, clock
from repositories import keys
from repositories.troly import usage
from services.troly import budget as budget_service

chat = h.REAL_AI_CHAT


class Bac(unittest.TestCase):
    def test_bac_theo_ty_le(self):
        self.assertEqual([budget.level(n, 50) for n in (0, 29, 30, 39, 40, 47, 48, 50, 80)], [0, 0, 1, 1, 2, 2, 3, 3, 3])

    def test_viec_nao_con_duoc_goi_o_bac_nao(self):
        self.assertTrue(all(budget.allows(u, 0) for u in budget.MAX_LEVEL))
        self.assertEqual({u for u in budget.MAX_LEVEL if budget.allows(u, 1)},
                         {"hieu", "anh", "xep_nhom", "loc", "ke_hoach"})
        self.assertEqual({u for u in budget.MAX_LEVEL if budget.allows(u, 2)}, {"hieu", "anh"})
        self.assertFalse(any(budget.allows(u, 3) for u in budget.MAX_LEVEL))

    def test_viec_la_tinh_nhu_ghi_so(self):
        self.assertTrue(budget.allows("la", 2))
        self.assertFalse(budget.allows("la", 3))

    def test_cau_bao_chi_co_khi_ha_bac(self):
        self.assertEqual(budget.notice(0), "")
        self.assertTrue(all(budget.notice(n) for n in (1, 2, 3)))


class Dem(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)
        self.saved = os.environ.pop("AI_DAILY_LIMIT", None)
        self.addCleanup(self.restore)

    def restore(self):
        os.environ.pop("AI_DAILY_LIMIT", None)
        if self.saved is not None:
            os.environ["AI_DAILY_LIMIT"] = self.saved

    def use(self, n, at=None):
        h.STORE[keys.ai_calls(usage.quota_day(at or clock.now_vn()))] = str(n)

    def test_ngay_han_muc_lui_15_gio(self):
        self.assertEqual(usage.quota_day(h.CLOCK["now"].replace(hour=14)), "2026-11-19")
        self.assertEqual(usage.quota_day(h.CLOCK["now"].replace(hour=16)), "2026-11-20")

    def test_dem_luot_va_het_luot(self):
        usage.record(clock.now_vn())
        usage.record(clock.now_vn())
        usage.record_limit_hit(clock.now_vn())
        self.assertEqual((usage.used(clock.now_vn()), usage.limit_hits(clock.now_vn())), (2, 1))
        self.assertIn("đã gọi AI 2/50 lượt hôm nay (bậc 0), nhà cung cấp báo hết lượt 1 lần", budget_service.status_text())

    def test_han_muc_doi_bang_bien_moi_truong(self):
        os.environ["AI_DAILY_LIMIT"] = "100"
        self.use(59)
        self.assertEqual(budget_service.level(), 0)
        os.environ["AI_DAILY_LIMIT"] = "xyz"
        self.assertEqual(ai.daily_limit(), 50)

    def test_luot_ai_gia_duoc_dem(self):
        h.job("mua 2 chỉ vàng", {"viec": "khac"})
        h.say("mua 2 chỉ vàng")
        self.assertEqual(usage.used(clock.now_vn()), 1)

    def test_bac_1_tat_xa_giao_nhung_van_noi_ra(self):
        h.plan("chào bot", {"y_dinh": "tro_chuyen", "kieu": "xa_giao", "cau": "Chào bạn!"})
        self.use(30)
        text, _ = h.say("chào bot")
        self.assertNotIn("Chào bạn!", text)
        self.assertIn("AI hôm nay đã dùng nhiều", text)
        self.assertIn("vẫn ghi chi tiêu", text)

    def test_bac_0_xa_giao_binh_thuong(self):
        h.plan("chào bot", {"y_dinh": "tro_chuyen", "kieu": "xa_giao", "cau": "Chào bạn!"})
        self.use(28)  # lượt kế hoạch tính thêm một: 29/50 vẫn dưới 60%
        text, _ = h.say("chào bot")
        self.assertIn("Chào bạn!", text)

    def test_bac_1_luot_2_dung_cau_mau(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}], "chu_de": "no"})
        h.compose("còn nợ bao nhiêu", "Bạn còn nợ rất nhiều.")
        self.use(31)
        text, _ = h.say("còn nợ bao nhiêu")
        self.assertNotIn("rất nhiều", text)
        self.assertIn("AI hôm nay đã dùng nhiều", text)
        self.assertEqual(len([c for c in h.AI.calls if h.COMPOSE_MARK in c[0]]), 0)

    def test_bac_2_planner_tat_nhung_ghi_so_con_hieu(self):
        h.plan("bitcoin giá bao nhiêu", {"y_dinh": "ngoai_pham_vi"})
        h.job("nạp 2tr vào quỹ dự phòng", {"viec": "du_phong", "tien": 2_000_000})
        self.use(41)
        text, _ = h.say("bitcoin giá bao nhiêu")
        self.assertIn("AI hôm nay còn ít lượt", text)
        self.assertEqual([c for c in h.AI.calls if h.PLAN_MARK in c[0]], [])
        h.say("nạp 2tr vào quỹ dự phòng")
        self.assertEqual(len([c for c in h.AI.calls if h.JOB_MARK in c[0]]), 1)

    def test_bac_3_khong_goi_ai(self):
        h.job("nạp 2tr vào quỹ dự phòng", {"viec": "du_phong", "tien": 2_000_000})
        self.use(48)
        text, _ = h.say("nạp 2tr vào quỹ dự phòng")
        self.assertEqual(h.AI.calls, [])
        self.assertIn("AI hôm nay hết lượt", text)


class MayKhach(unittest.TestCase):
    """ai.chat thật (mạng giả): móc đếm, móc chặn, lỗi 429."""

    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in ("GEMINI_API_KEY", "AI_API_KEY", "GEMINI_MODEL")}
        os.environ["GEMINI_API_KEY"] = "k"
        os.environ["GEMINI_MODEL"] = "m1,m2"
        self.real_open, self.real_hooks = urllib.request.urlopen, (ai.gate, ai.on_result)
        self.events, self.mode = [], "ok"
        urllib.request.urlopen = self.fake
        ai.gate = lambda use: self.events.append(("gate", use))
        ai.on_result = lambda r: self.events.append(("dem", r))
        self.addCleanup(self.restore)

    def restore(self):
        urllib.request.urlopen = self.real_open
        ai.gate, ai.on_result = self.real_hooks
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def fake(self, req, timeout=None):
        if self.mode == "429":
            raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO(b'{"error":{"message":"het"}}'))
        body = json.dumps({"choices": [{"message": {"content": "xong"}}], "model": "m1"}).encode()

        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return R(body)

    def test_thanh_cong_duoc_dem_mot_lan(self):
        chat("s", "u", use="anh")
        self.assertEqual(self.events, [("gate", "anh"), ("dem", "ok")])

    def test_mac_dinh_la_viec_ghi_so(self):
        chat("s", "u")
        self.assertEqual(self.events[0], ("gate", "hieu"))

    def test_gate_tu_choi_thi_khong_goi_mang(self):
        def refuse(use):
            raise RuntimeError(budget.refusal(use, 3))
        ai.gate = refuse
        with self.assertRaises(RuntimeError) as ctx:
            chat("s", "u", use="soan")
        self.assertTrue(budget.is_refusal(ctx.exception))
        self.assertEqual(self.events, [])

    def test_loi_429_duoc_dem_rieng(self):
        self.mode = "429"
        with self.assertRaises(RuntimeError):
            chat("s", "u")
        self.assertEqual([e for e in self.events if e[0] == "dem"], [("dem", "429"), ("dem", "429")])  # hai model đều báo hết lượt

    def test_dem_hong_khong_lam_hong_lan_goi(self):
        def boom(result):
            raise ValueError("kho hỏng")
        ai.on_result = boom
        self.assertEqual(chat("s", "u")[0], "xong")


if __name__ == "__main__":
    unittest.main()

"""Bộ đo bot hiểu câu (interface/danhgia): đủ ~360 câu, đúng khuôn, chấm điểm lượt 1 của planner. Không gọi AI thật."""
import io
import json
import os
import unittest
import urllib.request

from tests import harness as h

from domain.troly import planner as planner_rules
from infrastructure import ai as ai_client
from interface.danhgia import fixtures
from interface.danhgia import benchmark as danhgia
from interface.danhgia import questions
from repositories import keys
from services.troly import tools
from tests.data.dinh_tuyen import CASES

REAL_CHAT = h.REAL_AI_CHAT


class DuCau(unittest.TestCase):
    def test_tong_so_cau_khoang_300(self):
        total = len(questions.CAU) + len(questions.PLANNER) + len(CASES)
        self.assertGreaterEqual(total, 300, total)

    def test_bo_planner_dung_khuon(self):
        seen = set()
        for case in questions.PLANNER:
            group, text, want = case[:3]
            self.assertTrue(group.startswith("pl_"), case)
            self.assertNotIn((text, tuple(case[3]) if len(case) > 3 else ()), seen, f"câu trùng: {text}")
            seen.add((text, tuple(case[3]) if len(case) > 3 else ()))
            self.assertIn(want["y_dinh"], planner_rules.INTENTS, case)
            for name, params in want.get("cong_cu", []):
                self.assertIn(name, tools.TOOLS, case)
                self.assertTrue(set(params) <= set(tools.TOOLS[name]["tham_so"]), case)
            if want["y_dinh"] == "hoi_so":
                self.assertTrue(want["cong_cu"], case)
                self.assertLessEqual(len(want["cong_cu"]), planner_rules.MAX_TOOLS, case)
            else:
                self.assertNotIn("cong_cu", want, case)
            if want["y_dinh"] == "tro_chuyen":
                self.assertIn(want["kieu"], ("xa_giao", "khai_niem"), case)

    def test_bo_planner_phu_cac_cong_cu_va_cac_y_dinh(self):
        used = {name for case in questions.PLANNER for name, _ in case[2].get("cong_cu", [])}
        self.assertEqual(used, set(tools.TOOLS))  # mỗi công cụ có ít nhất một ca (quy tắc thêm công cụ ở thiết kế mục 4)
        self.assertEqual({case[2]["y_dinh"] for case in questions.PLANNER}, set(planner_rules.INTENTS))
        self.assertGreaterEqual(len({case[0] for case in questions.PLANNER}), 14)

    def test_cham_diem_planner(self):
        want = {"y_dinh": "hoi_so", "cong_cu": [("chi_theo_ky", {"ky": "thang"}), ("no", {})]}
        got = {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no", "tham_so": {}}, {"ten": "chi_theo_ky", "tham_so": {"ky": "thang", "x": 1}}]}
        self.assertTrue(danhgia.planner_matches(want, got))  # thứ tự không quan trọng, tham số thừa không sao
        self.assertFalse(danhgia.planner_matches(want, {**got, "cong_cu": got["cong_cu"][:1]}))  # thiếu công cụ
        self.assertFalse(danhgia.planner_matches({"y_dinh": "hoi_so", "cong_cu": [("no", {})]}, {"y_dinh": "hoi_so", "cong_cu": got["cong_cu"]}))  # thừa
        self.assertFalse(danhgia.planner_matches(want, {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no", "tham_so": {}},
                                                        {"ten": "chi_theo_ky", "tham_so": {"ky": "thang_truoc"}}]}))  # sai kỳ
        self.assertTrue(danhgia.planner_matches({"y_dinh": "tro_chuyen", "kieu": "xa_giao"}, {"y_dinh": "tro_chuyen", "kieu": "xa_giao", "cong_cu": []}))
        self.assertFalse(danhgia.planner_matches({"y_dinh": "tro_chuyen", "kieu": "xa_giao"}, {"y_dinh": "tro_chuyen", "kieu": "khai_niem", "cong_cu": []}))
        self.assertFalse(danhgia.planner_matches({"y_dinh": "hoi_lai"}, {"y_dinh": "ngoai_pham_vi", "cong_cu": []}))


class ChayVoiAIGia(unittest.TestCase):
    def setUp(self):
        h.reset()
        self.saved = os.environ.get("GEMINI_BENCH_KEY")
        os.environ["GEMINI_BENCH_KEY"] = "khoa-do"
        self.addCleanup(self.restore)

    def restore(self):
        os.environ.pop("GEMINI_BENCH_KEY", None)
        if self.saved is not None:
            os.environ["GEMINI_BENCH_KEY"] = self.saved

    def test_plan_planner_dung_bo_canh_va_khong_gui_du_lieu_ca_nhan(self):
        h.AI.replies[(h.PLAN_MARK, "còn tháng trước thì sao")] = {
            "y_dinh": "hoi_so", "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang_truoc"}}]}
        got = danhgia.plan_planner("còn tháng trước thì sao", ["hoi_so / chi_tieu: chi_theo_ky(ky=thang)"])
        self.assertTrue(danhgia.planner_matches({"y_dinh": "hoi_so", "cong_cu": [("chi_theo_ky", {"ky": "thang_truoc"})]}, got))
        system, text = h.AI.calls[-1]
        self.assertIn("chi_theo_ky(ky=thang)", system)
        self.assertEqual(text, "còn tháng trước thì sao")

    def test_run_planner_cham_mot_doan(self):
        for case in questions.PLANNER[:3]:
            h.AI.replies[(h.PLAN_MARK, case[1])] = {"y_dinh": "hoi_so", "cong_cu": [{"ten": c[0], "tham_so": c[1]} for c in case[2]["cong_cu"]]}
        out = danhgia.run_planner(0, 3)
        self.assertIn("TONG\t3/3", out)

    def test_run_planner_ai_loi_la_sai_khong_dung_lai(self):
        out = danhgia.run_planner(0, 2)  # AI giả báo bận
        self.assertIn("TONG\t0/2", out)
        self.assertIn("SAI", out)

    def test_page_chon_bo_do(self):
        self.assertIn("câu 0–", danhgia.page({"bo": ["pl"], "n": ["1"]}))
        self.assertIn(f"/ {len(questions.CAU)}", danhgia.page({"n": ["1"]}))


class KhoaDoRieng(unittest.TestCase):
    """Bộ đo dùng khóa Gemini riêng (GEMINI_BENCH_KEY): không đụng khóa, hạn mức hay bộ đếm của bot đang chạy."""
    ENV = ("GEMINI_API_KEY", "AI_API_KEY", "GEMINI_BENCH_KEY", "GEMINI_MODEL")

    def setUp(self):
        h.reset()
        self.saved = {k: os.environ.pop(k, None) for k in self.ENV}
        self.real_open, self.real_hooks = urllib.request.urlopen, (ai_client.gate, ai_client.on_result)
        self.sent, self.events = [], []
        urllib.request.urlopen = self.fake
        ai_client.gate = lambda use: self.events.append(("gate", use))
        ai_client.on_result = lambda r: self.events.append(("dem", r))
        self.addCleanup(self.restore)

    def restore(self):
        urllib.request.urlopen = self.real_open
        ai_client.gate, ai_client.on_result = self.real_hooks
        for k in self.ENV:
            os.environ.pop(k, None)
            if self.saved[k] is not None:
                os.environ[k] = self.saved[k]

    def fake(self, req, timeout=None):
        self.sent.append((req.full_url.split("/")[2], req.headers.get("Authorization")))
        body = json.dumps({"choices": [{"message": {"content": "{}"}}], "model": "m"}).encode()

        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return R(body)

    def test_ai_bench_dung_khoa_do_va_khong_dem(self):
        os.environ.update({"GEMINI_API_KEY": "khoa-bot", "AI_API_KEY": "khoa-or", "GEMINI_BENCH_KEY": "khoa-do", "GEMINI_MODEL": "m1"})
        with ai_client.bench():
            self.assertEqual(ai_client.key(), "khoa-do")
            REAL_CHAT("s", "u")
        self.assertEqual(self.sent, [("generativelanguage.googleapis.com", "Bearer khoa-do")])
        self.assertEqual(self.events, [])  # không qua bộ chặn, không đếm vào hạn mức của bot
        REAL_CHAT("s", "u")
        self.assertEqual(self.sent[-1][1], "Bearer khoa-bot")  # ra khỏi khối: lại dùng khóa của bot
        self.assertEqual([e[0] for e in self.events], ["gate", "dem"])

    def test_khong_co_khoa_do_thi_khong_bao_gio_dung_khoa_bot(self):
        os.environ.update({"GEMINI_API_KEY": "khoa-bot", "AI_API_KEY": "khoa-or"})
        with ai_client.bench():
            self.assertFalse(ai_client.key())
            with self.assertRaises(RuntimeError):
                REAL_CHAT("s", "u")
        self.assertEqual(self.sent, [])

    def test_trang_do_tu_choi_khi_thieu_khoa_do(self):
        os.environ["GEMINI_API_KEY"] = "khoa-bot"
        for query in ({"n": ["1"]}, {"bo": ["pl"], "n": ["1"]}):
            self.assertEqual(danhgia.page(query), danhgia.NO_BENCH_KEY)
        self.assertEqual(h.AI.calls, [])

    def test_xoay_vong_qua_ca_bo(self):
        os.environ["GEMINI_BENCH_KEY"] = "khoa-do"
        total = len(questions.PLANNER)
        out = danhgia.page({"bo": ["pl"], "xoay": ["1"], "n": ["10"]})
        self.assertIn("Lát kế tiếp bắt đầu ở câu 10", out)
        out = danhgia.page({"bo": ["pl"], "xoay": ["1"], "n": ["10"]})
        self.assertIn(f"câu 10–19 / {total}", out)
        self.assertIn("Lát kế tiếp bắt đầu ở câu 20", out)
        h.STORE[keys.benchmark_cursor("pl")] = str(total - 5)
        out = danhgia.page({"bo": ["pl"], "xoay": ["1"], "n": ["10"]})  # còn 5 câu cuối: hết bộ thì quay về đầu
        self.assertIn("Lát kế tiếp bắt đầu ở câu 0", out)
        self.assertEqual(h.STORE[keys.benchmark_cursor("pl")], "0")

    def test_ghi_in_dong_fixture_dung_khuon(self):
        os.environ["GEMINI_BENCH_KEY"] = "khoa-do"
        case = questions.PLANNER[0]
        raw = json.dumps({"y_dinh": "hoi_so", "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang"}}], "chu_de": "chi_tieu"}, ensure_ascii=False)
        h.AI.replies[(h.PLAN_MARK, case[1])] = raw
        out = danhgia.page({"bo": ["pl"], "n": ["1"], "ghi": ["1"]})
        line = next(x for x in out.splitlines() if x.startswith("FIXTURE\t"))
        entry = json.loads(line.split("\t", 1)[1])
        self.assertEqual(entry, {"khoa": case[1], "nguon": "gemini", "tra_loi": raw})
        self.assertEqual(entry["khoa"], fixtures.key(case[1], None))


if __name__ == "__main__":
    unittest.main()

"""Bộ đo bot hiểu câu (interface/danhgia): đủ ~360 câu, đúng khuôn, chấm điểm lượt 1 của planner. Không gọi AI thật."""
import unittest

from tests import harness as h

from domain.troly import planner as planner_rules
from interface.danhgia import benchmark as danhgia
from interface.danhgia import questions
from services.troly import tools
from tests.data.dinh_tuyen import CASES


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
        self.assertIn("/ 113", danhgia.page({"n": ["1"]}))


if __name__ == "__main__":
    unittest.main()

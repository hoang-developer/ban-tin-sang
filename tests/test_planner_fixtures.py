"""Phát lại câu trả lời AI ghi sẵn (tests/data/planner_fixtures.json) cho 125 câu planner: chạy cả đường `bot.respond` mà không tốn lượt Gemini.

File fixture có hai loại nguồn: "tay" (câu trả lời lý tưởng dựng từ mong đợi, interface/danhgia/fixtures.golden) và "gemini" (câu AI thật trả,
ghi ở PR 4.3). Test kiểm: (1) mọi câu của bộ planner có fixture, (2) mỗi fixture đọc được và đúng mong đợi, (3) phát lại qua bot cho đường đi
đã ghi (planner hay luật), kết quả đúng ý định, planner không ghi gì ngoài trí nhớ và bộ đếm.

Cập nhật file khi thêm câu hỏi vào bộ planner: `GHI_FIXTURE=1 python -m unittest tests.test_planner_fixtures` (thêm câu mới nguồn "tay", tính lại
đường đi; giữ nguyên câu nguồn "gemini")."""
import json
import os
import unittest
from pathlib import Path

from tests import harness as h
from tests.test_dongtien import set_main

from domain.luong.salary import Salary
from domain.troly import planner as planner_rules
from interface.danhgia import benchmark as danhgia
from interface.danhgia import fixtures as fx
from interface.danhgia import questions
from repositories.luong import salary as salary_repo
from repositories.troly import memory as memory_repo
from services.no import debt as debt_service
from services.troly import tools

PATH = Path(__file__).parent / "data" / "planner_fixtures.json"
ALLOWED = ("chitieu:nho:", "chitieu:ai:", "chitieu:bam:", "chitieu:capnhat:", "chitieu:the:")


def seed(case):
    h.reset()
    h.at(2026, 11, 20, 10)
    set_main(30_000_000)
    salary_repo.save(Salary(5, 19_000_000))
    debt_service.declare("chú Tư 10tr, trả 2tr/tháng, không lãi", h.CLOCK["now"].date())
    h.say("phở 50k")
    h.say("cà phê 35k")
    h.AI.calls.clear()
    for label in (case[3] if len(case) > 3 else []):
        intent, topic, used = fx.parse_label(label)
        memory_repo.remember(h.CHAT, intent, topic, used, h.CLOCK["now"])


def replay(case, raw):
    """Chạy một câu với câu trả lời lượt 1 `raw` (chuỗi). (chữ trả lời, các nút, đường đi, khóa kho đổi, công cụ đã chạy)."""
    seed(case)
    before = dict(h.STORE)
    h.AI.replies[(h.PLAN_MARK, case[1])] = raw
    reply, buttons = h.say(case[1])
    route = "plan" if any(h.PLAN_MARK in system for system, _ in h.AI.calls) else "luat"
    changed = {k for k in set(before) | set(h.STORE) if before.get(k) != h.STORE.get(k)}
    memory = json.loads(h.STORE.get(f"chitieu:nho:{h.CHAT}", "{}")).get("luot", [])
    return reply, buttons, route, changed, [c["ten"] for c in (memory[-1]["cong_cu"] if memory else [])]


def load():
    return json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else {"phien_ban": 1, "ca": []}


def regenerate():
    """Thêm fixture "tay" cho câu mới, tính lại đường đi của mọi câu."""
    kept = {e["khoa"]: e for e in load()["ca"]}
    out = []
    for case in questions.PLANNER:
        key = fx.key(case[1], case[3] if len(case) > 3 else None)
        entry = kept.get(key) or fx.entry(case, json.dumps(fx.golden(case), ensure_ascii=False), "tay")
        entry["duong"] = replay(case, entry["tra_loi"])[2]
        out.append(entry)
    PATH.write_text(json.dumps({"phien_ban": 1, "ca": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if os.environ.get("GHI_FIXTURE"):
    regenerate()


class FixturePlanner(unittest.TestCase):
    def setUp(self):
        self.entries = {e["khoa"]: e for e in load()["ca"]}

    def cases(self):
        for case in questions.PLANNER:
            yield case, self.entries.get(fx.key(case[1], case[3] if len(case) > 3 else None))

    def test_moi_cau_co_fixture(self):
        missing = [case[1] for case, e in self.cases() if e is None]
        self.assertEqual(missing, [], "thiếu fixture: chạy GHI_FIXTURE=1 python -m unittest tests.test_planner_fixtures")
        self.assertEqual(len(self.entries), len(questions.PLANNER), "fixture thừa (câu đã bỏ khỏi bộ planner)")

    def test_fixture_tay_dung_mong_doi_va_duoc_chap_nhan(self):
        for case, e in self.cases():
            if e["nguon"] != "tay":
                continue
            plan = planner_rules.read(json.loads(e["tra_loi"]))
            self.assertIsNotNone(plan, case[1])
            self.assertTrue(danhgia.planner_matches(case[2], plan), case[1])
            for item in plan["cong_cu"]:  # tên và tham số công cụ qua danh sách trắng như khi chạy thật
                self.assertIsNotNone(tools.check_params(tools.TOOLS[item["ten"]]["tham_so"], item["tham_so"]), case[1])

    def test_phat_lai_qua_bot(self):
        wrong = []
        for case, e in self.cases():
            reply, buttons, route, changed, ran = replay(case, e["tra_loi"])
            want = case[2]
            if route != e["duong"]:
                wrong.append(f"{case[1]!r}: đường {route}, fixture ghi {e['duong']}")
                continue
            if route == "luat":
                if not reply:
                    wrong.append(f"{case[1]!r}: bot không trả lời")
                continue
            bad = {k for k in changed if not k.startswith(ALLOWED)}
            if bad:
                wrong.append(f"{case[1]!r}: planner đổi kho {sorted(bad)}")
            intent = want["y_dinh"]
            if intent == "hoi_so":
                if not reply.startswith("💬") or sorted(ran) != sorted(n for n, _ in want["cong_cu"]):
                    wrong.append(f"{case[1]!r}: hỏi số liệu, đã chạy {ran}, trả {reply[:50]!r}")
            elif intent == "tro_chuyen":
                if not reply.startswith("💬") or ("không phải khuyến nghị đầu tư" in reply) != (want["kieu"] == "khai_niem"):
                    wrong.append(f"{case[1]!r}: trò chuyện {want['kieu']}: {reply[:60]!r}")
            elif intent == "hoi_lai":
                if not reply.startswith("🤔") or "m:tien" not in buttons:
                    wrong.append(f"{case[1]!r}: hỏi lại: {reply[:60]!r}")
            elif intent == "ngoai_pham_vi" and "chưa trả lời được" not in reply:
                wrong.append(f"{case[1]!r}: ngoài phạm vi: {reply[:60]!r}")
        self.assertEqual(wrong, [], "\n" + "\n".join(wrong))

    def test_phan_bo_duong_di(self):
        routes = [e["duong"] for _, e in self.cases() if e]
        self.assertGreaterEqual(routes.count("plan"), 70)  # phần lớn câu của bộ đo thật sự đi qua planner
        # câu hỏi về chi tiêu đã ghi được luật trả lời trước (không tốn lượt AI): không phải lỗi
        self.assertGreaterEqual(routes.count("luat"), 1)


if __name__ == "__main__":
    unittest.main()

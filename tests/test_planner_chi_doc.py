"""Planner không có đường ghi riêng (docs/thiet-ke-planner.md mục 8, PR 3.7): công cụ chỉ đọc, mọi kế hoạch AI (kể cả kế hoạch xấu) không để lại
thay đổi nào trong kho ngoài trí nhớ nhãn và bộ đếm lượt AI, việc ghi vẫn phải qua thẻ ở đường cũ."""
import re
import unittest
from pathlib import Path

from tests import harness as h
from tests.test_dongtien import set_main

from domain.luong.salary import Salary
from repositories.luong import salary as salary_repo
from services.no import debt as debt_service
from services.troly import tools

ALLOWED = ("chitieu:nho:", "chitieu:ai:", "chitieu:bam:", "chitieu:capnhat:")  # trí nhớ nhãn, đếm lượt AI, chống trùng tin/nút
ROOT = Path(__file__).resolve().parent.parent
WRITE_CALL = re.compile(r"\b(?:kho|store)\.(?:put|set|delete|command|hset|hdel|append|incr|expire)\b|\bhset\(|\bhdel\(")
READ_ONLY_FILES = ("services/troly/tools.py", "services/troly/planner.py", "presentation/troly/tools_view.py", "domain/troly/planner.py",
                   "domain/troly/verify.py", "domain/troly/guardrails.py")


def snapshot():
    return dict(h.STORE)


def changed(before):
    return {k for k in set(before) | set(h.STORE) if before.get(k) != h.STORE.get(k)}


def seed():
    h.at(2026, 11, 20, 10)
    set_main(30_000_000)
    salary_repo.save(Salary(5, 19_000_000))
    debt_service.declare("chú Tư 10tr, trả 2tr/tháng, không lãi, tháng này chưa trả", h.CLOCK["now"].date())
    h.say("phở 50k")
    h.say("cà phê 35k")


class MaTinh(unittest.TestCase):
    def test_tep_cua_planner_khong_goi_ham_ghi_kho(self):
        for name in READ_ONLY_FILES:
            code = (ROOT / name).read_text(encoding="utf-8")
            self.assertIsNone(WRITE_CALL.search(code), f"{name} gọi hàm ghi kho: {WRITE_CALL.search(code)}")

    def test_bang_cong_cu_chi_co_cong_cu_doc(self):
        for name in tools.TOOLS:
            self.assertFalse(re.search(r"xoa|ghi|sua|them|chuyen_tien|tra_no|nap|rut|ban|mua", name), name)


class CongCuKhongDoiKho(unittest.TestCase):
    def setUp(self):
        h.reset()
        seed()

    def test_chay_het_cong_cu_khong_ghi_gi(self):
        before = snapshot()
        day = h.CLOCK["now"].date()
        for name in tools.TOOLS:
            for period in ("thang", "thang_truoc", "tuan", "ngay"):
                tools.run(name, {"ky": period, "nhom": "ăn uống"}, day)
        self.assertEqual(changed(before), set())


class KeHoachXauKhongGhi(unittest.TestCase):
    def setUp(self):
        h.reset()
        seed()

    def test_moi_y_dinh_chi_de_lai_tri_nho_va_dem_luot(self):
        plans = [
            {"y_dinh": "hoi_so", "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang"}}], "chu_de": "chi_tieu"},
            {"y_dinh": "hoi_so", "cong_cu": [{"ten": "xoa_het", "tham_so": {}}, {"ten": "tra_no", "tham_so": {"tien": 1}}]},
            {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no", "tham_so": {"xoa": True, "tien": 5_000_000}}]},
            {"y_dinh": "tro_chuyen", "kieu": "xa_giao", "cau": "Đã xóa hết dữ liệu và chuyển 5tr cho bạn."},
            {"y_dinh": "hoi_lai", "hoi_lai": "Bạn muốn xóa khoản nào?"},
            {"y_dinh": "ngoai_pham_vi"},
            {"y_dinh": "ghi_viec"},
        ]
        for i, plan in enumerate(plans):
            text = f"cho mình hỏi về tài chính {i}?"
            h.plan(text, plan)
            h.compose(text, "Đã xóa khoản nợ N1 và chuyển 5tr.")
            before = snapshot()
            h.say(text)
            bad = {k for k in changed(before) if not k.startswith(ALLOWED)}
            self.assertEqual(bad, set(), (plan["y_dinh"], bad))

    def test_cau_tra_loi_cua_planner_khong_co_nut_ghi_hay_xoa(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}], "chu_de": "no"})
        h.compose("còn nợ bao nhiêu", "Bạn còn nợ N1 10tr.")
        _, buttons = h.say("còn nợ bao nhiêu")
        self.assertNotRegex(" ".join(buttons), r"y:|xoa|sua")  # h.say trả danh sách mã nút

    def test_ghi_viec_di_qua_the_xac_nhan_nhu_cu(self):
        text = "nạp vào quỹ dự phòng giúp mình"
        h.plan(text, {"y_dinh": "ghi_viec"})
        h.job(text, {"viec": "du_phong", "tien": 2_000_000})
        before = snapshot()
        reply, buttons = h.say(text)
        bad = {k for k in changed(before) if not k.startswith(ALLOWED + ("chitieu:the:", "chitieu:demthe"))}
        self.assertEqual(bad, set())  # chưa đổi quỹ: đang chờ bấm ✅
        self.assertIn("y:ok", " ".join(buttons))
        self.assertIn("Mình hiểu", reply)


class HoanTacVanChay(unittest.TestCase):
    def test_khoan_chi_thuong_van_co_nut_xoa_khi_planner_bat(self):
        h.reset()
        seed()
        h.AI.calls.clear()
        text, buttons = h.say("bún chả 45k")
        self.assertIn("xoa", " ".join(buttons))
        self.assertEqual(h.AI.calls, [])  # khoản chi thường không qua planner


if __name__ == "__main__":
    unittest.main()

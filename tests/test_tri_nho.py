"""Trí nhớ hội thoại ngắn (PR 3.2): chỉ nhãn, tối đa 6 lượt, hết hạn 30 phút, lệnh xóa trí nhớ."""
import unittest
from datetime import datetime, timedelta

from tests import harness as h

from domain.common.dates import VN_TZ
from domain.troly import memory as rules
from repositories import keys, store
from repositories.troly import memory as repo

NOW = datetime(2026, 11, 20, 10, 0, tzinfo=VN_TZ)


class Luat(unittest.TestCase):
    def test_luot_chuan_hoa_nhan(self):
        t = rules.turn("hoi_so", "chi_tieu", [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang", "ghi_chu": "x" * 80, "bad key": 1,
                                                                                  "n": 3, "co": True}}], NOW)
        self.assertEqual(t["cong_cu"], [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang", "n": 3}}])  # chữ dài, khóa lạ, bool: bỏ
        self.assertEqual(rules.turn("la", "la", None, NOW)["y_dinh"], "ngoai_pham_vi")
        self.assertEqual(rules.turn("hoi_so", "la", None, NOW)["chu_de"], "chung")
        self.assertEqual(len(rules.turn("hoi_so", "no", [{"ten": f"t{i}"} for i in range(9)], NOW)["cong_cu"]), rules.MAX_TOOLS)

    def test_giu_6_luot_gan_nhat(self):
        turns = []
        for i in range(9):
            turns = rules.add(turns, rules.turn("hoi_so", "no", [{"ten": f"t{i}"}], NOW + timedelta(minutes=i)), NOW + timedelta(minutes=i))
        self.assertEqual([t["cong_cu"][0]["ten"] for t in turns], [f"t{i}" for i in range(3, 9)])

    def test_het_han_30_phut_sau_luot_gan_nhat(self):
        turns = rules.add([], rules.turn("hoi_so", "no", [], NOW), NOW)
        self.assertEqual(len(rules.alive(turns, NOW + timedelta(minutes=30))), 1)
        self.assertEqual(rules.alive(turns, NOW + timedelta(minutes=31)), [])
        self.assertEqual(rules.alive([{"luc": "hỏng"}], NOW), [])
        newer = rules.add(turns, rules.turn("hoi_so", "no", [], NOW + timedelta(minutes=25)), NOW + timedelta(minutes=25))
        self.assertEqual(len(rules.alive(newer, NOW + timedelta(minutes=50))), 2)  # lượt mới gia hạn cả bộ nhớ

    def test_tom_tat_chi_co_nhan(self):
        turns = rules.add([], rules.turn("hoi_so", "chi_tieu", [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang"}}], NOW), NOW)
        self.assertEqual(rules.summary(turns, NOW), "- hoi_so / chi_tieu: chi_theo_ky(ky=thang)")
        self.assertEqual(rules.summary(turns, NOW + timedelta(hours=1)), "")


class Kho(unittest.TestCase):
    def setUp(self):
        h.reset()

    def test_ghi_doc_xoa(self):
        repo.remember(7, "hoi_so", "no", [], NOW)
        repo.remember(7, "tro_chuyen", "chung", [], NOW + timedelta(minutes=1))
        self.assertEqual([t["y_dinh"] for t in repo.load(7, NOW + timedelta(minutes=2))], ["hoi_so", "tro_chuyen"])
        self.assertEqual(repo.load(8, NOW), [])  # chat khác
        repo.clear(7)
        self.assertEqual(repo.load(7, NOW), [])

    def test_kho_loi_khong_lam_hong_tra_loi(self):
        real = store.get
        self.addCleanup(setattr, store, "get", real)
        store.get = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("kho lỗi"))
        repo.remember(7, "hoi_so", "no", [], NOW)  # không ném lỗi
        self.assertEqual(repo.load(7, NOW), [])


class TrenBot(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def memory(self):
        return repo.load(h.CHAT, h.CLOCK["now"])

    def test_cau_tra_loi_ghi_nhan_khong_ghi_chu(self):
        h.plan("lãi suất kép là gì", {"y_dinh": "tro_chuyen", "kieu": "khai_niem", "cau": "Lãi kép là lãi trên lãi."})
        h.say("lãi suất kép là gì")
        turns = self.memory()
        self.assertEqual([(t["y_dinh"], t["chu_de"]) for t in turns], [("tro_chuyen", "chung")])
        self.assertNotIn("lãi", str(store.get(keys.conversation_memory(h.CHAT))))  # không có chữ người dùng/AI

    def test_hoi_so_ghi_chu_de(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}], "chu_de": "no"})
        h.say("còn nợ bao nhiêu")
        turns = self.memory()
        self.assertEqual([(t["y_dinh"], t["chu_de"]) for t in turns], [("hoi_so", "no")])
        self.assertEqual(turns[0]["cong_cu"], [{"ten": "no", "tham_so": {}}])

    def test_lenh_xoa_tri_nho(self):
        h.plan("chào bot", {"y_dinh": "tro_chuyen", "kieu": "xa_giao", "cau": "Chào bạn!"})
        h.say("chào bot")
        self.assertEqual(len(self.memory()), 1)
        h.say("/menu")
        self.assertEqual(self.memory(), [])

    def test_ghi_chi_thuong_khong_qua_ai_nen_khong_ghi_nho(self):
        h.say("cà phê 35k")
        self.assertEqual(self.memory(), [])


if __name__ == "__main__":
    unittest.main()

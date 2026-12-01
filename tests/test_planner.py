"""Planner hai lượt (PR 3.4, docs/thiet-ke-planner.md): tin nào đi qua planner, đọc kế hoạch, che tên, bậc dự phòng, bộ nhớ nối tiếp."""
import unittest
from datetime import date

from tests import harness as h

from domain.troly import planner as rules
from infrastructure import ai as ai_client
from repositories.troly import memory as memory_repo
from services.no import debt as debt_service
from services.troly import planner as service

DAY = date(2026, 11, 20)


class Luat(unittest.TestCase):
    def test_tin_nao_di_qua_planner(self):
        cases = [("tôi còn nợ bao nhiêu", True, False, True, False, True),  # câu hỏi: luôn
                 ("bitcoin giá bao nhiêu", True, False, False, False, True),
                 ("chào bot", False, False, False, False, True),  # xã giao
                 ("lãi suất kép là gì", True, False, False, False, True),
                 ("mua vàng", False, False, True, False, False),  # từ khóa việc: ghi
                 ("cà phê 35k", False, True, False, False, False),  # có số tiền: ghi
                 ("trả chú Tư", False, False, False, True, False),  # tên khoản nợ: ghi
                 ("+ lương 20tr", False, True, False, False, False),
                 ("/menu", False, False, False, False, False),
                 ("a\nb", False, False, False, False, False),
                 ("", False, False, False, False, False)]
        for text, question, amount, trigger, names, want in cases:
            self.assertEqual(rules.applies(text, question, amount, trigger, names), want, text)

    def test_doc_ke_hoach(self):
        ok = rules.read({"y_dinh": "hoi_so", "chu_de": "no", "cong_cu": [{"ten": "no", "tham_so": {"x": 1}}, {"ten": ""}, "lạ"],
                         "khoa_la": 1})
        self.assertEqual(ok, {"y_dinh": "hoi_so", "chu_de": "no", "cong_cu": [{"ten": "no", "tham_so": {"x": 1}}], "hoi_lai": "",
                              "cau": "", "kieu": "xa_giao"})
        self.assertEqual(len(rules.read({"y_dinh": "hoi_so", "cong_cu": [{"ten": f"t{i}"} for i in range(8)]})["cong_cu"]), rules.MAX_TOOLS)
        self.assertEqual(rules.read({"y_dinh": "hoi_so", "chu_de": "la", "cong_cu": [{"ten": "no"}]})["chu_de"], "chung")
        self.assertEqual(rules.read({"y_dinh": "ghi_viec"})["y_dinh"], "ghi_viec")
        self.assertEqual(rules.read({"y_dinh": "tro_chuyen", "kieu": "khai_niem", "cau": "Lạm phát…"})["kieu"], "khai_niem")

    def test_ke_hoach_sai_luoc_do(self):
        for raw in (None, [], "x", {}, {"y_dinh": "xoa_het"}, {"y_dinh": "hoi_so"}, {"y_dinh": "hoi_so", "cong_cu": []},
                    {"y_dinh": "tro_chuyen", "cau": "  "}, {"y_dinh": "hoi_lai"}, {"viec": "tra_loi"}):
            self.assertIsNone(rules.read(raw), raw)

    def test_doi_ma_ve_ten(self):
        self.assertEqual(rules.restore_names("N1 còn 10tr, G1 tiêu 5tr, N9 lạ", {"N1": "chú Tư", "G1": "Nuôi mèo"}),
                         "chú Tư còn 10tr, Nuôi mèo tiêu 5tr, N9 lạ")

    def test_loi_dan_khong_co_du_lieu_ca_nhan(self):
        text = rules.system_plan(DAY, "Thứ Sáu", "- no(): …", "- hoi_so / no")
        self.assertIn("20/11/2026", text)
        self.assertIn("- no(): …", text)
        self.assertIn("Bối cảnh các lượt trước (chỉ nhãn):\n- hoi_so / no", text)
        self.assertNotIn("Bối cảnh", rules.system_plan(DAY, "Thứ Sáu", "- no(): …"))


class CheTen(unittest.TestCase):
    def test_nhom_tu_dat_va_ten_no_bi_che(self):
        results = [{"ten": "no", "tham_so": {}, "nhan": {"N1": "chú Tư"}, "so_lieu": {"tong_con": 10}},
                   {"ten": "chi_theo_nhom", "tham_so": {"nhom": "nuôi mèo", "ky": "thang"}, "nhom": "Nuôi mèo", "so_lieu": {"chi": 5}},
                   {"ten": "tien_do_ngan_sach", "tham_so": {}, "so_lieu": {"ngan_sach": [{"nhom": "Ăn uống", "da_chi": 1},
                                                                                        {"nhom": "Tiền cho bé Na", "da_chi": 2}]}},
                   {"ten": "tai_san", "tham_so": {}, "thieu": "chưa khai báo"}]
        payload, names = service.safe_payload(results)
        self.assertEqual(names, {"N1": "chú Tư", "G1": "Nuôi mèo", "G2": "Tiền cho bé Na"})
        self.assertEqual(payload[1], {"cong_cu": "chi_theo_nhom", "tham_so": {"ky": "thang"}, "nhom": "G1", "so_lieu": {"chi": 5}})
        self.assertEqual([x["nhom"] for x in payload[2]["so_lieu"]["ngan_sach"]], ["Ăn uống", "G2"])  # nhóm có sẵn giữ nguyên
        self.assertEqual(payload[3], {"cong_cu": "tai_san", "tham_so": {}, "thieu": "chưa khai báo"})
        blob = str(payload)
        for secret in ("chú Tư", "Nuôi mèo", "nuôi mèo", "Tiền cho bé Na"):
            self.assertNotIn(secret, blob)

    def test_het_gio_thi_khong_goi_luot_2(self):
        real = ai_client.time_left
        self.addCleanup(setattr, ai_client, "time_left", real)
        ai_client.time_left = lambda: 3
        self.assertEqual(service.compose("câu hỏi", [{"ten": "no", "tham_so": {}, "thieu": "x"}])[0], "")


class TrenBot(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)
        debt_service.declare("chú Tư 10tr, trả 2tr/tháng, không lãi, tháng này chưa trả", h.CLOCK["now"].date())

    def calls(self, mark):
        return [(system, text) for system, text in h.AI.calls if mark in system]

    def test_hoi_so_ai_soan_cau_va_tra_ten_that(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}], "chu_de": "no"})
        h.compose("còn nợ bao nhiêu", "Bạn còn nợ N1 tổng cộng 10tr, trả 2tr mỗi tháng.")
        text, buttons = h.say("còn nợ bao nhiêu")
        self.assertEqual(text, "💬 Bạn còn nợ chú Tư tổng cộng 10tr, trả 2tr mỗi tháng.")
        self.assertIn("no:xem", buttons)
        self.assertEqual((len(self.calls(h.PLAN_MARK)), len(self.calls(h.COMPOSE_MARK))), (1, 1))  # tối đa hai lượt AI

    def test_ten_that_khong_roi_khoi_may(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}, {"ten": "chi_theo_nhom", "tham_so": {"nhom": "ăn uống"}}]})
        h.compose("còn nợ bao nhiêu", "N1 còn 10tr")
        h.say("phở 50k")
        h.say("còn nợ bao nhiêu")
        for system, text in h.AI.calls[-2:]:
            self.assertNotIn("chú Tư", system + text)

    def test_ai_ban_o_luot_2_thi_dung_cau_mau(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}], "chu_de": "no"})
        text, _ = h.say("còn nợ bao nhiêu")  # lượt 2 không có AI giả: AI bận
        self.assertIn("Nợ còn 10tr: chú Tư còn 10tr, trả 2tr/tháng", text)

    def test_cau_ai_hua_hen_bi_thay_bang_cau_mau(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}], "chu_de": "no"})
        h.compose("còn nợ bao nhiêu", "Bạn nên mua FPT ngay để trả N1, chắc chắn lãi.")
        text, _ = h.say("còn nợ bao nhiêu")
        self.assertIn("Nợ còn 10tr: chú Tư còn 10tr", text)
        self.assertNotIn("FPT", text)

    def test_cau_ai_co_so_lech_thi_dung_cau_mau(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "no"}], "chu_de": "no"})
        h.compose("còn nợ bao nhiêu", "Bạn còn nợ N1 tổng cộng 12tr, trả 2tr mỗi tháng.")  # số thật là 10tr
        text, _ = h.say("còn nợ bao nhiêu")
        self.assertIn("Nợ còn 10tr: chú Tư còn 10tr", text)
        self.assertNotIn("12tr", text)

    def test_cong_cu_toi_da_3_va_so_sanh_hai_ky(self):
        h.plan("so sánh giúp mình hai kỳ", {"y_dinh": "hoi_so", "chu_de": "chi_tieu", "cong_cu": [
            {"ten": "chi_theo_nhom", "tham_so": {"nhom": "ăn uống", "ky": "thang"}},
            {"ten": "chi_theo_nhom", "tham_so": {"nhom": "ăn uống", "ky": "thang_truoc"}},
            {"ten": "no"}, {"ten": "tai_san"}]})
        h.say("phở 50k")
        text, _ = h.say("so sánh giúp mình hai kỳ")
        self.assertEqual(text.count("Ăn uống:"), 2)
        self.assertNotIn("Tài sản ròng", text)  # công cụ thứ 4 bị bỏ

    def test_ke_hoach_hong_hoac_ai_ban_thi_xuong_bac_du_phong(self):
        text, buttons = h.say("bitcoin giá bao nhiêu")  # lượt 1: AI bận
        self.assertIn("chưa trả lời được", text)
        self.assertIn("m:tien", buttons)
        h.say("phở 50k")
        h.AI.replies[(h.PLAN_MARK, "tháng này tiêu bao nhiêu nhỉ")] = "không phải JSON"
        text, _ = h.say("tháng này tiêu bao nhiêu nhỉ")  # kế hoạch hỏng: câu về chi tiêu thì sổ trả lời bằng luật
        self.assertIn("50.000đ", text)

    def test_ke_hoach_khong_co_cong_cu_chay_duoc(self):
        h.plan("còn nợ bao nhiêu", {"y_dinh": "hoi_so", "cong_cu": [{"ten": "cong_cu_la"}]})
        text, _ = h.say("còn nợ bao nhiêu")
        self.assertIn("chưa trả lời được", text)

    def test_cac_y_dinh_con_lai(self):
        h.plan("giá bitcoin hôm nay", {"y_dinh": "ngoai_pham_vi"})
        self.assertIn("chưa trả lời được", h.say("giá bitcoin hôm nay")[0])
        h.plan("cái kia thế nào", {"y_dinh": "hoi_lai", "hoi_lai": "Bạn muốn xem khoản nào, trong kỳ nào?"})
        text, buttons = h.say("cái kia thế nào")
        self.assertEqual(text, "🤔 Bạn muốn xem khoản nào, trong kỳ nào?")
        self.assertEqual(buttons, ["m:tien", "no:xem", "m:chi", "m:home"])
        h.plan("chào bot", {"y_dinh": "tro_chuyen", "kieu": "xa_giao", "cau": "Chào bạn!"})
        self.assertEqual(h.say("chào bot")[0], "💬 Chào bạn!")

    def test_ghi_viec_thi_di_tiep_duong_cu(self):
        h.plan("ăn phở ba lăm nghìn", {"y_dinh": "ghi_viec"})
        h.job("ăn phở ba lăm nghìn", {"viec": "chi", "tien": 35000, "ghi_chu": "ăn phở"})
        text, _ = h.say("ăn phở ba lăm nghìn")
        self.assertIn("Đã ghi 35.000đ", text)
        self.assertEqual((len(self.calls(h.PLAN_MARK)), len(self.calls(h.JOB_MARK))), (1, 1))

    def test_ghi_nhanh_va_viec_co_so_tien_khong_tot_luot_planner(self):
        for text in ("cà phê 35k", "+ lương 20tr", "chuyển 5tr vào tiết kiệm"):
            h.say(text)
        self.assertEqual(self.calls(h.PLAN_MARK), [])

    def test_cau_noi_tiep_dung_nhan_cua_luot_truoc(self):
        h.plan("mình đang ổn không", {"y_dinh": "hoi_so", "chu_de": "chi_tieu",
                                      "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang"}}]})
        h.say("phở 50k")
        h.say("mình đang ổn không")
        h.plan("còn kỳ trước nhỉ", {"y_dinh": "hoi_so", "chu_de": "chi_tieu",
                                    "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang_truoc"}}]})
        h.say("còn kỳ trước nhỉ")
        system, text = self.calls(h.PLAN_MARK)[-1]
        self.assertIn("- hoi_so / chi_tieu: chi_theo_ky(ky=thang)", system)  # bộ nhớ: chỉ nhãn
        self.assertEqual(text, "còn kỳ trước nhỉ")
        self.assertEqual([c["cong_cu"][0]["tham_so"]["ky"] for c in memory_repo.load(h.CHAT, h.CLOCK["now"])], ["thang", "thang_truoc"])

    def test_chua_bat_ai_thi_khong_qua_planner(self):
        self.addCleanup(setattr, ai_client, "key", ai_client.key)
        ai_client.key = lambda: ""
        text, _ = h.say("còn nợ bao nhiêu")
        self.assertEqual(self.calls(h.PLAN_MARK), [])
        self.assertIn("chưa trả lời được", text)


if __name__ == "__main__":
    unittest.main()

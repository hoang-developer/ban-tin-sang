"""/kiemtra (PR 0.11): chỉ đọc, liệt kê nghi vấn do các lỗi cũ: ngày lùi xa, sổ tiết kiệm bị đặt lại ngày gửi, quỹ chờ lớn hơn
tiền đã ghi nhận."""
import copy
import unittest
from datetime import date

from tests import harness as h

from domain.kiemtra import audit as rules
from repositories.chitieu import ledger as ledger_repo
from repositories.dautu import fund as dautu_fund
from repositories.doichieu import reconcile as reconcile_repo
from repositories.taisan import assets as assets_repo
from services.kiemtra import audit as service


def entry(id_, day, tien=100_000, nhom="an"):
    return {"id": id_, "ngay": day, "nhom": nhom, "tien": tien, "ghichu": "x"}


class Luat(unittest.TestCase):
    def test_ngay_lui_xa_so_voi_khoan_dau_tien(self):
        entries = [entry(1, "2026-11-04"), entry(2, "2026-11-20"), entry(3, "2026-08-10"), entry(4, "2025-12-27")]
        self.assertEqual([e["id"] for e in rules.backdated(entries)], [4])  # 08/08 chỉ lùi 86 ngày so với 04/11: không nghi
        self.assertEqual(rules.backdated([]), [])

    def test_dong_dau_tu_khong_tinh(self):
        self.assertEqual(rules.backdated([entry(1, "2026-11-04"), entry(2, "2025-01-01", nhom="dau_tu")]), [])

    def test_so_tiet_kiem_bi_dat_lai_ngay_gui(self):
        books = [{"id": 5, "loai": "tietkiem", "ten": "A", "ngay": "2026-11-15"},
                 {"id": 6, "loai": "tietkiem", "ten": "B", "ngay": "2026-08-01"},
                 {"id": 7, "loai": "tietkiem", "ten": "C", "ngay": "2026-11-15", "doichieu": "2026-11-15"},
                 {"id": 8, "loai": "tien", "ten": "VCB", "ngay": "2026-11-15"}]
        got = rules.reset_savings(books, {"5": {"2026-11"}, "6": {"2026-11"}, "7": {"2026-11"}, "8": {"2026-11"}})
        self.assertEqual([b["ten"] for b in got], ["A"])  # B gửi từ tháng 8; C có dấu đối chiếu mới; VCB không phải sổ

    def test_quy_cho_lon_hon_tien_ghi_nhan(self):
        self.assertEqual(rules.wait_excess(5_000_000, 4_000_000), 1_000_000)
        self.assertEqual(rules.wait_excess(4_000_500, 4_000_000), 0)  # làm tròn
        self.assertEqual(rules.wait_excess(3_000_000, 4_000_000), 0)  # đã mua bớt: nhỏ hơn là bình thường


class TrenBot(unittest.TestCase):
    def setUp(self):
        h.reset()
        h.at(2026, 11, 20, 10)

    def test_du_lieu_sach_bao_khong_nghi_van_va_van_chi_cach_tu_kiem(self):
        h.say("cà phê 35k")
        text = h.say("/kiemtra")[0]
        self.assertIn("Đã quét 1 khoản", text)
        self.assertIn("Không thấy nghi vấn nào", text)
        self.assertIn("Bot không tự kiểm được", text)
        self.assertIn("Thẻ tín dụng tính hai lần", text)

    def test_phat_hien_ca_ba_loai_va_khong_sua_gi(self):
        h.say("cà phê 35k")
        ledger_repo.save({"id": ledger_repo.next_id(), "ngay": "2025-11-27", "gio": "09:00", "nhom": "nha", "tien": 3_000_000,
                          "ghichu": "đóng học"})  # nghi từng bị đẩy về năm trước
        data = assets_repo.load()
        data["items"] += [{"id": 90, "loai": "tietkiem", "ten": "VCB", "tien": 100_000_000, "lai": 4.7, "ky": 6, "ngay": "2026-11-15"},
                          {"id": 91, "loai": "tien", "ten": "Quỹ chờ VMEEF", "tien": 5_000_000, "dautu": True}]
        assets_repo.save(data)
        reconcile_repo.save_month("2026-11", {"muc": {"90": {"ten": "VCB", "bot": 1, "that": 1, "lech": 0, "don_vi": "đ"}}})
        cfg = {"ma": "VMEEF", "id": 1, "bat_dau": "2026-09", "goc": 0, "gop": {"2026-09": 4_000_000}, "nap": {"2026-09": 4_000_000}}
        dautu_fund.save(cfg)
        before = copy.deepcopy(h.STORE)
        text = h.say("/kiemtra")[0]
        self.assertIn("1 khoản có ngày lùi hơn 90 ngày", text)
        self.assertIn("27/11/2025", text)
        self.assertIn("Sổ tiết kiệm có ngày gửi trùng tháng đã đối chiếu", text)
        self.assertIn("VCB: ngày gửi 15/11/2026", text)
        self.assertIn("Quỹ chờ 5.000.000đ lớn hơn tiền đã ghi nhận để vào 4.000.000đ", text)
        self.assertNotIn("Không thấy nghi vấn nào", text)
        after = h.STORE
        self.assertEqual({k: v for k, v in after.items() if not k.startswith("chitieu:update")},
                         {k: v for k, v in before.items() if not k.startswith("chitieu:update")})  # chỉ đọc

    def test_quet_theo_24_thang(self):
        ledger_repo.save({"id": ledger_repo.next_id(), "ngay": "2024-10-01", "gio": "", "nhom": "an", "tien": 1, "ghichu": "cũ"})
        self.assertEqual(service.scan(date(2026, 11, 20))["scanned"], 0)  # trước 24 tháng: ngoài phạm vi


if __name__ == "__main__":
    unittest.main()

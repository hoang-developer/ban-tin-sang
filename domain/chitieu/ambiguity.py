"""Số tiền mơ hồ: số trơn dưới 1000 không đơn vị vẫn hiểu là nghìn ("cà phê 35" là 35k), nhưng khoản mua sắm lớn
("mua laptop 35") có thể là 35k, 350k hay 35tr nên bot hỏi lại bằng nút. Thuần."""
import re

from domain.common.text import plain

BIG_ITEMS = re.compile(r"(?<!\w)(?:laptop|macbook|may tinh|dien thoai|iphone|ipad|tivi|tv|tu lanh|may giat|dieu hoa|"
                       r"xe may|o to|oto|sofa|giuong|noi that|dat|nha|vang|nhan|may anh|man hinh|hoc phi|dong hoc|tien phong|thue phong)(?!\w)")


def big_purchase(note):
    """Ghi chú nói về món đồ lớn (máy tính, điện thoại, xe, nhà, vàng...)."""
    return bool(BIG_ITEMS.search(plain(note or "")))


def choices(raw):
    """Các cách hiểu số trơn raw ("35"): [(mã nút, số tiền, chữ thay vào câu)]: 35k, 350k, 35tr."""
    n = int(raw)
    return [("k", n * 1_000, f"{n}k"), ("10", n * 10_000, f"{n * 10}k"), ("tr", n * 1_000_000, f"{n}tr")]

"""Lệnh /kiemtra: liệt kê nghi vấn trong dữ liệu đã lưu do các lỗi cũ. Chỉ đọc."""
from interface import common
from interface.chitieu import context as chitieu_ctx
from presentation.kiemtra import view as pview
from services.kiemtra import audit as service


@common.needs_store
def kiemtra(args):
    return pview.report_text(service.scan(chitieu_ctx.today()))

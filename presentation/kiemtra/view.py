"""Chữ của /kiemtra: liệt kê nghi vấn do các lỗi cũ và cách tự kiểm những chỗ bot không tự phát hiện được."""
import html

from domain.common.format import vnd
from domain.kiemtra.audit import BACKDATE_DAYS

SHOW = 8  # số dòng tối đa mỗi mục

SELF_CHECK = (
    "• <b>Thẻ tín dụng tính hai lần</b> (cũ: quẹt thẻ rồi trả thẻ đều là chi): so tổng chi mỗi tháng với sao kê, tháng nào "
    "lớn hơn sao kê đúng bằng số tiền trả thẻ là bị tính hai lần. Từ nay trả thẻ là «Trả gốc nợ», không tính là chi.\n"
    "• <b>Nhóm học nhầm lan sang khoản khác</b>: /nhom hoc xem các cụm đã học, xóa cụm sai bằng /nhom hoc xoa <cụm>.\n"
    "• <b>Khoản cho vay bị ghi đè</b>: so các dòng «Cho … vay» ở /taisan với sổ riêng của bạn.\n"
    "• <b>Tiền nhà tính hai tháng</b>: /thang tháng đó, tìm hai khoản tiền nhà; xóa bớt bằng /lichsu."
)


def line(e):
    note = html.escape(e["ghichu"] or "không ghi chú")
    return f"{e['ngay'][8:]}/{e['ngay'][5:7]}/{e['ngay'][:4]} · {vnd(e['tien'])} · {note}"


def report_text(r):
    lines = ["🔎 <b>Kiểm tra dữ liệu</b> (chỉ đọc, bot không sửa gì)", f"<i>Đã quét {r['scanned']} khoản chi/thu</i>"]
    found = False
    if r["backdated"]:
        found = True
        lines.append(f"\n⚠️ <b>{len(r['backdated'])} khoản có ngày lùi hơn {BACKDATE_DAYS} ngày so với khoản đầu tiên</b> "
                     "(có thể từng bị đẩy về năm trước khi nhắn «dd/mm» chưa tới). Xem ở /lichsu, ghi lại với ngày đúng "
                     "rồi xóa khoản sai:")
        lines += [f"  {line(e)}" for e in r["backdated"][:SHOW]]
        if len(r["backdated"]) > SHOW:
            lines.append(f"  … và {len(r['backdated']) - SHOW} khoản nữa")
    if r["reset_savings"]:
        found = True
        lines.append("\n⚠️ <b>Sổ tiết kiệm có ngày gửi trùng tháng đã đối chiếu</b> (đối chiếu cũ từng đặt lại ngày gửi, làm lãi "
                     "tính lại từ đầu). Đúng ngày gửi theo sổ ngân hàng: /taisan tietkiem … để khai báo lại:")
        lines += [f"  {html.escape(it['ten'])}: ngày gửi {it['ngay'][8:]}/{it['ngay'][5:7]}/{it['ngay'][:4]}"
                  for it in r["reset_savings"][:SHOW]]
    if r["wait"] and r["wait"][2]:
        found = True
        balance, inflow, excess = r["wait"]
        lines.append(f"\n⚠️ <b>Quỹ chờ {vnd(balance)} lớn hơn tiền đã ghi nhận để vào {vnd(inflow)}</b> (dư {vnd(excess)}, "
                     "từng có lỗi tự cộng phần góp mà không ai chuyển tiền). Nếu bạn chưa để số này vào quỹ chờ thì sửa số dư "
                     "ở /taisan; nếu đã để thì ghi bằng /dautu nap.")
    if not found:
        lines.append("\n✅ Không thấy nghi vấn nào trong ba mục bot tự kiểm được: ngày lùi xa, sổ tiết kiệm bị đặt lại ngày "
                     "gửi, quỹ chờ lớn hơn tiền ghi nhận.")
    lines.append("\n<b>Bot không tự kiểm được, bạn tự xem:</b>\n" + SELF_CHECK)
    return "\n".join(lines)

"""Câu mẫu cho kết quả công cụ của planner (docs/thiet-ke-planner.md mục 3.3): chữ do code dựng từ số liệu đã tính, luôn đúng số, dùng
khi AI không soạn được câu hoặc câu AI viết không qua kiểm số. Không đọc kho, không gọi mạng."""
from domain.common.format import short


def money(x):
    return short(x)


def tong_chi(r):
    d = r["so_lieu"]
    parts = [f"Chi {money(d['chi'])} ({d['so_khoan']} khoản, TB {money(d['tb_moi_ngay'])}/ngày)"]
    if d["thu"]:
        parts.append(f"thu {money(d['thu'])}")
    if d["tra_goc_no"]:
        parts.append(f"trả gốc nợ {money(d['tra_goc_no'])} (không tính là chi)")
    if d["lai_lo_dau_tu"]:
        parts.append(f"{'lãi' if d['lai_lo_dau_tu'] > 0 else 'lỗ'} đầu tư {money(abs(d['lai_lo_dau_tu']))}")
    text = f"Từ {r['tu'][8:]}/{r['tu'][5:7]} đến {r['den'][8:]}/{r['den'][5:7]}: " + ", ".join(parts) + "."
    if d["so_ngay_co_ghi"] < d["so_ngay"]:
        text += f" Bạn mới ghi {d['so_ngay_co_ghi']}/{d['so_ngay']} ngày nên số này có thể thấp hơn thực tế."
    if d["chi_ky_truoc"]:
        text += f" Kỳ trước chi {money(d['chi_ky_truoc'])}."
    return text


def theo_nhom(r):
    d = r["so_lieu"]
    return (f"{r['nhom']}: {money(d['chi'])} ({d['so_khoan']} khoản, {d['ty_le_tren_tong_chi']}% tổng chi)"
            + (f", kỳ trước {money(d['chi_ky_truoc'])}" if d["chi_ky_truoc"] else "") + ".")


def ngan_sach(r):
    return "Ngân sách: " + " · ".join(f"{x['nhom']} {money(x['da_chi'])}/{money(x['han_muc'])} ({x['phan_tram']}%)"
                                      for x in r["so_lieu"]["ngan_sach"]) + "."


def moi_ngay(r):
    d = r["so_lieu"]
    left = f"hôm nay còn {money(d['hom_nay_con'])}" if d["hom_nay_con"] >= 0 else f"hôm nay đã quá {money(-d['hom_nay_con'])}"
    return f"Mỗi ngày được tiêu {money(d['moi_ngay'])}, {left}."


def chia_luong(r):
    d = r["so_lieu"]
    text = (f"Chia lương kỳ này: thu {money(d['thu'])}, nợ cần trả {money(d['no_can_tra'])}, chi tiêu dự kiến "
            f"{money(d['chi_tieu_du_kien'])}, quỹ dự phòng cần nạp {money(d['quy_du_phong_can_nap'])}")
    if d["phan_du"] is not None:
        text += f", {'còn dư' if d['phan_du'] >= 0 else 'thiếu'} {money(abs(d['phan_du']))}"
    return text + (f" (thu tính theo {r['co_so_thu']})." if r.get("co_so_thu") and r["co_so_thu"] != "lương đã ghi" else ".")


NAMES = {"cp": "cổ phiếu", "etf": "ETF", "quy": "quỹ mở", "vang": "vàng", "tietkiem": "tiết kiệm", "coin": "tiền số",
         "tien": "tiền", "khac": "khác", "ngoaite": "ngoại tệ"}


def tai_san(r):
    d = r["so_lieu"]
    held = " · ".join(f"{NAMES.get(k, k)} {money(v)}" for k, v in d["theo_loai"].items())
    return f"Tài sản ròng {money(d['tai_san_rong'])} (tài sản {money(d['tong_tai_san'])}, nợ {money(d['tong_no'])}). Đang giữ: {held}."


def no(r):
    d = r["so_lieu"]
    names = r.get("nhan", {})
    rows = []
    for x in d["khoan_no"]:
        text = f"{names.get(x['ma'], x['ma'])} còn {money(x['con'])}"
        if x["moi_thang"]:
            text += f", trả {money(x['moi_thang'])}/tháng" + (f", xong ~{x['du_kien_xong'][5:]}/{x['du_kien_xong'][:4]}"
                                                               if x["du_kien_xong"] else "")
        rows.append(text)
    return f"Nợ còn {money(d['tong_con'])}: " + "; ".join(rows) + "."


def du_phong(r):
    d = r["so_lieu"]
    if d["so_du"] >= d["muc_tieu"]:
        return f"Quỹ dự phòng {money(d['so_du'])}: đã đủ mục tiêu {d['so_thang_chi']} tháng chi."
    return (f"Quỹ dự phòng {money(d['so_du'])}/{money(d['muc_tieu'])} (mục tiêu {d['so_thang_chi']} tháng chi thiết yếu "
            f"{money(d['chi_thiet_yeu_moi_thang'])}), cần nạp {money(d['can_nap_moi_thang'])}/tháng để kịp hạn {d['han'][5:7]}/{d['han'][:4]}.")


def dau_tu(r):
    d = r["so_lieu"]
    return (f"Quỹ {r['quy']}: giá trị {money(d['gia_tri'])}, đã mua {money(d['da_mua'])}"
            + (f", {'lãi' if d['lai_lo'] >= 0 else 'lỗ'} {money(abs(d['lai_lo']))}" if d["da_mua"] else "")
            + f". Kế hoạch tháng {money(d['ke_hoach_thang'])}, nên mua tháng này ~{money(d['nen_mua'])}.")


RENDER = {"chi_theo_ky": tong_chi, "chi_theo_nhom": theo_nhom, "tien_do_ngan_sach": ngan_sach, "moi_ngay_duoc_tieu": moi_ngay,
          "ke_hoach_chia_luong": chia_luong, "tai_san": tai_san, "no": no, "quy_du_phong": du_phong, "dau_tu_quy": dau_tu}


def template(result):
    """Câu mẫu của một kết quả công cụ. Thiếu dữ liệu thì nói thiếu đúng lý do (không suy đoán)."""
    if result.get("thieu"):
        return f"Chưa có số liệu: {result['thieu']}."
    return RENDER[result["ten"]](result)


def template_all(results):
    """Ghép câu mẫu của các kết quả công cụ (mỗi công cụ một dòng); "" nếu không có kết quả."""
    return "\n".join(template(r) for r in results)

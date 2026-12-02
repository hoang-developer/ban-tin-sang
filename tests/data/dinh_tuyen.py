"""Bộ ca định tuyến bằng luật: mỗi tin đi qua đúng bot.respond khi AI KHÔNG có (AI giả báo bận), nên chỉ đo phần code quyết: ghi ngay, hỏi lại
bằng thẻ, hay không ghi. Chạy mỗi lần test, không tốn lượt AI (tests/test_dinh_tuyen.py). Thêm ca mới ở đây mỗi lần gặp một tin bot xử sai.

Mỗi ca: (nhóm, câu, kết quả). Câu có "\\n" là tin nhiều dòng. Kết quả:
- ("ghi", [số tiền, ...]) hoặc ("ghi", [số tiền], "nhóm", "MM-DD"): ghi ngay đúng các khoản (nhóm, ngày không bắt buộc); số tiền âm là hoàn tiền
- "lon": thẻ "Kiểm tra lại" (khoản lớn, từ 2tr) · "kep": thẻ số rất lớn (từ 50tr, bấm hai lần) · "so": hỏi số mơ hồ (35 là 35k, 350k hay 35tr)
- "thu_chi": hỏi tiền về hay chi · "du_dinh": nghe như dự định · "gia_dinh": câu hỏi giả định · "ngay": ngày dd/mm chưa tới
- "dan_lai": tin bot bị dán lại · "hoi": trả lời bằng sổ chi tiêu (câu hỏi về khoản đã ghi)
- "ai_ban": cần AI hiểu mà AI không có: bot hỏi lại bằng nút · "ngoai": câu hỏi ngoài sổ, AI không có: nói thật là chưa trả lời được
"""

CASES = [
    # ---- Khoản chi thường: ghi ngay -------------------------------------------------------------
    ("chi", "cà phê 35k", ("ghi", [35000], "an")),
    ("chi", "35k cà phê", ("ghi", [35000], "an")),
    ("chi", "cà phê 35.000đ", ("ghi", [35000], "an")),
    ("chi", "cà phê 35000", ("ghi", [35000], "an")),
    ("chi", "cà phê 35 k", ("ghi", [35000], "an")),
    ("chi", "cà phê 35K", ("ghi", [35000], "an")),
    ("chi", "cà phê 35 nghìn", ("ghi", [35000], "an")),
    ("chi", "cà phê 35 ngàn", ("ghi", [35000], "an")),
    ("chi", "phở 1,5 tr", ("ghi", [1500000], "an")),
    ("chi", "đi chợ 1.5tr", ("ghi", [1500000], "cho")),
    ("chi", "ăn sáng 25", ("ghi", [25000], "an")),
    ("chi", "com trua 30", ("ghi", [30000], "an")),
    ("chi", "grab 45", ("ghi", [45000], "xe")),
    ("chi", "xe bus 7k", ("ghi", [7000], "xe")),
    ("chi", "grab 2 chuyến 85k", ("ghi", [85000], "xe")),
    ("chi", "2 ly cà phê 70k", ("ghi", [70000], "an")),
    ("chi", "5 chai bia 100k", ("ghi", [100000], "an")),
    ("chi", "ăn 2 lần 300k", ("ghi", [300000], "an")),
    ("chi", "mua 10 cái bánh 150", ("ghi", [150000], "an")),
    ("chi", "mua 3 cái áo 350", ("ghi", [350000], "mua")),
    ("chi", "mua áo 350k trên shopee", ("ghi", [350000], "mua")),
    ("chi", "vé xem phim 2 người 180k", ("ghi", [180000], "choi")),
    ("chi", "sắp xếp tủ 50k", ("ghi", [50000], "nha")),  # "sắp" không phải dự định
    ("chi", "tiền điện định kỳ 500k", ("ghi", [500000], "nha")),  # "định kỳ" không phải "định mua"
    ("chi", "trả Mai 500k", ("ghi", [500000])),  # "mai" là tên người
    ("chi", "tiền ship 15", ("ghi", [15000], "khac")),
    ("chi", "35k", ("ghi", [35000], "khac")),
    ("chi", "hmm 35k", ("ghi", [35000], "khac")),
    # ---- Không dấu ---------------------------------------------------------------------------------
    ("khong_dau", "cafe 35k", ("ghi", [35000], "an")),
    ("khong_dau", "ca phe 35k", ("ghi", [35000], "an")),
    ("khong_dau", "an trua 45k", ("ghi", [45000], "an")),
    ("khong_dau", "do xang 80k", ("ghi", [80000], "xe")),
    ("khong_dau", "thang nay tieu bao nhieu", "hoi"),
    ("khong_dau", "hom nay khong tieu gi", ("ghi", [])),
    # ---- Ngày trong câu --------------------------------------------------------------------------
    ("ngay", "hôm qua ăn tối 250k", ("ghi", [250000], "an", "11-19")),
    ("ngay", "hom qua an toi 250k", ("ghi", [250000], "an", "11-19")),
    ("ngay", "hôm kia ăn phở 60k", ("ghi", [60000], "an", "11-18")),
    ("ngay", "bún chả 45k hôm qua", ("ghi", [45000], "an", "11-19")),
    ("ngay", "bún chả 45k 15/11", ("ghi", [45000], "an", "11-15")),
    ("ngay", "15/11 tiền điện 900k", ("ghi", [900000], "nha", "11-15")),
    ("ngay", "18/11 grab 60k", ("ghi", [60000], "xe", "11-18")),
    ("ngay", "18/11/2026 grab 60k", ("ghi", [60000], "xe", "11-18")),
    ("ngay", "30/11 đóng học 3tr", "ngay"),
    ("ngay", "28/11 tiền nhà 5tr", "ngay"),
    # ---- Số tiền mơ hồ -------------------------------------------------------------------------------
    ("so_mo_ho", "mua laptop 35", "so"),
    ("so_mo_ho", "mua điện thoại 15", "so"),
    ("so_mo_ho", "mua xe máy 30", "so"),
    ("so_mo_ho", "đóng học 8", "so"),
    ("so_mo_ho", "học phí 12", "so"),
    ("so_mo_ho", "tiền phòng 3", "so"),
    ("so_mo_ho", "tiền nhà 5", "so"),
    # ---- Khoản lớn: hỏi lại bằng thẻ -----------------------------------------------------------------
    ("lon", "mua laptop 35tr", "lon"),
    ("lon", "laptop 20tr ", "lon"),
    ("lon", "mua laptop 20 triệu", "lon"),
    ("lon", "xe 20 củ", "lon"),
    ("lon", "mua xe 45tr", "lon"),
    ("lon", "mua xe 49tr9", "lon"),
    ("lon", "đóng học 8tr", "lon"),
    ("lon", "học phí 12tr", "lon"),
    ("lon", "tiền nhà 5tr", "lon"),
    ("lon", "tiền nhà 6tr", "lon"),
    ("lon", "tiền phòng 3tr5", "lon"),
    ("lon", "mua 1 chiếc iphone 25tr", "lon"),
    ("lon", "cà phê 35tr", "lon"),  # gõ thừa số 0
    ("lon", "cà phê 35k\ntiền nhà 5tr", "lon"),  # một dòng cần hỏi thì cả tin chờ
    ("lon", "sửa xe 2tr5", "ai_ban"),
    # ---- Số rất lớn: bấm hai lần -------------------------------------------------------------------------
    ("kep", "50tr", "kep"),
    ("kep", "mua xe 50tr", "kep"),
    ("kep", "mua nhà 2 tỷ", "kep"),
    ("kep", "laptop 350tr", "kep"),
    ("kep", "lương 190tr", "kep"),
    ("kep", "chuyển 60tr cho mẹ", "ai_ban"),
    # ---- Dự định, câu hỏi giả định, tin dán lại: không ghi -----------------------------------------------------
    ("du_dinh", "mai mua laptop 20tr", "du_dinh"),
    ("du_dinh", "mai tôi định mua laptop 20tr", "du_dinh"),
    ("du_dinh", "tháng sau đóng học 3tr", "du_dinh"),
    ("du_dinh", "sẽ mua xe 30tr", "du_dinh"),
    ("du_dinh", "ngày mai đóng tiền nhà 5tr", "du_dinh"),
    ("du_dinh", "dự định đi du lịch 10tr", "du_dinh"),
    ("du_dinh", "chuẩn bị mua điện thoại 15tr", "du_dinh"),
    ("du_dinh", "cà phê 35k\nmai mua laptop 20tr", "du_dinh"),
    ("gia_dinh", "nếu mua xe 30tr thì sao", "gia_dinh"),
    ("gia_dinh", "giả sử lương 20tr thì sao", "gia_dinh"),
    ("gia_dinh", "phở 50k\nnếu mua xe 30tr thì sao", "gia_dinh"),
    ("dan_lai", "✅ Đã ghi 35.000đ cà phê", "dan_lai"),
    ("dan_lai", "🔎 Chi tháng 11: 3tr · 10 khoản", "dan_lai"),
    ("dan_lai", "Tổng: 372.000đ · 10 khoản", "dan_lai"),
    # ---- Khoản thu và tiền hoàn ----------------------------------------------------------------------------------
    ("thu", "+ 500k lì xì", ("ghi", [500000], "thu")),
    ("thu", "+ lương 19tr", ("ghi", [19000000], "thu")),
    ("thu", "thưởng 3tr", ("ghi", [3000000], "thu")),
    ("thu", "cổ tức FPT 500k", ("ghi", [500000], "thu")),
    ("thu", "hoàn tiền shopee 120k", ("ghi", [-120000], "mua")),  # hoàn về đúng nhóm của khoản gốc
    ("thu", "hoàn tiền 120k", ("ghi", [-120000], "khac")),
    ("thu", "bác Ba cho 500k", "thu_chi"),
    ("thu", "mẹ cho 1tr", "thu_chi"),
    # ---- Nhiều dòng: mỗi dòng một khoản ---------------------------------------------------------------------------
    ("nhieu_dong", "cafe 35k\nan trua 45k", ("ghi", [35000, 45000])),
    ("nhieu_dong", "phở 50k\ncà phê 35k\nxăng 80k", ("ghi", [50000, 35000, 80000])),
    ("nhieu_dong", "phở 50k\n+ lương 20tr", ("ghi", [50000, 20000000])),
    # ---- Câu hỏi về chi tiêu đã ghi: sổ trả lời --------------------------------------------------------------------------
    ("hoi", "tháng này ăn uống hết bao nhiêu", "hoi"),
    ("hoi", "tháng này cà phê hết bao nhiêu", "hoi"),
    ("hoi", "hôm qua tiêu bao nhiêu", "hoi"),
    ("hoi", "tuần này chi bao nhiêu rồi", "hoi"),
    # ---- Câu hỏi ngoài sổ, lời khuyên, giả định: không trả bằng sổ (để planner), AI bận thì nói thật -----------------------
    ("ngoai", "có nên mua laptop không", "ngoai"),
    ("ngoai", "mua laptop 20tr được không", "ngoai"),
    ("ngoai", "mua laptop 20tr có nên không", "ngoai"),
    ("ngoai", "nếu mình mua laptop 20tr thì còn bao nhiêu", "ngoai"),
    ("ngoai", "hôm nay ăn gì nhỉ", "ngoai"),
    ("ngoai", "quy tắc 50/30/20 là gì", "ngoai"),  # từng ghi 20k vào sổ vì có số
    ("ngoai", "FPT là gì", "ngoai"),  # tên mã không phải món đã chi
    # ---- Cần AI hiểu mà AI không có: hỏi lại bằng nút, không đoán ---------------------------------------------------------
    ("ai_ban", "lương về 19tr", "ai_ban"),
    ("ai_ban", "nhận lương 19tr", "ai_ban"),
    ("ai_ban", "được thưởng 3tr", "ai_ban"),
    ("ai_ban", "bán đồ cũ 400k", "ai_ban"),
    ("ai_ban", "cho Hùng vay 1tr", "ai_ban"),
    ("ai_ban", "nạp 2tr quỹ dự phòng", "ai_ban"),
    ("ai_ban", "gửi tiết kiệm 10tr", "ai_ban"),
    ("ai_ban", "vàng 2 chỉ 27tr", "ai_ban"),
    ("ai_ban", "chuyển 5tr sang momo", "ai_ban"),
    ("ai_ban", "rút 2tr tiền mặt", "ai_ban"),
    ("ai_ban", "đặt ngân sách ăn uống 3tr", "ai_ban"),
    ("ai_ban", "mua VMEEF 3tr", "ai_ban"),
    ("ai_ban", "tiền xăng 100k + gửi xe 5k", "ai_ban"),
    ("ai_ban", "18/11 grab 60k, 19/11 phở 50k", "ai_ban"),
    ("ai_ban", "mua laptop hai mươi triệu", "ai_ban"),
    ("ai_ban", "cà phê ba lăm nghìn", "ai_ban"),
    ("ai_ban", "tháng sau lương về 20tr", "ai_ban"),
    ("ai_ban", "chào", "ai_ban"),
]

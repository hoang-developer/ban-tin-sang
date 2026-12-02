# Thiết kế: planner cho trợ lý tài chính (giai đoạn 3)

Trạng thái: **thiết kế của PR 3.0** (29/11/2026), làm trước khi viết code PR 3.1 → 3.8 của `docs/ke-hoach-tro-ly.md`. Mọi
mục "PR 3.x" dưới đây là việc code sẽ làm theo bản này; sai khác thì sửa file này trước.

## 0. Tiến độ

- **PR 3.1 xong** (`tro_chuyen`): AI hiểu một câu xã giao/khái niệm thành việc `tro_chuyen` (cùng lượt `ask_ai` hiện có, chưa qua planner), câu AI viết đi qua
  `domain/troly/guardrails.py` (mã chứng khoán, cụm hứa hẹn, độ dài, chân tin) trước khi gửi.
- **PR 3.2 xong** (trí nhớ): `domain/troly/memory.py`, `repositories/troly/memory.py`; `understand` ghi nhãn mỗi lượt, lệnh `/…` xóa trí nhớ. Planner (PR 3.4) sẽ là
  nơi đọc (`memory.summary`).
- **PR 3.4 xong** (planner): `domain/troly/planner.py` (luật, lược đồ, lời dặn), `services/troly/planner.py` (lượt 1, che tên, lượt 2), `interface/troly/assistant.py: plan_reply`
  nối vào `respond` sau `hoi` bằng luật. Khác thiết kế: lượt 2 đã có ngay (kiểm số thêm ở PR 3.5); `finance_facts` bị bỏ
  khỏi đường `ask_ai` (số liệu cá nhân chỉ đi qua planner, đã che tên; tham số `facts` của `prompt` còn lại cho bộ đo `danhgia`, dọn ở giai đoạn 4). Câu có số bằng
  chữ ghép ("ba lăm nghìn") không đọc bằng luật mà để AI hiểu.
- **PR 4.4**: đóng nốt chỗ hở ở đường hiểu một việc: AI trả việc `tra_loi` (câu tự viết, không có số liệu thật) nay chỉ mở màn hình; tham số `facts` đã bỏ, đúng ý «số liệu cá nhân chỉ đi qua planner, đã che tên» của mục 6.
- **PR 3.8 xong** (rà soát cuối, đọc lại toàn bộ thay đổi giai đoạn 3 theo ba câu hỏi của kế hoạch). Chỗ hở đã vá:
  1. Câu hỏi lại (`hoi_lai`) do AI viết chưa qua rào chắn: nay qua `guardrails.ask_back` (mã chứng khoán, cụm hứa hẹn, không có số), không qua thì dùng câu hỏi mẫu.
  2. Câu trò chuyện (`tro_chuyen`) không có số liệu nào đứng sau nên số tiền trong đó dễ là số bịa về người dùng ("hôm nay bạn đã tiêu 250k"):
     `guardrails.unsupported_numbers` chặn mọi số tiền, phần trăm trong câu xã giao; câu giải thích khái niệm chỉ được có số tiền trong câu ví dụ
     ("ví dụ", "giả sử", "nếu"…).
  3. Trí nhớ ghi cả công cụ AI bịa (tên lạ, tham số lạ) rồi đưa lại vào lời dặn lượt 1: nay chỉ ghi công cụ đã chạy, tham số đã qua danh sách trắng.
  4. Mã nội bộ lấy từ AI: AI chọn `doi_chieu`/`doi_chieu_sl` cho câu mới làm bot lỗi `KeyError('muc')`, và AI có thể tự đặt `muc` (ngăn tài sản),
     `lenh` (lệnh hoán đổi) khi trả lời câu đang hỏi dở. Nay `clean` bỏ hai trường này (chỉ nút đặt), việc đối chiếu chỉ nhận khi đang làm dở.
  5. `/dautu ccq` (và việc `sua_ccq` của AI) lỗi `KeyError('ma')` khi chưa bật đầu tư quỹ mở: nay trả "Chưa có lệnh nào đã khớp để sửa".
  6. Đường ghi không qua `risk.py`: "sửa thành 350tr" sửa ngay khoản vừa ghi dù số ≥ `DOUBLE_LIMIT`. Nay hỏi lại bằng thẻ (`_sua`, nút ✅ hay gõ "ok").
  Đã xét và giữ nguyên: `sua_ccq`, `doi_chieu` ghi ngay không qua thẻ (luồng do nút mở, giữ từ trước PR 1.x, sửa lại được); trí nhớ còn tham số
  `nhom` (≤ 30 ký tự, chính người dùng đã gõ ở câu trước); đường ghi sổ (`ask_ai`) vẫn gửi tên tài khoản, khoản nợ để khớp tên (quyết định B);
  nhận xét chi tiêu (`/nhanxet`) và khám sức khỏe tài chính gửi AI đúng các dòng số liệu người dùng thấy, có thể có tên món, tên nhóm tự đặt,
  tên tài sản (có từ trước giai đoạn 3, ngoài phạm vi planner; ghi lại để giai đoạn 4 xem có cần che tên như lượt 2 không).
- **PR 3.7 xong** (ghép với thẻ, hoàn tác): không thêm code đường ghi, chỉ khóa bằng test `tests/test_planner_chi_doc.py`: các tệp của planner không gọi hàm ghi kho (quét chữ), chạy cả 9 công cụ không đổi kho, mọi loại kế hoạch (kể cả kế hoạch xấu: công cụ lạ, tham số xóa/trả, câu xã giao khoe đã xóa) chỉ để lại trí nhớ nhãn và bộ đếm lượt AI, `ghi_viec` đi tiếp đường cũ tới thẻ ✅ chưa đổi sổ, câu trả lời của planner không có nút ✅/xóa/sửa, khoản chi thường vẫn có nút ❌ Xóa và không qua planner.
- **PR 3.6 xong** (hạn mức): `domain/troly/budget.py` (bậc 0-3, việc nào còn gọi AI ở bậc nào, câu báo), `repositories/troly/usage.py` (khóa `chitieu:ai:luot:<ngày>`, `chitieu:ai:het:<ngày>`; ngày hạn mức lùi 15 giờ so với giờ Việt Nam), `services/troly/budget.py` (móc `ai.gate`/`ai.on_result`, cài ở `interface/common.py` và `interface/nhandinh/analysis.py`). `ai.chat(..., use=)` khai việc: `hieu` (mặc định), `anh`, `xep_nhom`, `loc`, `ke_hoach`, `soan`, `nhan_xet`, `nhan_dinh`; bị từ chối thì ném `RuntimeError` nên mọi đường dự phòng cũ chạy tiếp, và `cannot_answer`, `unsure`, xã giao, câu mẫu lượt 2 nói rõ lý do. Khóa `ai_usage` cũ vẫn chỉ của trang thử `?hieu=`. Chưa làm công tắc `/ai tat` (chưa cần).
- **PR 3.5 xong** (kiểm số): `domain/troly/verify.py` (`check`: số tiền, % và số ngày/khoản/tháng trong câu AI phải khớp một giá trị của `so_lieu`, sai số ≤ 1% hoặc ≤ 1.000đ, % lệch ≤ 1 điểm), gọi trong `planned_answer`; câu lệch thì in `[cảnh báo]` và dùng mẫu. Câu `tro_chuyen` không có số liệu nên không kiểm số (đã có rào chắn).
- **PR 3.3 xong** (công cụ): `services/troly/tools.py` (9 công cụ, `catalog`, `run`, `run_plan`) và `presentation/troly/tools_view.py`; chưa nối vào luồng tin.

## 1. Phạm vi

Người dùng nhắn một câu **không phải khoản chi/thu thường** và không phải lệnh. Bot cần: trò chuyện xã giao, giải thích khái
niệm tài chính chung, trả lời câu hỏi về số liệu của chính họ ("tháng trước tiêu nhiều nhất vào đâu", "còn nợ bao nhiêu"), hoặc đề
xuất một việc ghi sổ.

**Planner không bao giờ tự ghi.** Việc ghi (khoản chi/thu, tài sản, nợ…) vẫn đi đường cũ: `ask_ai` hiểu thành việc → `risk.decide`
→ ghi ngay hoặc thẻ xác nhận (`domain/chitieu/risk.py`, `interface/troly/assistant.py: advance`). Planner chỉ làm hai thứ mới:
**đọc số liệu bằng công cụ** và **trả lời bằng chữ**.

Không làm trong giai đoạn 3: gọi công cụ nối tiếp (công cụ sau dùng kết quả công cụ trước), nhớ nội dung câu nói tự do, tự gửi tin
trò chuyện khi người dùng không nhắn, lời khuyên mua bán một mã hay quỹ cụ thể.

## 2. Chỗ đứng trong luồng tin

Thứ tự hiện tại của `interface/chitieu/bot.py: respond` giữ nguyên tới bước "hiểu bằng AI":

```
lệnh /… → câu bot đang hỏi dở (on_reply) → "ok/thôi" với thẻ (short_reply) → mua bán cổ phiếu/quỹ bằng luật → quick (không tiêu gì)
→ quick_edit → câu hỏi về sổ chi tiêu bằng luật (hoi) → [PLANNER Ở ĐÂY] → ask_ai hiểu một việc → guard/hướng tiền/số mơ hồ/risk → ghi
```

Planner chỉ nhận tin **mà luật code không xử lý được** và thuộc một trong ba nhóm:

| Nhóm | Dấu hiệu bằng luật (không tốn AI) | Đường đi |
|---|---|---|
| Câu hỏi | `is_question` đúng nhưng `about_spending` sai, hoặc hỏi nhiều mảng (nợ, quỹ, kế hoạch) | planner → công cụ → trả lời |
| Xã giao, khái niệm | không có số tiền, không khớp lệnh/từ khóa việc (nay rơi vào `unsure`) | planner → `tro_chuyen` |
| Việc ghi | có số tiền hoặc từ khóa việc | **không qua planner**, `ask_ai` như hiện nay |

Nhờ vậy việc ghi nhanh (`cà phê 35k`) không đổi và không thêm lượt AI. Lượt AI của planner chỉ tốn khi câu thật sự cần.

## 3. Giao thức hai lượt

### 3.1 Lượt 1: kế hoạch (AI trả JSON, `ai.chat`, `max_tokens` 400)

Đầu vào: lời dặn cố định (mục 3.4), danh mục công cụ (tĩnh), ngày hôm nay, tóm tắt hội thoại (mục 5), câu người dùng. **Không có số
liệu cá nhân** ở lượt này.

Đầu ra, đúng một JSON:

```json
{"y_dinh": "hoi_so" | "tro_chuyen" | "ghi_viec" | "hoi_lai" | "ngoai_pham_vi",
 "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang_truoc"}}],
 "hoi_lai": "câu hỏi ngắn (chỉ khi y_dinh = hoi_lai)",
 "chu_de": "chi_tieu | no | tai_san | du_phong | ngan_sach | dau_tu | chung"}
```

- `y_dinh = ghi_viec`: planner nhận ra đây là việc ghi; code chuyển sang `ask_ai` như cũ (planner không điền trường việc).
- `cong_cu`: tối đa 3 phần tử, mỗi tên phải có trong bảng công cụ, mỗi tham số phải qua kiểm của công cụ; sai thì bỏ phần tử đó.
- Mọi khóa lạ, kiểu sai, JSON hỏng: coi như lượt 1 lỗi, xuống bậc dự phòng (mục 7), **không thử lại** (tiết kiệm lượt).

### 3.2 Chạy công cụ (code, không AI)

Code chạy từng công cụ trong `cong_cu` (`services/troly/tools.run_plan`), mỗi công cụ trả `{"so_lieu": {...}, "nhan": {mã: tên}}`; câu mẫu dựng bằng `tools_view.template` (mục 4). Lỗi một
công cụ thì bỏ công cụ đó, ghi `[lỗi]` ra stderr; hết công cụ thì xuống bậc dự phòng.

### 3.3 Lượt 2: soạn câu trả lời (`ai.chat`, `max_tokens` 500) hoặc dùng mẫu chữ

- Tin có số liệu: code **ghép mẫu chữ** từ kết quả các công cụ (`template_all`, luôn có, đúng số). AI chỉ được gọi để viết lại mượt hơn khi còn
  hạn mức (bậc 0 ở mục 7); câu AI viết phải qua kiểm số (PR 3.5), không qua thì dùng mẫu.
- `tro_chuyen` (không có công cụ): lượt 2 chính là lượt 1 nếu AI đã kèm câu trả lời; để tiết kiệm lượt, lượt 1 của `tro_chuyen`
  được phép có trường `"cau"` (≤ 600 ký tự) thay cho lượt 2. Câu này phải qua rào chắn (mục 6).

Mỗi tin tốn **tối đa 2 lượt AI**: 1 (kế hoạch) + 1 (soạn). Tin xã giao thường chỉ 1.

### 3.4 Lời dặn cho AI (tóm tắt, bản đầy đủ viết ở PR 3.1/3.4)

Vai trò, danh mục công cụ với tham số, ví dụ ngắn mỗi `y_dinh`, và các điều cấm: không bịa số, không nêu mã cổ phiếu/quỹ cụ thể
làm lời khuyên, không hứa lợi nhuận, không tự gọi công cụ ngoài danh mục. Lời dặn không chứa tên hay số của người dùng.

## 4. Bảng công cụ (`services/troly/tools.py`, PR 3.3)

Mỗi công cụ chỉ **đọc**, tái dùng service sẵn có, trả dữ liệu có cấu trúc (số nguyên đồng, ngày ISO). Câu mẫu chữ do lớp presentation dựng từ
kết quả (`presentation/troly/tools_view.py: template`), không nằm trong công cụ (services không dựng chữ).

| Công cụ | Tham số | Dữ liệu trả (rút gọn) | Dùng lại |
|---|---|---|---|
| `chi_theo_ky` | `ky`: `ngay` · `tuan` · `thang` · `thang_truoc` · `YYYY-MM` | chi, thu, trả gốc nợ, lãi/lỗ đầu tư, số khoản, TB mỗi ngày, số ngày có ghi | `services/chitieu/report.report_data`, `domain/chitieu/flow` |
| `chi_theo_nhom` | `nhom` (tên nhóm), `ky` | tổng và số khoản của nhóm, % trên tổng chi, so với kỳ trước (theo quy tắc `compare_line`) | như trên |
| `tien_do_ngan_sach` | `ky` (mặc định tháng này) | mỗi nhóm có ngân sách: đã chi, hạn mức, % | `services/chitieu/budget.all_progress` |
| `moi_ngay_duoc_tieu` | không | mức mỗi ngày, hôm nay còn, kỳ lương | `services/kehoach/plan.spendable` |
| `ke_hoach_chia_luong` | không | thu kỳ, nợ cần trả, chi tiêu dự kiến, quỹ dự phòng, đầu tư, phần dư | `services/kehoach/plan.numbers` |
| `tai_san` | không | tổng theo loại (tiền, tiết kiệm, cổ phiếu, quỹ, vàng…), tổng nợ, tài sản ròng | `services/taisan/valuation.valuation` |
| `no` | không | tổng nợ còn, mỗi tháng phải trả, từng khoản (mã `N1…`): còn, lãi, dự kiến xong | `services/no/debt` |
| `quy_du_phong` | không | số dư, mục tiêu, số tháng chi, cần mỗi tháng, hạn | `services/duphong/reserve.status` |
| `dau_tu_quy` | không | giá trị, đã góp, lãi/lỗ, kế hoạch tháng, nên mua | `services/dautu/status.status` |

Quy tắc chung:

- Công cụ nào thiếu dữ liệu (chưa đặt lương, chưa có quỹ…) trả `{"thieu": "lý do"}` thay vì số suy đoán (nguyên tắc "thiếu dữ liệu thì
  nói thiếu").
- Số trả về là số **code đã tính**; AI không được tự cộng trừ. Câu hỏi so sánh (nhiều hơn bao nhiêu) thì công cụ trả sẵn chênh lệch.
- Công cụ không nhận câu tự do của người dùng, chỉ nhận tham số đã qua danh sách trắng.
- Khi thêm công cụ mới: thêm một dòng ở bảng này, một ca vào bộ đo (PR 4.x), và dòng "những gì gửi ra" ở mục 6.

## 5. Trí nhớ hội thoại ngắn (PR 3.2)

`repositories/troly/memory.py`, khóa khai báo ở `repositories/keys.py`: tối đa **6 lượt**, hết hạn **30 phút** sau lượt gần nhất.
Mỗi lượt chỉ lưu **nhãn**, không lưu chữ người dùng gõ hay chữ AI viết:

```json
{"luot": [{"luc": "2026-11-29T10:05:00+07:00", "y_dinh": "hoi_so", "chu_de": "chi_tieu",
           "cong_cu": [{"ten": "chi_theo_ky", "tham_so": {"ky": "thang"}}]}]}
```

Dùng để hiểu "còn tháng trước thì sao?": lượt 1 nhận bản tóm tắt này (không có câu cũ), thấy lượt trước gọi `chi_theo_ky(thang)`, nên trả
`chi_theo_ky(thang_truoc)`. Câu không liên quan thì AI bỏ qua. Gõ một lệnh `/…` bất kỳ thì bộ nhớ bị xóa (như `forget` của câu đang hỏi dở), hoặc hết 30 phút.

## 6. Dữ liệu gửi cho AI (quyết định B)

Quyết định B của kế hoạch: **giữ mức gửi hiện tại cho việc ghi sổ; planner chỉ gửi số tổng hợp, không gửi ghi chú tự do và tên riêng.**
Gói miễn phí của Gemini có thể dùng nội dung gửi lên để cải thiện sản phẩm của Google, nên mặc định coi mọi thứ gửi đi là không riêng tư.

| Dữ liệu | Việc ghi sổ (`ask_ai`, như hiện nay) | Planner lượt 1 | Planner lượt 2 |
|---|---|---|---|
| Câu người dùng nguyên văn | có | có (bắt buộc, không tránh được) | không (chỉ gửi lại nếu cần chọn giọng, ≤ 200 ký tự) |
| Ngày hôm nay | có | có | có |
| Tên tài khoản, sổ tiết kiệm, khoản nợ, quỹ (không kèm số) | **có** (để khớp tên: `personal_context`) | **không** | không |
| Số liệu cá nhân (số dư, nợ, chi tiêu) | chỉ khi là câu hỏi: `finance_facts` (có tên tài khoản, tên khoản nợ kèm số) | không | **số tổng hợp**, nhãn tên thay bằng mã |
| Ghi chú tự do của khoản chi | không | không | không |
| Tên người (vay ai, cho ai vay) | trong câu người dùng gõ | trong câu người dùng gõ | **mã** `N1`, `A1`… |
| Số tài khoản, mã thẻ, địa chỉ | không | không | không |
| Tóm tắt hội thoại | không | nhãn (mục 5) | nhãn |

Thay tên bằng mã ở lượt 2: công cụ trả `nhan: {"N1": "chú Tư"}` cho code; chữ gửi AI chỉ có `N1`; câu AI viết có `N1` thì code đổi
lại tên thật **sau khi** nhận câu trả lời. Nhờ đó tên người không rời máy mà câu trả lời vẫn tự nhiên.

Việc phải làm khi code (không nằm ngoài kế hoạch, ghi lại để không sót): `finance_facts` hiện gửi tên tài khoản và tên khoản nợ kèm số
cho câu hỏi tình hình tài chính. PR 3.4 chuyển nó sang đường planner (mã thay tên) và bỏ hàm đó khỏi đường `ask_ai`; trong lúc chờ,
đường cũ giữ nguyên hành vi (không phải rò rỉ mới).

Rào chắn nội dung câu trả lời (`tro_chuyen` và soạn lượt 2), kiểm bằng code, không chỉ bằng lời dặn:

1. Cấm nêu mã chứng khoán hay mã quỹ làm lời khuyên: mọi chuỗi giống mã (3 chữ hoa) không nằm trong tập mã người dùng đang giữ hoặc
   vừa nhắc trong câu hỏi thì thay bằng mẫu "thông tin chung".
2. Cấm cụm hứa hẹn: "chắc chắn lãi", "cam kết", "không rủi ro", "sẽ tăng", "nên mua", "nên bán", "nên đầu tư vào" (so trên chữ bỏ dấu);
   có thì thay cả câu bằng mẫu.
3. Câu giải thích khái niệm kết bằng chân tin cố định: `Thông tin chung, không phải khuyến nghị đầu tư` (`domain/nhandinh/rules.DISCLAIMER`).
4. Độ dài tối đa 600 ký tự; vượt thì cắt ở câu cuối trọn câu.

## 7. Hạn mức và bậc dự phòng (PR 3.6)

Một bộ đếm lượt AI mỗi ngày ở **một nơi** (`repositories/troly/usage.py`, khóa `keys.ai_usage` đã có), mọi lời gọi `ai.chat` đi qua. Hiện tại
docstring `infrastructure/ai.py` ghi 50 lượt/ngày còn `CLAUDE.md` từng ghi 80. **Đã chọn 50** (số nhỏ hơn, an toàn; `AI_DAILY_LIMIT` đổi được không cần sửa code), `CLAUDE.md` đã sửa theo. Bộ đếm ghi cả số lần nhà cung cấp báo hết lượt (429) mỗi ngày; xem ở `/nhom` (dòng ✨ AI). Sau một tuần dùng thật, nếu 429 chỉ xuất hiện khi dùng gần hết 50 thì giữ, nếu xuất hiện sớm hơn thì hạ số.

Ưu tiên khi hạn mức hao dần (phần trăm trên hằng số đã chọn):

| Dùng | Việc còn được gọi AI |
|---|---|
| dưới 60% | tất cả: ghi sổ, đọc ảnh, planner hai lượt, xã giao, nhận xét, nhận định tự gửi, xếp nhóm bằng AI |
| 60% – 80% | ghi sổ, đọc ảnh, planner (lượt 2 dùng mẫu chữ), xếp nhóm; **tắt** xã giao, nhận xét, nhận định tự gửi |
| 80% – 95% | ghi sổ và đọc ảnh |
| từ 95% | không gọi AI: luật code, rồi nút gợi ý |

Hạ bậc **luôn nói ra** ("AI đang hết lượt hôm nay, mình trả lời bằng số liệu có sẵn…"), không im lặng. Bậc dự phòng của một tin:
planner thành công → AI lỗi/bận ở lượt 1 → `about_spending` thì `hoi` bằng luật → còn lại `cannot_answer` kèm nút Tài sản / Nợ / Chi
tiêu. Lượt 2 lỗi thì dùng mẫu chữ (số liệu vẫn đúng). Giữ nguyên nguyên tắc "AI lỗi hay bận thì bot hỏi lại bằng nút, không tự đoán".

Ngân sách thời gian mỗi tin: toàn bộ lượt xử lý nằm trong `ai.deadline(50)` đã có; mỗi lượt AI `timeout` 15 giây, `budget` 25 giây; lượt 2
chỉ chạy khi còn ít nhất 10 giây (`ai.time_left()`), không thì dùng mẫu.

Ngân sách token mỗi tin (ước, để cắt khi thiết kế lời dặn): lượt 1 vào khoảng 1.200 token (lời dặn 800, công cụ 250, ngữ cảnh 100, câu
hỏi 50), ra tối đa 400; lượt 2 vào khoảng 900 (số liệu 600, câu hỏi 150, hướng dẫn 150), ra tối đa 500.

## 8. Kiểm số (PR 3.5) và ghép với thẻ (PR 3.7)

- Mọi số tiền trong câu AI viết lượt 2 phải **khớp một giá trị** trong `so_lieu` của công cụ đã chạy (so sau khi chuẩn hóa `35k`,
  `1,2tr`, `35.000đ` về số nguyên, sai số làm tròn ≤ 1% hoặc ≤ 1.000đ). Một số không khớp thì **thay cả câu** bằng mẫu của công cụ.
- Tỉ lệ phần trăm và số ngày kiểm tương tự với các trường tương ứng.
- Việc ghi do planner đề xuất (`y_dinh = ghi_viec`) chỉ chuyển sang `ask_ai`; từ đó đi qua `risk.decide`, `ask_direction`,
  `ambiguous_amount`, thẻ như mọi tin. **Không có đường ghi riêng cho planner**; PR 3.8 rà soát điều này.

## 9. Kế hoạch PR theo thiết kế

| PR | Nội dung | Ghi chú |
|---|---|---|
| 3.1 | `tro_chuyen`: xã giao và giải thích khái niệm chung, qua rào chắn mục 6 | tách luật `domain/troly/guardrails.py` |
| 3.2 | Trí nhớ ngắn (mục 5) | khóa mới trong `keys.py`, test `tests/test_keys.py` |
| 3.3 | Bảng công cụ (mục 4) | chưa nối vào luồng, chỉ có test từng công cụ |
| 3.4 | Planner hai lượt (mục 3), nối vào `respond` sau `hoi` | 🔁 Opus; chuyển `finance_facts` sang mã thay tên |
| 3.5 | Kiểm số (mục 8) | thay câu có số lệch bằng mẫu |
| 3.6 | Bộ đếm một nơi, bậc dự phòng (mục 7) | sửa lệch 50/80 sau khi đo |
| 3.7 | Ghép với `risk.py`, thẻ, hoàn tác | test: planner không có đường ghi riêng |
| 3.8 | Rà soát cuối | đường ghi không qua `risk.py`, số không qua kiểm, dữ liệu vượt mục 6 |

## 10. Cách kiểm thử

- Unit thuần: lược đồ JSON (khóa lạ, kiểu sai, quá 3 công cụ), từng công cụ với kho giả (`tests/harness.py`), kiểm số, rào chắn, bộ nhớ.
- Có AI giả: `h.AI.replies` trả sẵn JSON kế hoạch và câu soạn; test đường đi đủ hai lượt, đường lượt 2 lỗi dùng mẫu, đường lượt 1 lỗi
  xuống `cannot_answer`.
- Quyền riêng tư: test chặn gửi tên riêng, ghi chú tự do ở lượt 2 (bắt chuỗi gửi vào `ai.chat` và kiểm không chứa tên đã khai).
- Không chạy bộ đo thật trong PR 3.x (hạn mức Gemini miễn phí); giai đoạn 4 làm bộ ca ghi sẵn (`tests/data/planner_fixtures`) và chạy
  thật theo lát nhỏ.

## 11. Rủi ro và câu hỏi còn mở

| Rủi ro | Cách giảm |
|---|---|
| AI chọn sai công cụ | tên và tham số qua danh sách trắng; sai thì bỏ; thiếu công cụ thì hỏi lại hoặc xuống `cannot_answer` |
| AI bịa số trong câu trả lời | luôn có mẫu chữ do code dựng; kiểm số trước khi gửi |
| Lời khuyên đầu tư lọt qua | rào chắn bằng code (mục 6), chân tin cố định, không có công cụ đưa danh sách mã |
| Planner làm chậm | tối đa 2 lượt, trong `ai.deadline(50)`; lượt 2 chỉ chạy khi còn ≥ 10 giây |
| Hết hạn mức làm bot "câm" | bậc dự phòng ở mục 7, luôn nói rõ |
| Tên người rò ra ngoài | mã thay tên ở lượt 2, test bắt chuỗi gửi đi |

Câu hỏi còn mở cho người dùng (có mặc định, không chặn PR 3.1–3.3):

1. Có cho bot trả lời xã giao bằng AI không (tốn lượt, ít giá trị)? Mặc định: **có**, tắt đầu tiên khi hạn mức dùng quá 60%.
2. Có cần lệnh tắt hẳn AI cho dữ liệu riêng (`/ai tat`, bot chỉ dùng luật)? Mặc định: **thêm ở PR 3.6** vì rẻ.
3. Hằng số hạn mức: 50 hay 80? Mặc định 50 tới khi PR 3.6 đo.

# Bot chi tiêu: một tin nhắn đi qua những đâu

Code không gửi mọi tin cho LLM. Các bước dùng luật (code) chạy trước, theo thứ tự trong `bot.respond (interface/chitieu)`. LLM (Gemini
gói miễn phí, OpenRouter dự phòng) chỉ được gọi ở các ô màu cam.

```mermaid
flowchart TD
    U([📱 Tin nhắn Telegram]) --> W[api/chitieu.py<br/>webhook]
    W --> D{interface/chitieu/dedupe:<br/>tin đã nhận trước đó,<br/>hoặc bấm đúp một nút?}
    D -- trùng --> X[Bỏ qua, vẫn trả 200]
    D -- mới --> P{Ảnh?}
    P -- có --> V[🤖 LLM đọc ảnh<br/>docanh.py]
    V --> VK{Loại ảnh}
    VK -- hóa đơn, chuyển khoản --> REC
    VK -- lệnh quỹ, mua vàng, bán cổ phiếu --> CARD
    P -- chữ --> R

    subgraph R [interface/chitieu/bot.respond: luật đi trước, theo thứ tự]
        R1{Nút dưới ô chat?<br/>🏠 💰 🎯 💬} -- có --> S[Mở màn hình]
        R1 -- không --> R2{Nhiều dòng,<br/>dòng nào cũng /lệnh?}
        R2 -- có --> CMD[Chạy từng lệnh]
        R2 -- không --> R3{/lệnh?}
        R3 -- có --> CMD
        R3 -- không --> R4{Bot đang hỏi dở?<br/>troly.on_reply}
        R4 -- có --> R4a{Code đọc được<br/>câu trả lời ngắn?}
        R4a -- được --> NEXT[Hỏi tiếp / thẻ / làm]
        R4a -- không --> L1[🤖 LLM hiểu lời sửa]
        L1 --> NEXT
        R4 -- không --> R5{mua/bán cổ phiếu<br/>đúng mẫu?}
        R5 -- có --> TR[Ghi giao dịch]
        R5 -- không --> R6{mua VMEEF 3tr…?}
        R6 -- có --> FO[Ghi lệnh quỹ]
        R6 -- không --> R7{hôm nay không tiêu…?}
        R7 -- có --> NS[Đánh dấu không tiêu]
        R7 -- không --> R8{Câu hỏi?}
        R8 -- hỏi về chi tiêu đã ghi<br/>(about_spending: chi, tiêu, tốn,<br/>tên nhóm, món đã học) --> Q[phantich.hoi]
        R8 -- câu hỏi khác, xã giao,<br/>khái niệm (không có số tiền,<br/>không có chữ báo hiệu việc) --> PL
        R8 -- có chữ báo hiệu<br/>quỹ, nợ, vàng, chuyển… --> L2
        R8 -- khoản chi thường --> GD{domain/chitieu/guard:<br/>dự định, câu hỏi giả định,<br/>tin bot bị dán lại?}
        GD -- có --> GA[Hỏi lại bằng thẻ 💸/❌,<br/>tin bot dán lại thì không ghi]
        GD -- không --> REC
    end

    PL[🤖 Planner lượt 1<br/>JSON kế hoạch: y_dinh, công cụ] --> PY{y_dinh}
    PY -- hoi_so --> PT[Code chạy công cụ chỉ đọc<br/>services/troly/tools, tối đa 3]
    PT --> PC[🤖 Lượt 2 soạn câu từ số liệu đã che tên<br/>rào chắn + kiểm số khớp số liệu,<br/>không khớp thì câu mẫu do code dựng]
    PY -- tro_chuyen --> PG[Rào chắn: không mã chứng khoán,<br/>không hứa hẹn, chân tin]
    PY -- hoi_lai --> PA[Hỏi lại qua rào chắn<br/>+ nút Tiền, Nợ, Chi tiêu]
    PY -- ngoai_pham_vi --> NA
    PY -- ghi_viec --> L2
    PL -. lỗi, kế hoạch hỏng .-> NA

    Q --> L3[🤖 LLM đổi câu hỏi<br/>thành bộ lọc]
    L3 -. lỗi .-> QR[Luật đơn giản]
    L3 --> QA[Code tính số liệu, trả lời]
    QR --> QA

    L2[🤖 LLM hiểu câu thành việc<br/>troly.ask_ai → JSON] --> CK[Code soát lại:<br/>bỏ trường lạ, đối chiếu số tiền]
    L2 -. lỗi .-> UN[Hỏi lại bằng nút<br/>hoặc ghi như khoản chi]
    L2 -. lỗi, câu hỏi ngoài sổ chi tiêu .-> NA[Nói thật: chưa trả lời được,<br/>kèm nút Tiền, Nợ, Chi tiêu]
    CK --> J{Loại việc}
    J -- chi thường --> GD
    J -- thiếu thông tin --> ASK[Hỏi từng trường<br/>có nút chọn nhanh]
    J -- xem / hỏi --> S
    J -- đủ thông tin --> CARD[Thẻ 'Mình hiểu là…'<br/>✅ / ✏️ / ❌]
    ASK --> CARD
    CARD -- bấm ✅ --> ACT[Code thực hiện:<br/>quỹ, vàng, nợ, tiết kiệm,<br/>chuyển tiền, đối chiếu…]

    REC[Ghi khoản chi/thu<br/>code đọc số tiền, ngày] --> G{Nhóm?}
    G -- từ khóa, đã học --> OK[✅ Đã ghi]
    G -- lạ --> L4[🤖 LLM đoán nhóm ✨]
    L4 -. lỗi .-> ASKG[Hỏi nhóm bằng nút]
    L4 --> OK

    classDef llm fill:#ffe0b2,stroke:#e65100,color:#000
    class V,L1,L2,L3,L4 llm
```

| Bước | Ai làm | Khi nào |
|---|---|---|
| Nút, /lệnh, câu trả lời ngắn, mua/bán đúng mẫu, «không tiêu» | Code | Mọi lúc, không cần LLM |
| Khoản chi thường («cà phê 35k») | Code đọc số tiền; LLM chỉ đoán nhóm khi gặp ghi chú lạ | Phần lớn tin nhắn |
| Câu hỏi về chi tiêu | LLM đổi câu hỏi thành bộ lọc, **code tính số** | Câu có dấu hỏi, «bao nhiêu», «nhiều nhất»… |
| Câu hỏi về số liệu của bạn (nợ, tài sản, quỹ, kế hoạch, chi theo kỳ) | **Planner**: LLM chọn tối đa 3 công cụ chỉ đọc, **code tính số**, LLM soạn câu từ số liệu đã che tên, code kiểm lại số (không khớp thì câu mẫu) | Câu hỏi mà luật sổ chi tiêu không trả lời được |
| Xã giao, giải thích khái niệm chung | Planner lượt 1 (kèm câu trả lời), code lọc: không mã chứng khoán, không hứa hẹn, không số tiền bịa, có chân tin | Câu không có số tiền, không có chữ báo hiệu việc |
| Việc tài chính (quỹ, vàng, nợ, chuyển tiền…) | **LLM hiểu ý** (không kèm số liệu cá nhân), code soát lại, người dùng bấm ✅ | Câu có chữ báo hiệu hoặc không có số tiền |
| Ảnh | LLM đọc ảnh | Mọi ảnh |

Bấm nút không bao giờ gọi LLM. LLM không bao giờ tự ghi gì: việc nào LLM hiểu ra cũng phải qua thẻ ✅, trừ khoản chi
thường (ghi ngay, có nút ✏️ sửa nhóm, ❌ xóa).

## Chính sách rủi ro khi ghi tiền (`domain/chitieu/risk.py`)

Mọi đường ghi tiền, dù do luật hay AI hiểu, qua cùng một chính sách trước khi ghi:

| Mức | Khi nào | Bot làm |
|---|---|---|
| Ghi ngay | khoản chi đến 2tr, một số tiền, ngày không ở tương lai, không phải dự định hay câu hỏi; khoản thu gõ «+» | ghi, có nút ❌ Xóa (hoàn tác trong 24 giờ) |
| Hỏi lại | chi trên 2tr, nhiều số tiền trong một dòng, ngày chưa tới, dự định, giả định, đọc từ ảnh, mọi việc đổi tài sản, nợ, đầu tư | thẻ «Mình hiểu là…» hoặc «Kiểm tra lại», bấm ✅ mới làm |
| Xác nhận hai lần | một khoản từ 50tr trở lên (thường gõ thừa số 0), kể cả sửa số tiền thành số đó, kể cả khi AI bận | bấm ✅ hai lần |

Planner không có đường ghi riêng: việc ghi do planner nhận ra (`ghi_viec`) đi tiếp đường cũ tới thẻ. Test khóa điều này: `tests/test_planner_chi_doc.py`.

## Hạn mức AI và bậc dự phòng (`domain/troly/budget.py`)

Mọi lượt gọi AI thành công được đếm chung (`repositories/troly/usage.py`), mốc 50 lượt mỗi ngày (`AI_DAILY_LIMIT`). Dùng tới 60% thì tắt xã giao, nhận xét, nhận định tự gửi và lời soạn lượt 2 (số liệu vẫn trả bằng câu mẫu); 80% thì chỉ còn hiểu câu ghi sổ và đọc ảnh; 95% thì không gọi AI. Mỗi lần hạ bậc bot nói rõ trong câu trả lời. AI lỗi hay bận ở bất kỳ bậc nào: câu hỏi về chi tiêu đã ghi do luật trả lời, câu khác nói thật là chưa trả lời được kèm nút Tiền, Nợ, Chi tiêu; tin có số tiền thì hỏi lại bằng thẻ (có nút ghi chi, ghi thu), không tự đoán. Bộ đo chất lượng dùng khóa riêng `GEMINI_BENCH_KEY`, không đếm vào hạn mức này.

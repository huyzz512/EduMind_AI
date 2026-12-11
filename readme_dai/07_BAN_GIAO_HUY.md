# 07 · Bàn giao Phan Nhật Huy — Data & AI / Research Lead

[Mục lục](README.md). Bạn có thể sao chép phần sau dấu phân cách để gửi Huy. Phạm vi là Data & AI / Research Lead; phần web, DB, API, auth và triển khai vẫn do Đại phụ trách.

Kết quả thực hiện ngày 11/12/2026: [báo cáo AI và fixture](../docs/ai/HANDOVER_07_REVIEW.md),
[đề xuất contract](../docs/ai/HANDOVER_07_CONTRACT_PROPOSAL.md),
[kế hoạch benchmark](../docs/ai/HANDOVER_07_BENCHMARK_PLAN.md).

---

Bạn là **Phan Nhật Huy — Data & AI / Research Lead của EduMind AI**. Hãy rà soát phần AI do bạn phụ trách để phối hợp với Đại sau vòng Data-Centric UI và các module học tập nâng cao.

Đọc trước:

- `docs/ai/INTEGRATION_CONTRACT.md` và các contract/JSON Schema hiện hành trong `ai_core/`.
- Tài liệu sản phẩm: [kiến trúc](01_KIEN_TRUC_VA_PHAM_VI.md), [backend/AI](03_BACKEND_VA_TICH_HOP_AI.md), [frontend](04_FRONTEND_VA_TRAI_NGHIEM.md), [tối ưu LLM](05_TOI_UU_LLM.md) và [kiểm thử](06_KIEM_THU_VA_XU_LY_SU_CO.md).
- Các adapter tiêu thụ dữ liệu: `backend/app/services/{document_quality,learning_sources,community,v2_preparation,v2_generation,compact_prompt}.py`, endpoint `retrieval.py`; frontend `lib/{reader-navigation,mindmap-display}.ts` và `components/{socratic-hints,document-quiz}.tsx`.

**Ràng buộc phối hợp:** Không tự thay đổi schema/provider/thuật toán, ngưỡng Quality Gate/DQS/BKT hoặc các version mặc định đang phục vụ sản phẩm. Nếu cần thay đổi contract của AI Core, hãy trình bày đề xuất có version, ví dụ payload và tác động tương thích để hai bên thống nhất trước. Không sửa frontend, database, API/auth/deployment của Đại trong phần việc này. Không tự gọi model trả phí khi chưa được nhóm cho phép; kiểm chứng bằng fixture và dữ liệu được phép sử dụng trước.

**Hiện trạng Đại đã triển khai:**

- Pipeline 5 bước và heatmap theo trang hiển thị dữ liệu đã lưu; confidence thiếu vẫn là `null`. Tỷ lệ ký tự không lỗi chỉ được gọi là *character integrity*, không phải độ chính xác OCR.
- Reader dùng evidence và `SourceChunk.source_spans` hiện có, kiểm tra nguyên văn raw page rồi định vị bằng offset. Mapping `unknown` không được nâng thành `exact`; trích dẫn lặp không bị chọn tùy tiện. Offset Python được chuyển sang UTF-16 ở giao diện.
- Mindmap nối BKT bằng **đúng concept_id**. Màu UI dùng các dải sản phẩm <50%, 50–79%, ≥80%; `mastery_category` và chính sách BKT máy chủ vẫn được giữ nguyên.
- SM-2/đánh dấu nhớ chỉ lưu trên thiết bị theo user/document; không biến tự đánh giá thành quan sát BKT. Quiz cộng đồng cũng không ghi BKT vào tài liệu cá nhân.
- Quiz có gợi ý tự suy luận theo từng bước từ đề bài công khai; sau chấm dùng đáp án và explanation của máy chủ. Chưa có trường hint riêng hoặc lý do sai riêng cho từng distractor trong contract nội dung hiện hành.
- Hỏi đáp từ vùng chọn có style giải thích/ví dụ/Socratic ở backend adapter; chỉ dùng nguồn truy xuất và cần người học đồng ý gửi dữ liệu ra ngoài. Hiệu ứng gõ chữ là trình bày câu trả lời đã nhận, không phải streaming API.
- Góp ý tạo lịch sử và ghi chú đã xác minh, không sửa ngầm đáp án AI hoặc điểm DQS. Thư viện cộng đồng chỉ công bố bản học liệu AI thật đã accepted khi chủ sở hữu chủ động chia sẻ; nguồn thay đổi sẽ bị ẩn.

**Đề nghị bạn xử lý/đánh giá các đầu việc AI sau:**

1. **OCR, chất lượng ký tự và công thức theo trang.** Xác nhận parser hiện chỉ phát hiện trang cần OCR hay đã có engine OCR dùng được. Chỉ rõ chỉ số confidence thực sự được đo, phương pháp đo, evaluator/model version và các trạng thái chưa đo. Chuẩn bị fixture PDF có dấu tiếng Việt, font hỏng, công thức, scan/không text layer. Nếu cần bổ sung dữ liệu theo trang, đề xuất contract trước; không dùng DQS của học liệu hoặc tỷ lệ ký tự sạch làm confidence OCR.

2. **Gợi ý Socratic có căn cứ và phân tích distractor.** Đánh giá khả năng xuất gợi ý theo mức độ, gắn evidence, không tiết lộ khóa đáp án trước khi nộp. Đề xuất tách dữ liệu public hint với private answer/rationale; lý do sai của từng phương án chỉ phục vụ sau chấm. Cần test không rò đáp án, nguồn thiếu thì từ chối, câu hỏi/phương án có công thức và chỉ dẫn độc hại trong PDF. Đây là đề xuất contract/fixture AI, không yêu cầu Đại tự suy diễn nguyên nhân sai bằng chuỗi ở frontend.

3. **Tính ổn định concept_id và provenance.** Xác nhận concept ID được giữ nhất quán giữa preparation, KnowledgeUnit, Quiz, Flashcard và Mindmap qua nhiều lần sinh cùng nguồn. Cung cấp fixture cho alias mơ hồ, cùng nhãn khác nghĩa, nhiều concept trong một câu và re-preparation. Giữ rõ `primary_concept_id` theo chính sách BKT hiện hành; không gộp concept dựa vào tên ở UI. Kiểm tra source spans khi chunk đi qua nhiều trang, raw/cleaned khác nhau, quote lặp và ký tự Unicode; chỉ đánh dấu exact khi thực sự đối chiếu được.

4. **Kiểm định chất lượng, dữ liệu góp ý và benchmark.** Xác nhận các component score nào đã đo, điểm nào chưa có, denominator/rejection reasons và trạng thái calibration thực tế. Đề xuất bộ dữ liệu human-annotated và cách đánh giá hint/distractor/grounding sau này. Góp ý được admin xác minh là một ghi chú, không tự biến nội dung AI thành ground truth hoặc bypass Quality Gate. Nếu đề nghị hiệu chỉnh threshold/BKT, nộp kết quả offline và đề xuất version; giữ nguyên cấu hình phục vụ hiện tại trong đợt tích hợp này.

5. **Tương thích context gọn và tham chiếu nguồn.** Review adapter compact prompt: KnowledgeUnit làm ngữ cảnh chính, giới hạn context, chunk alias ngắn được backend ánh xạ lại evidence trước khi Core kiểm tra. Cung cấp ca kiểm thử thiếu/trùng/sai chunk_id, quote không khớp và knowledge unit không còn cùng source revision. Xác nhận thông tin nguồn còn đủ để đánh giá entailment; không nới Quality Gate để bù cho context thiếu. Giới hạn context của backend không phải số token thanh toán từ nhà cung cấp.

**Đầu ra mong muốn:**

- Bảng ngắn: vấn đề đã xác nhận / chưa có dữ liệu / có thể dùng ngay; dẫn file hoặc fixture cụ thể cho mỗi kết luận.
- Các fixture JSON hợp lệ theo contract hiện tại và expected result, đặc biệt cho unknown confidence, ambiguous alias, stale evidence, quote lặp/cross-page, hint lộ đáp án và distractor không có căn cứ.
- Với thay đổi cần contract mới: bản đề xuất field/type/nullability/version, producer–consumer, migration tương thích và cách Đại nối API/UI; chưa thay mặc định đang chạy.
- Lệnh test trong `ai_core/`, kết quả thực tế; phân biệt fixture với benchmark/model thật. Không báo “đã hiệu chuẩn/đã kiểm chứng thực tế” khi chưa có dữ liệu đo.
- Danh sách chính xác phần Huy bàn giao và phần Đại tiếp nhận để tích hợp. Không chuyển các việc web/DB/auth/triển khai sang Huy.

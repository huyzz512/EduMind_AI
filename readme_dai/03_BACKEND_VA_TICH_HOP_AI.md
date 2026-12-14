# 03 · Backend và tích hợp AI

[Mục lục](README.md) · [Tối ưu LLM](05_TOI_UU_LLM.md)

## 1. Auth, quyền và lưu trữ

- Browser dùng HttpOnly session cookie; không lưu JWT trong localStorage. API cũng hỗ trợ Bearer token cho client phù hợp. Cookie mutation kiểm tra Origin.
- `token_version` trong user và claim `tv` hỗ trợ logout-all/đổi mật khẩu; không nhầm với frontend chỉ xóa dấu đăng nhập. Đăng ký không tự cấp quyền admin.
- Document, pages, chunks, file và learning source có owner guard. Tài liệu không tồn tại/không thuộc quyền đều trả 404 ở các luồng riêng tư tương ứng.
- Upload kiểm tra PDF, giới hạn kích thước, hash và job; file không được phục vụ qua static public directory. Mặc định giới hạn upload 15 MiB theo config.
- Xóa tài liệu bị chặn 409 khi job active. Storage dùng quarantine rename trước commit, khôi phục nếu DB rollback, unlink sau commit; có path containment và DB cascade.
- Auth limiter dùng Redis nguyên tử khi đã cấu hình. Redis lỗi tạm trả 429/Retry-After thay vì tự nhân hạn mức theo replica; không tin X-Forwarded-For từ client.

Nguồn triển khai: `core/security.py`, `core/http_hardening.py`, `api/dependencies.py`, `services/storage.py` và endpoints auth/documents.

## 2. Luồng học liệu

1. Upload → job PDF → parse/clean → lưu pages/chunks và provenance.
2. Retrieval kiểm tra quyền, dùng index đúng model identity. Luồng tạo học liệu có auto-index; không yêu cầu người học lập chỉ mục thủ công trước mọi lần gọi.
3. Preparation/extraction tạo KnowledgeUnit và evidence; generation sử dụng nguồn hợp lệ.
4. Core Quality Gate quyết định accepted/needs_review/rejected. Backend lưu kết quả để audit, không tự duyệt.
5. Quiz cá nhân chọn pool accepted, snapshot câu hỏi; chỉ sau submit mới trả key/explanation. Quiz V1/V2 nối về concept hợp lệ của nguồn/revision và adapter BKT dùng chung.

Nộp lại cùng đáp án dùng kết quả đã lưu; đáp án khác sau nộp bị từ chối. Session/submission, answers và mastery nằm trong transaction. Bài V2 cũ thiếu concept mapping không được tự gán concept hoặc chạy lại BKT.

## 3. Pipeline V2 và lỗi

Job V2 dùng PostgreSQL queue, lease/token, heartbeat, backoff và idempotency; Redis wakeup có polling dự phòng. Preview V2 không tự thay đường phục vụ V1. Worker readiness, feature flag và trạng thái quality là các khái niệm riêng.

Frontend polling nối tiếp, dừng khi tab ẩn và đọc lại khi quay lại. Transport có deadline bao gồm response body; timeout phía browser không chứng minh worker đã dừng. Không tự gửi lại mutation có thể phát sinh phí.

AI/worker lỗi được map qua `frontend/lib/ai-errors.ts`, `vi-labels.ts`; giữ request ID, không hiển thị raw upstream body. Admin có API liệt kê/requeue job thất bại với giới hạn và kiểm tra điều kiện; không retry vô hạn.

## 4. Các nhóm API chính

Các đường dẫn dưới có prefix `/api/v1`. Payload/response đầy đủ xem Swagger và `backend/app/schemas/`.

| Nhóm | Đường dẫn tiêu biểu |
| --- | --- |
| Auth | `/auth/register`, `/auth/login`, `/auth/session-login`, `/auth/session-logout`, `/auth/me`, `/auth/logout-all`, `/auth/change-password` |
| Document | `/documents/upload`, `/documents`, `/documents/{id}`, các route file/pages/chunks/quality/jobs |
| Retrieval | `/retrieval/documents/{id}/index`, `/retrieval/search`, `/retrieval/answer` |
| Learning | `/learning/documents/{id}/generate`, `/artifacts`, `/topic-suggestions`, `/artifacts/{artifact_id}/sources` sau document prefix |
| Quiz | `/quiz/documents/{id}/sessions`, `/quiz/sessions/{id}/submit`, `/result` và `/quiz/me/{history,mastery,review-targets}` |
| Dashboard/Admin | `/dashboard/me/overview`, các route `/admin/` có RBAC |
| V2 | `/pipeline-v2/` cho trạng thái, jobs, preparation, generation/QA theo flag |

`/retrieval/answer` cần đồng ý external processing; hỗ trợ `response_style=answer|explain|example|socratic`. Backend kiểm tra cited chunk IDs. Style ví dụ chỉ dùng ví dụ có trong nguồn; nguồn thiếu phải nói rõ.

## 5. Data-Centric, review và version

`GET /documents/{id}/quality` tổng hợp quan sát đã lưu: trang, chunks, index, KnowledgeUnit, quyết định quality đúng revision và cảnh báo. Không gộp index của các model revision để tuyên bố embedding hoàn tất.

`DataPreparationReport` không tự cung cấp OCR accuracy từng trang. `diagnostics.extraction_confidence` chỉ được dùng khi có số đo hợp lệ; nếu thiếu, UI có thể hiển thị character integrity với nhãn riêng. Trang không có dữ liệu giữ trạng thái chưa đo.

Review dùng `GET/POST /learning/documents/{id}/reviews`; target là flashcard artifact hoặc quiz item mà backend tự resolve. Có revision và client request ID/fingerprint để chống gửi lặp; giới hạn pending theo học liệu/người gửi.

Admin dùng `/admin/content-reviews` và quyết định verified/dismissed. Người duyệt phải khác người gửi và đối chiếu nguồn hiện hành. Pending không tăng version; verified xuất bản **ghi chú** `v1.1`, `v1.2`… bằng khóa/giao dịch chống trùng. Không sửa ngầm AI payload, key, DQS hoặc BKT. Trang `/admin` đã có hàng đợi duyệt: đọc học liệu và dẫn chứng, nhập ghi chú, kiểm chứng hoặc đóng góp ý. `can_moderate` phản ánh quy tắc người duyệt độc lập; backend vẫn kiểm tra lại quyền, revision và nguồn khi ghi.

## 6. Thư viện cộng đồng

| API | Hành vi |
| --- | --- |
| `GET/POST /documents/{id}/community` | Owner lấy điều kiện công bố hoặc chủ động chia sẻ, xác nhận quyền |
| `GET /community?offset=0&limit=12` | Thành viên duyệt các bộ hợp lệ, phân trang |
| `GET/DELETE /community/{id}` | Đọc snapshot; chỉ owner được thu hồi, kể cả nguồn đã cũ |
| `PUT /community/{id}/vote` | Một phiếu/tài khoản/bộ, hỗ trợ bỏ phiếu |
| `POST /community/{id}/study` | Ghi nhận ôn thẻ; không tăng số lặp theo reload |
| `POST /community/{id}/quiz` | Chấm đủ câu ở server rồi mới trả key/explanation |

Chỉ công bố tối đa 40 Quiz/Flashcard **AI thật, accepted, evidence còn hợp lệ** từ `learning_artifacts`. Không tự công bố draft/bundle V2, PDF gốc, tài khoản hoặc raw metadata. Snapshot chỉ đọc; nguồn thay đổi/thu hồi/xóa thì không còn được phục vụ. Tác giả không tự tăng phiếu/lượt học. Quiz cộng đồng không ghi BKT vào tài liệu cá nhân.

## 7. Adapter đánh giá thủ công và danh tính concept

`concept_identity.py` là boundary chung của `learning.py` và `v2_quiz.py`: trim biên theo Core Identifier, giữ nguyên ID opaque phân biệt hoa/thường và thứ tự primary-first. Tên chỉ được giải quyết trong registry KnowledgeUnit bằng normalizer Core; alias trùng/không rõ bị từ chối. Không re-hash tên thành ID, gộp lịch sử chỉ vì cùng nhãn hoặc thay tham số/ngưỡng BKT. Quiz V2 vẫn lấy concept từ blueprint và preparation đúng document/revision.

`content_review.to_human_evaluation_record()` chuyển ghi chú thành `HumanEvaluationRecord` theo contract Core. Export ở `v2_qa_review_export.export_content_reviews()` bắt buộc owner/document scope, revision hiện hành, fingerprint candidate thật và crosswalk tới gold record do người vận hành cung cấp. Ghi chú verified mặc định vẫn xuất **draft, correctness/grounding uncertain**; nhãn `human_reviewed` cần nhãn rõ ràng, rubric, tác giả/thời gian đánh giá, người duyệt độc lập và nguồn real-model còn hợp lệ. Fixture không được nâng thành benchmark người chấm thật.

CLI xuất dự đoán `app.services.v2_evaluation_export` nhận thêm `--content-review-bindings PATH` (JSON array riêng tư):

```json
[{"review_id":"review-id","gold_record_id":"gold-id","rubric_version":"human-v1"}]
```

Để xuất nhãn human-reviewed, bổ sung `annotation_status`, `correctness`, `grounding`, `annotator_ref`, `reviewed_at` có timezone. Không lấy nhãn từ nội dung suggestion hoặc tự nhận tác giả là admin duyệt ghi chú. Packet thêm `content_human_evaluations.json` và thống kê trạng thái vào metadata; giữ kín vì có ID/fingerprint liên quan đáp án. V1 content reviews gắn LearningArtifact, **không được gán sang QA V2 không liên quan**; `QAReviewBundle` vẫn là contract riêng, không tự thêm gold cho QA. Export chỉ đọc DB, không gọi provider và không ghi đè thư mục xuất cũ.

## 8. Tương thích OpenAI và identity không dùng vector

`OpenAIProvider.generate()` chỉ gửi `reasoning.effort` cho họ o1/o3/o4/gpt-5, bỏ các biến thể `-chat-`. GPT-4o/GPT-4.1/model ID chưa biết không gửi trường này; giữ strict Structured Outputs, store=false, retry và telemetry. Mặc định Core/backend/V2 profiles/mẫu Docker là `gpt-4o-mini`, override môi trường vẫn độc lập. Profile GPT-4o dùng context window 128000, output budgets hiện hữu tối đa 8192; không nới quality threshold.

`services/preparation_identity.py` dùng chung cho preparation V2, generation V2 và tái sử dụng KnowledgeUnit ở V1. Revision đã cấu hình được giữ nguyên; không có revision thì embedding disabled → `none`, fixture_test → `fixture_test`. Chế độ vector real_model vẫn bắt buộc revision pin. Guard owner/document hash/chunk/model/prompt/revision và cache invalidation giữ nguyên; bật lại vector model cần preparation mới đúng identity. Không sửa thuật toán parsing/retrieval/gate/BKT hoặc cấu trúc contract. Các schema snapshot chỉ đồng bộ default model.

Hồi quy provider chuẩn/reasoning, budgets/routing và identity/stale guards được mô tả tại [06](06_KIEM_THU_VA_XU_LY_SU_CO.md). Không dùng kết quả mock để khẳng định gọi model thật thành công.

## 9. Tổng quan tài liệu và gợi ý chủ đề từ nguồn

`GET /learning/documents/{id}/mindmap-overview` kiểm tra ownership trước khi đọc; không gọi LLM, không tạo job và không sửa BKT. Ưu tiên Mindmap accepted có nguồn còn hợp lệ của V1/V2. Khi chưa có, trả `document_outline` từ đề mục/trang với cạnh `contains`; đây là quan hệ bố cục, không phải quan hệ tri thức. Không có chunk trả `insufficient_data` và chỉ dẫn xử lý/OCR. Sơ đồ bố cục giới hạn 24 đề mục, đọc tối đa 500 chunk để chặn đồ thị quá lớn; không tuyên bố đã hiển thị mọi khái niệm.

`GET /learning/documents/{id}/topic-suggestions` lấy heading/chủ thể định nghĩa thực có trong PDF; bỏ header thương hiệu, nhãn kiểm thử, câu dài và đề mục mẫu nguồn/đích. Topic từ artifact cũ chỉ được dùng khi accepted và xuất hiện trong văn bản nguồn. Không dùng câu trả lời AI chưa kiểm định làm gợi ý mặc định.

## 10. Nguồn có ký tự NUL — sửa tại ranh giới lưu trữ (14/12/2026)

PDF phép nhân 3 trang có U+0000 ở trang 3 làm PostgreSQL TEXT/JSONB từ chối dữ liệu. `app/db/storage_types.py` cung cấp `SourceText`/`SourceJSON`: chỉ chuỗi chứa NUL hoặc bắt đầu bằng prefix dành riêng được đóng gói UTF-8/base64 kèm SHA256; ORM giải mã nguyên bản khi đọc. `DocumentPage.raw_text/cleaned_text`, `SourceChunk.text` và JSON_DATA dùng codec; SQL type/schema hiện hữu giữ nguyên, không cần migration. Các chuỗi thông thường vẫn lưu như trước. Script đọc SQL thô phải hiểu envelope; không dùng dữ liệu SQL thô để tính lại hash/offset.

Không xóa NUL khỏi nguồn cho vừa DB: PDF, document/chunk hash, exact span và evidence vẫn giữ nguyên. `searchable_text` xác minh envelope/checksum rồi bỏ NUL **chỉ trong projection PostgreSQL FTS**; client/server bỏ ký tự này ở lớp hiển thị. Báo cáo quality gắn `broken_font_characters`, confidence OCR vẫn null. Hồi quy PostgreSQL cô lập kiểm round-trip TEXT/JSONB, truy vấn revision, hash/span và tìm từ nằm trong chunk được mã hóa. Chưa benchmark hiệu năng FTS trên corpus lớn.

Worker V2 nhận Pydantic contract error liên kết claim sai → `generation_claim_links_invalid`; lỗi contract khác → `ai_contract_validation_failed`, không retry mù hoặc lộ input provider. Không sửa hay nới validator Core; ứng dụng chỉ công bố artifact vượt gate.

## 11. Chặn thẻ có đáp án lặp ở tầng sản phẩm (14/12/2026)

`services/flashcard_admission.py` kiểm tra deterministic hai mặt sau NFC/lowercase, khoảng trắng/ký tự zero-width, dấu câu cuối và hậu tố “là gì/nghĩa là gì”. Không bỏ dấu thập phân hay toán tử. V1 kiểm trước persist, V2 kiểm ở compact transport, mã `flashcard_answer_repeats_question` không retry mù. Cache bỏ qua thẻ cũ lặp; giao diện lọc các thẻ đã lưu và báo số bị ẩn. Không xóa artifact cũ, sửa đáp án, thay chất lượng gate đã lưu hoặc nới thuật toán/ngưỡng Core.

Prompt backend bổ sung yêu cầu mặt sau phải trả lời bằng nguồn có sẵn, không chép câu hỏi/tiêu đề hoặc yêu cầu bài tập chưa có lời giải. Đây chỉ là admission cấu trúc và yêu cầu đầu ra; không chứng minh paraphrase đúng, không thay thế semantic grounding/human review. Flashcard mới `52f97b6664584688b3facafeac4de595` accepted thật; các cảnh báo hiệu chỉnh/rubric của Core vẫn giữ nguyên. Bộ kiểm thử bổ sung kiểm legacy cache, trả422 và không lưu đầu ra lặp, cả transportV2.

## 12. Routing kiểm định và chọn mục tiêu MCQ — 14/12/2026

V1 `quality_semantic_review` chọn `REVIEW_LLM_MODEL`, extraction/topic suggestions dùng fast model, generation dùng learning/main. Không đổi giá trị model đang cấu hình. `quality_json.semantic_review_model` lưu model yêu cầu; model thực trả về xem trong usage journal. Ứng viên pending chỉ được coi là đã review với cùng prompt version **và** reviewer model; đổi model không bị bỏ qua vì dấu review cũ. Review unavailable/uncertain không được nâng thành accepted.

`mcq_objectives.py` chỉ chọn context trong các KnowledgeUnit đã được Core xác thực và thuộc RAG/owner/revision hiện hành. Ưu tiên unit ít xuất hiện trong lịch sử; bỏ qua trường hợp rõ ràng là tiêu đề, câu hỏi chưa giải hoặc yêu cầu điền/nối/tự đặt bài. Đây là bộ lọc nguồn bảo thủ, không phải semantic answerability score. Không viết lại unit, suy lời giải hay sửa evidence/offset. Nếu thiếu mục tiêu trả `mcq_no_answerable_objective` trước lượt sinh MCQ; extraction trước đó vẫn có thể tốn chi phí khi chưa có preparation.

Mỗi MCQ real-model khai báo `generation_scope={kind, knowledge_unit_id, concept_id}` trong response và audit; coverage scope là unit đó, không tuyên bố bao phủ toàn PDF. Cache thêm objective ID và reviewer prompt version. Fixture Core cần nhiều định nghĩa để tạo distractor nên giữ hợp đồng fixture gốc. Không thay schema/migration DB hay schema/thuật toán/ngưỡng của Core.

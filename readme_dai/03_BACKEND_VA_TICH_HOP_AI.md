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

Admin dùng `/admin/content-reviews` và quyết định verified/dismissed. Người duyệt phải khác người gửi và đối chiếu nguồn hiện hành. Pending không tăng version; verified xuất bản **ghi chú** `v1.1`, `v1.2`… bằng khóa/giao dịch chống trùng. Không sửa ngầm AI payload, key, DQS hoặc BKT. Hiện thao tác duyệt qua API/Swagger; chưa có queue UI admin riêng.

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

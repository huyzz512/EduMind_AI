# EduMind AI — Đại: Data-Centric UX và góp ý có kiểm chứng

Ngày bàn giao: 11/12/2026. Chỉ thay lớp sản phẩm, API/persistence và UI.
Không sửa file, schema, thuật toán hay ngưỡng Quality Gate/BKT trong `ai_core/`.

## Tính năng

- Stepper có 5 mốc: Đọc PDF (OCR), Làm sạch văn bản, Phân đoạn (Chunking), Nhúng Vector,
  Cổng chất lượng. Hạt dữ liệu chạy bằng CSS transform/opacity ở nối đang xử lý;
  mốc hoàn tất có vòng sáng 300ms. Mobile dùng trục dọc, desktop dùng trục ngang.
  `prefers-reduced-motion` tắt các chuyển động. Không dùng timer để giả tiến độ.
- Số trang, chunk, KnowledgeUnit V2 đã lưu, chunk hợp lệ/lỗi cấu trúc, lượt kiểm định
  đạt/bị loại/cần xem lại đều lấy từ DB. Không gộp các index vector khác revision để
  tuyên bố embedding hoàn tất. Preflight hoàn tất không tự đánh dấu vector/Quality Gate đã chạy.
  Trang thiếu OCR hoặc thiếu bản trích xuất khiến mốc đọc ở trạng thái chưa đầy đủ.
- Heatmap có ô theo trang, màu/ngưỡng trình bày 80% như yêu cầu, cảnh báo lỗi được ưu tiên
  hơn màu theo điểm. Bấm ô xem số ký tự lỗi, lý do cảnh báo và mở đúng `?page=N` trong Reader.
  Lưới phân nhóm 48 trang để tránh DOM quá lớn; trang chưa có số đo giữ trạng thái chưa đo.
- Quiz và Flashcard accepted có **Báo sai / Đề xuất sửa**. Modal chọn sai kiến thức,
  lỗi công thức/ký tự hoặc đáp án mơ hồ; đề xuất được lưu server và có nút cập nhật lịch sử.
  Abort/deadline dùng transport hiện hữu. Gửi lại cùng fingerprint dùng cùng client request ID.
  Modal giữ focus/Esc; phím mũi tên khi nhập đề xuất không chuyển flashcard phía sau.
- Phiên bản nền `v1.0`; góp ý pending không làm tăng phiên bản. Một admin khác người gửi
  phải xác minh trên dẫn chứng hiện tại mới xuất bản **ghi chú kiểm chứng** `v1.1`, `v1.2`…
  Lưu thời điểm, lý do, đề xuất, quyết định và nội dung ghi chú; quyết định đã lưu không ghi đè.
  Hai người duyệt đồng thời vẫn tạo phiên bản duy nhất, theo thứ tự.

## Phân biệt dữ liệu quan sát và xác minh

- Repo chưa có API đọc báo cáo per-document và endpoint góp ý của người học trước vòng này.
  `quality_review.py` vốn phục vụ semantic review bằng model, `v2_qa.py` phục vụ retrieval.
  Đã thêm adapter/API riêng, giữ nguyên các nhiệm vụ đó và dùng lại xác minh dẫn chứng hiện hữu.
- `DataPreparationReport` của Core mô tả manifest/dataset, không phải độ tin cậy OCR từng trang.
  API mới tổng hợp **quan sát từ pipeline/DB**, không giả một báo cáo benchmark hay điểm OCR.
- Khi parser có `diagnostics.extraction_confidence` hữu hạn trong [0,1], UI dùng đúng số đó.
  Parser hiện tại thường không có trường này: khi đó heatmap dùng tỷ lệ ký tự không có dấu hiệu
  lỗi font và ghi rõ **toàn vẹn ký tự**. Trang trắng/OCR chưa làm không được gán điểm 0% giả.
  Chỉ số ký tự không chứng minh trích đủ chữ, đúng kiến thức hoặc đúng công thức.
- Cảnh báo parser/cleaner được giữ lại; đếm glyph hộp lỗi/PUA trên raw text, không sửa raw text,
  hash, chunk hay offsets. Không phát hiện công thức bằng phỏng đoán để báo lỗi giả.
- Chunk hợp lệ về contract khác với học liệu accepted. Số liệu Quality Gate ở timeline chỉ
  tính quyết định đã gắn đúng revision nguồn hiện tại; lịch sử kiểm định vẫn là lịch sử đã lưu.
- **`v1.1` là phiên bản ghi chú đã được người duyệt xác minh**, không tự sửa câu hỏi/answer key,
  tăng DQS, thay Quality Gate hay cập nhật BKT. Ghi chú hiện riêng bên nội dung gốc. Muốn thay
  học liệu AI cần tạo/kiểm định bản mới. Không gắn nhãn “cộng đồng kiểm chứng” khi chưa có quy trình đó.
- Học liệu còn bản ghi nhưng thiếu source references có thể được báo lỗi; không thể xuất bản
  ghi chú verified nếu chưa có nguồn hợp lệ. Nguồn thay đổi trong lúc chờ duyệt bị chặn 409.

## API và phân quyền

| Endpoint | Quyền / hành vi |
| --- | --- |
| `GET /documents/{id}/quality` | Owner; báo cáo nguồn, cảnh báo, các mốc và số liệu hiện tại |
| `GET /learning/documents/{id}/reviews?target_type=artifact&target_id=…` | Owner; target là ID learning artifact flashcard |
| Cùng endpoint với `target_type=quiz_item` | Owner của phiên; target là `item_id`, backend tự tìm source artifact; không trả answer key |
| `POST /learning/documents/{id}/reviews` | Owner; lưu pending, chống gửi lặp, tối đa 20 pending cho mỗi học liệu/người gửi |
| `GET /admin/content-reviews` | Admin; danh sách góp ý pending |
| `GET /admin/content-reviews/{id}` | Admin; nội dung cần đối chiếu, revision hiện tại và dẫn chứng chính xác |
| `POST /admin/content-reviews/{id}/decision` | Admin khác người gửi; `verified` hoặc `dismissed`, có kiểm tra nguồn/revision |

Gửi góp ý gồm `target_type`, `target_id`, `reason`, `suggestion`, `expected_revision`
(lấy từ GET history), `client_request_id` (UUID). Không nhận `status` hoặc phiên bản do client gán.
Quyết định duyệt gồm `decision`, `note`, `expected_revision` (lấy từ GET context của admin).
`verified` xuất bản nội dung `note`; gửi lại đúng quyết định không tăng phiên bản lần hai.
Cookie mutation giữ Origin guard hiện có. Không gửi email/thông báo ngoài hoặc gọi LLM khi góp ý/duyệt.

Quy trình kiểm tra với hai tài khoản: người học gửi góp ý → admin đọc danh sách/context,
đối chiếu nguồn và POST decision → người học bấm **Cập nhật lịch sử** để xem ghi chú/phiên bản mới.
Trong vòng này chưa thêm giao diện hàng đợi duyệt riêng cho admin; thao tác qua API/Swagger có RBAC.

## File chính

| Nhóm | File |
| --- | --- |
| Quan sát pipeline | `backend/app/services/document_quality.py`, `services/pdf_processing.py`, `api/v1/endpoints/documents.py` |
| Review / lịch sử | `services/content_review.py`, `services/quality_review.py`, `schemas/content_review.py`, `db/models/content_review.py`, `db/models/__init__.py`, `endpoints/{learning,admin}.py` |
| Migration | `database/migrations/versions/0014_content_reviews.py` |
| UI / motion | `frontend/components/{pipeline-stepper,document-v2-lab,document-quality,page-quality-heatmap,content-review,document-quiz,document-flashcard-deck,document-detail,study-dialog}.tsx`, `frontend/app/globals.css` |
| Client | `frontend/lib/{data-quality,api,types}.ts` |
| Tests | `backend/tests/{test_data_centric,test_worker_postgres}.py`, `frontend/tests/data-centric.test.mjs` |

## Kiểm thử và chạy lại

Backend **220/220 pass**, gồm PostgreSQL tạm và migration upgrade/downgrade; không skip.
Frontend **96/96 pass**, `lint:types` và production build pass.
Browser production + API fixture riêng: 1440px/390px, heatmap/Reader đúng trang, pending không đổi
phiên bản, ghi chú verified theo server, Quiz không lộ đáp án, phím/Esc/focus, particle và dark/reduced motion;
không runtime exception. Ảnh/kết quả trong `tmp/data-centric-ui-review/` (không commit fixture vào sản phẩm).

```powershell
Push-Location frontend
npm.cmd test
npm.cmd run lint:types
npm.cmd run build
Pop-Location
$env:EDUMIND_TEST_POSTGRES_BIN = 'C:\Program Files\PostgreSQL\18\bin'
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --basetemp=tmp/pytest-data-centric-local
Remove-Item Env:EDUMIND_TEST_POSTGRES_BIN
```

Không opt-in PostgreSQL thì 13 test PostgreSQL skip. Binaries/cluster test dùng cổng và dữ liệu riêng.
Cần chạy **migration 0014** trước API review mới: trong `backend/`, dùng virtualenv và DATABASE_URL
môi trường đích, chạy `python -m alembic -c alembic.ini upgrade head`.
Docker: build lại `migrate frontend`, rồi `up -d` bằng Compose hiện hữu để migrate trước API/worker.
Chưa rollout Docker, chạy OCR/model trả phí hoặc benchmark độ chính xác trích xuất trong vòng này.

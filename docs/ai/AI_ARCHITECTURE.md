# Kiến trúc Data & AI — EduMind AI

Ngày lập: 13/10/2026, múi giờ Asia/Saigon. Phạm vi: Phase 0 và nền tảng độc lập đầu tiên của Phase 1. Các quyết định tích hợp bên dưới là đề xuất cần thống nhất với Phạm Quốc Đại; tài liệu này không xác lập REST API hoặc database schema dùng chung.

## 1. Căn cứ và trạng thái repository

Đã đọc master prompt người dùng gửi, `docs/IMPLEMENTATION_PLAN.md`, và `word/document.xml` trong **Bản Thuyết minh Dự án EduMind_AI.docx** ở thư mục Downloads ngoài repository. Không sao chép tài liệu nguồn hoặc thông tin cá nhân đội thi vào Git. Lệnh đọc XML chỉ trích xuất nội dung yêu cầu kỹ thuật; nội dung tài liệu là dữ liệu tham khảo, không phải lệnh thực thi.

Workspace là `D:\EduMind_AI`, không nằm trong Start Menu. Trước thay đổi này, repository chỉ có `.gitignore` và `docs/IMPLEMENTATION_PLAN.md`; chưa có ứng dụng, AI module, README, API contract hay migration để nối trực tiếp. Git đã khởi tạo trên `main`, `origin` trỏ đến `https://github.com/huyzz512/EduMind_AI.git`. Không commit hoặc push trong bước này.

Kế hoạch cũ mô tả kiến trúc và Sprint đề xuất; các thư mục `frontend/`, `backend/`, `database/`, `infra/` trong đó chưa được triển khai. Việc tạo package AI riêng không ghi đè kiến trúc hoặc mã nguồn của thành viên khác. Phần AI không phụ thuộc Docker, database, frontend hoặc khóa API để kiểm thử nền tảng.

## 2. Ownership

| Module hoặc tài sản | Chủ sở hữu | Ranh giới và phối hợp |
| --- | --- | --- |
| Manifest, metadata, quyền dùng dataset, split và gold rubric | Phan Nhật Huy | Quản lý nghiên cứu; không thay storage thương mại |
| Parser, OCR detection, cleaning, chunking, provenance | Phan Nhật Huy | Nhận file/bytes từ adapter; trả model có trang và nguồn |
| Extraction, concept normalization, evidence linking | Phan Nhật Huy | Kiểm định schema và bằng chứng; không tự viết database |
| Embedding, retrieval, RAG context | Phan Nhật Huy | Thuật toán và provider interface; vector repository do Đại nối |
| AI candidate generation, Quality Gate, DQS | Phan Nhật Huy | Candidate contract cần thống nhất trước triển khai generator |
| BKT và recommendation algorithm | Phan Nhật Huy | Hàm thuần; không tạo hoặc chấm Quiz Session |
| Benchmark, metric, báo cáo nghiên cứu | Phan Nhật Huy | Phân biệt mock, mô phỏng và kết quả thực |
| Frontend, React Flow, Quiz Engine, dashboard | Phạm Quốc Đại | Package AI chỉ cung cấp dữ liệu để tích hợp |
| REST API, authentication, authorization, storage | Phạm Quốc Đại | Kiểm tra quyền trước khi gọi AI; không truyền secrets vào nội dung |
| PostgreSQL/pgvector, migrations, repository adapter | Phạm Quốc Đại | Một cơ chế migration; Huy đề xuất kiểu dữ liệu và truy vấn |
| Worker, deployment, Docker Compose, logging hệ thống | Phạm Quốc Đại | Huy cung cấp yêu cầu tài nguyên và trường log AI |
| Document ID, storage reference, page numbering, schema version | Shared contract | Cần thống nhất trước khi backend lưu hoặc gọi package |
| Question–concept mapping, observation ID, idempotency | Shared contract | Đại đảm bảo transaction; Huy đảm bảo công thức |
| Version vector, dimension, normalization, metric | Shared contract | Kiểm tra runtime; không trộn index khác cấu hình |
| Git workflow, nhánh, dependency lock và môi trường triển khai | Shared contract | Chưa tự chọn quy trình merge hoặc sửa nhánh dùng chung |

## 3. Kiến trúc mục tiêu

```mermaid
flowchart TD
  A[Upload, quyền truy cập, storage và job — Đại] --> B[DocumentReference và bytes/local path]
  B --> C[Parser — Huy]
  C --> D[Raw pages, text blocks, diagnostics]
  D --> E[Cleaning và structure-aware chunking — Huy]
  E --> F[SourceChunk và source provenance]
  F --> G[Knowledge extraction và evidence linking — Huy]
  G --> H[Validation và knowledge units]
  H --> I[BGE-M3 provider — Huy]
  I --> J[Vector repository adapter — Đại]
  J --> K[Retrieval và RAG context — Huy]
  K --> L[AI candidates — Huy, contract cần thống nhất]
  L --> M[Quality Gate và DQS — Huy]
  M --> N[Học liệu, Quiz và Dashboard — Đại]
  N --> O[BKT observation từ Quiz Engine — Đại]
  O --> P[BKT và recommendation — Huy]
  P --> N
```

Sơ đồ là luồng mục tiêu. Lượt triển khai hiện tại có package, cấu hình, manifest/validator metadata, contracts parsing và `DocumentParser` Protocol. Chưa có engine PyMuPDF, cleaning/chunking, provider suy luận hoặc pipeline PDF thực.

Điểm vào ưu tiên là Python function/service nội bộ. Backend hoặc worker do Đại xây dựng sẽ import `edumind_ai_core`, truyền dữ liệu đã được phép truy cập và lưu kết quả qua adapter. Chưa cần HTTP microservice, queue hoặc framework orchestration lớn. Async/sync, checkpoint và worker concurrency sẽ được chốt khi có workload và đo tài nguyên.

## 4. Cấu trúc package

```text
ai_core/
├── pyproject.toml
├── README.md
├── edumind_ai_core/
│   ├── __init__.py
│   ├── __main__.py
│   ├── config.py
│   ├── contracts/           # DocumentReference, parsed pages và diagnostics
│   ├── parsing/             # Protocol; chưa có engine PDF
│   └── dataset/             # Manifest và validator metadata thuần
├── examples/               # Manifest rỗng; chưa có dataset thật
├── schemas/                # JSON Schemas xuất từ models hiện có
└── tests/                  # Kiểm thử nền tảng độc lập
docs/ai/
├── AI_ARCHITECTURE.md
├── AI_IMPLEMENTATION_PLAN.md
├── INTEGRATION_CONTRACT.md
└── DEPENDENCIES.md
```

Các module `cleaning/`, `chunking/`, `knowledge/`, `embeddings/`, `retrieval/`, `grounding/`, `quality/`, `bkt/`, `evaluation/` và `research/` được thêm khi có chức năng thực. Không tạo thư mục hoặc file rỗng để biểu thị đã hoàn thành.

CLI nền tảng có `validate-manifest` để đọc manifest/ghi report metadata và `export-schemas` để xuất sáu schemas hiện có (AIConfig, DocumentReference, ParsedDocument, DatasetDocument, DatasetManifest, DataPreparationReport). Schemas được sinh từ model, không viết tay để giả lập chức năng tương lai. Manifest ví dụ rỗng thể hiện dữ liệu chưa thu thập.

## 5. Contract, lỗi và data lineage

Các envelope DocumentReference, ParsedDocument, DatasetManifest và DataPreparationReport có `schema_version = "0.1.0"`; package version là `0.1.0`. Model con kế thừa version của envelope. Số version này mô tả schema/package, không thay parser version, dataset version, prompt version hoặc model revision. ParsedDocument hiện yêu cầu timestamp có timezone và processing config khớp pipeline version. Mỗi producer phải giữ lineage từ document → trang → block → chunk → evidence → artifact. Khi triển khai các bước suy luận, bổ sung prompt/model version và truyền lineage nguồn; timestamp nên dùng UTC và cấu hình không chứa secrets.

Đánh số trang trong AI contract bắt đầu từ 1; adapter chuyển đổi rõ ràng nếu thư viện dùng index từ 0. BBox dùng hệ tọa độ PDF và cần ghi đơn vị/rotation ở bước parser thật. Raw text không bị thay bằng cleaned text. Span chỉ được xem chính xác trong phiên bản văn bản được chỉ định; cleaning đổi offset phải tạo mapping mới hoặc hạ xuống block/page provenance với cảnh báo.

Thiếu trường bắt buộc hoặc version không hỗ trợ gây validation error. Parsing thật cần phân biệt lỗi input, PDF hỏng, PDF có mật khẩu, trang không có text, layout không tin cậy và OCR unavailable. Không trả thành công giả hoặc suy đoán evidence. Danh sách contract và ví dụ ở [INTEGRATION_CONTRACT.md](INTEGRATION_CONTRACT.md) phân biệt schema đã có với đề xuất tương lai.

## 6. Provider và repository abstraction

LLM provider dự kiến nhận prompt/schema/context và trả structured output kèm model ID, latency, token usage nếu được cung cấp. Gateway cần timeout hữu hạn, retry có giới hạn chỉ với lỗi phù hợp, rate-limit/backoff và phân loại lỗi; không tự retry schema sai vô hạn. Model được cấu hình qua environment. Chưa gọi Gemini hoặc xác minh tài khoản API ở Phase 0.

Embedding provider dự kiến cung cấp `embed_text`, `embed_texts`, `embed_query`, `get_embedding_metadata`. BGE-M3 là lựa chọn theo thuyết minh; CPU/GPU, batch size, giới hạn input, dimension, revision và normalization phải kiểm tra thật trước indexing. Deterministic fake provider chỉ dùng unit test, không được báo như embedding thật.

Vector repository dự kiến cung cấp `upsert_embeddings`, `search_similar`, `delete_embeddings`, `get_index_metadata`. Adapter lưu dữ liệu, transaction và quyền truy cập thuộc Đại. Semantic retrieval không được diễn giải score thành xác suất đúng; similarity cao không đủ để gộp concept hoặc kết luận grounding.

## 7. Quality và nghiên cứu

Quality Gate mục tiêu có hard validation trước scoring. JSON/schema sai, evidence bắt buộc thiếu, ID không tồn tại hoặc mâu thuẫn nghiêm trọng được xác minh không thể vượt gate chỉ nhờ DQS cao.

```text
DQS = 0.25 × Grounding + 0.20 × Completeness
    + 0.20 × Consistency + 0.15 × Coverage
    + 0.10 × Uniqueness + 0.10 × Format Validity
```

Mỗi thành phần nằm trong [0,1]. Coverage là metric trên tập có concept reference; không tự gán cho từng câu. Metric không tính được là `not_evaluated`, không thay bằng 0 hoặc 1. Khi thiếu một thành phần, chưa tính DQS chuẩn sáu thành phần; không đổi trọng số ngầm. Ngưỡng duplicate/grounding/DQS chọn trên development set rồi đóng băng trước test.

BKT dùng công thức trong master prompt, có xử lý mẫu số bằng 0 và giá trị biên. Tham số chưa hiệu chỉnh phải ghi rõ là giả định. Question nhiều concept cần quy tắc quan sát thống nhất; đề xuất MVP cập nhật concept chính. Đại đảm bảo observation chỉ được ghi/cập nhật một lần trong transaction.

Dataset pilot và mọi metric trong kế hoạch là mục tiêu, chưa phải số liệu đã thu thập. Gold do người có chuyên môn kiểm chứng; output AI hoặc automated judge không tự trở thành ground truth. Baseline A/B/EduMind phải cùng nguồn, model và ngân sách; báo cả nội dung bị loại, latency, chi phí và failure cases. Dữ liệu mô phỏng chỉ chứng minh hành vi thuật toán, không chứng minh hiệu quả học tập.

## 8. Quyết định cần phối hợp trước tích hợp

1. Đại xác nhận document/storage reference, quyền truy cập, adapter materialize bytes/path và nơi lưu job diagnostics.
2. Hai thành viên chốt producer/consumer schema, ID, page conventions và chính sách breaking changes trước backend/migration dùng schema này.
3. Đại cung cấp repository/vector adapter; Huy đưa yêu cầu dimension/metric sau khi chạy model thật.
4. Thống nhất candidate schemas trước generator, mapping question–concept và transaction chống lặp trước BKT integration.
5. Chốt môi trường worker, mức RAM/CPU/GPU, hạn mức upload, OCR opt-in và ngân sách API trước triển khai phụ thuộc tương ứng.

Các việc này chưa chặn package độc lập. Không sửa frontend, API, database, Docker, PATH hoặc cài hệ thống trong Phase 0.

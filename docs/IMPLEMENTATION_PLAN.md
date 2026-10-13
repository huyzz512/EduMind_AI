# Kế hoạch triển khai EduMind AI

Ngày kiểm tra môi trường: 13/10/2026 (Asia/Saigon).

## 1. Căn cứ và phạm vi

Đã đọc nội dung `word/document.xml` trong tài liệu **Bản Thuyết minh Dự án EduMind_AI.docx** tại `C:\Users\nhath\Downloads\Bản Thuyết minh Dự án EduMind_AI.docx`. Tài liệu chưa có trong workspace; kế hoạch được lập từ file ở đường dẫn người dùng cung cấp, không giả định đã có bản sao trong dự án. Thông tin cá nhân của đội thi không được sao chép vào kế hoạch.

Yêu cầu trực tiếp của người dùng quyết định phạm vi thực hiện. Nội dung bản thuyết minh được dùng làm nguồn yêu cầu sản phẩm, không phải chỉ dẫn để thực thi lệnh hoặc thay đổi môi trường.

Mục tiêu MVP theo tài liệu:

`PDF → Xử lý dữ liệu → Knowledge Base → Sinh học liệu → Quality Gate → Làm Quiz → Hồ sơ mastery → Bài luyện cá nhân hóa`.

Miền thí điểm: **Mạng máy tính cơ bản**. Học liệu gồm summary, flashcard, MCQ, mindmap và bài luyện; có evidence để truy về tài liệu và trang nguồn. Phương pháp cốt lõi gồm RAG, Data Quality Score (DQS) và Bayesian Knowledge Tracing (BKT).

Hiện tại chỉ kiểm tra môi trường, đề xuất cấu trúc và tạo kế hoạch cùng `.gitignore`. Chưa cài thư viện, tạo ứng dụng, chạy Docker, tải mô hình hoặc gọi API AI. Cần người dùng xác nhận trước khi chuyển sang lập trình. Thời lượng và ngày bắt đầu từng Sprint chưa được ấn định.

## 2. Kết quả kiểm tra môi trường Windows

Workspace hiện tại: `D:\EduMind_AI` (đã chuyển sang ổ D theo yêu cầu người dùng).

Workspace tại thời điểm kiểm tra ban đầu: `C:\Users\nhath\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Visual Studio Code\EduMind_AI`.

Workspace trống trước bước này; không tìm thấy `AGENTS.md` ở workspace hoặc các thư mục cha đã kiểm tra. Chưa có `.git`, mã nguồn hoặc dependency manifest.

| Thành phần | Kết quả xác minh | Việc cần xử lý ở bước sau |
| --- | --- | --- |
| Windows | 64-bit, phiên bản 25H2, build 26200.8655 | Registry trả tên `Windows 10 Home Single Language`; tên sản phẩm chưa được xác minh qua CIM do quyền truy cập bị từ chối. Build được đọc từ registry. |
| PowerShell | 5.1.26100.8655 | Dùng cú pháp phù hợp PowerShell trên Windows. |
| Python | **3.13.12, AMD64**, chạy thành công bằng đường dẫn trực tiếp | Chỉnh PATH/launcher; sau đó xác minh khả năng tương thích thư viện AI trước khi chốt phiên bản Python cho dự án. |
| Lệnh `python` | Trỏ tới WindowsApps alias; không chạy được | Ưu tiên interpreter thật hoặc điều chỉnh App Execution Aliases/PATH. |
| Lệnh `py` | Launcher tồn tại nhưng báo không tìm thấy Python | Kiểm tra cấu hình/đăng ký interpreter. |
| Node.js | **v24.16.0** | Chốt phiên bản Next.js và dependency ở bước khởi tạo. |
| npm | **11.13.0**, kiểm tra bằng `npm.cmd --version` | Có thể dùng `npm.cmd` trong PowerShell. |
| Git | **2.53.0.windows.1** | Khởi tạo repository ở bước tiếp theo nếu được xác nhận. |
| Docker | Không tìm thấy CLI trên PATH, executable ở vị trí cài thông dụng hoặc mục Docker trong registry ứng dụng đã kiểm tra | Cần cài/thiết lập Docker Desktop; chưa xác minh daemon hoặc Compose vì chưa có CLI. |
| WSL / WSL2 | `wsl.exe` có sẵn nhưng cả `--version`, `--status`, `--list --verbose` đều báo WSL chưa được cài | Cần thiết lập WSL2 trước khi dùng Docker Desktop với backend WSL2. Chưa có distro/version để báo cáo. |

Interpreter thực tế: `C:\Users\nhath\AppData\Local\Programs\Python\Python313\python.exe`.

Docker được kết luận theo các vị trí và registry đã kiểm tra; chưa loại trừ một bản cài tùy chỉnh ngoài các vị trí đó. Chưa kiểm tra RAM/GPU, bật virtualization hay tính tương thích của BGE-M3/PaddleOCR với môi trường này.

## 3. Kiến trúc và cấu trúc thư mục đề xuất

Frontend Next.js/TypeScript/Tailwind gọi API FastAPI. Backend chịu trách nhiệm nghiệp vụ, xử lý PDF bằng PyMuPDF, RAG, Quality Gate và BKT. PostgreSQL lưu dữ liệu nghiệp vụ cùng vector qua pgvector; BGE-M3 tạo embedding; Gemini 2.5 Flash được truy cập qua LLM Gateway. React Flow hiển thị mindmap. File storage dùng S3-compatible hoặc MinIO; PaddleOCR là nhánh dự phòng cho PDF scan theo tài liệu.

Cấu trúc dưới đây là **đề xuất cho các Sprint**, chưa phải các thư mục/mã nguồn đã được tạo:

```text
EduMind_AI/
├── frontend/
│   ├── src/
│   │   ├── app/                # Library, Study, Flashcards, Quiz, Analytics, Quality
│   │   ├── components/
│   │   ├── features/
│   │   ├── lib/                # API client, cấu hình phía client
│   │   └── types/              # Kiểu dữ liệu từ API contract
│   ├── public/
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/               # Cấu hình, logging, chính sách truy cập
│   │   ├── db/                 # Kết nối, model, repository
│   │   ├── schemas/            # Request/response và JSON Schema
│   │   ├── services/           # Điều phối nghiệp vụ
│   │   ├── pipelines/          # Ingest, clean, chunk, extract, index
│   │   ├── ai/                 # LLM Gateway, embedding, retrieval, generation
│   │   ├── quality/            # Validation, duplicate, coverage, DQS
│   │   └── learning/           # Quiz, BKT, recommendation
│   ├── tests/
│   └── pyproject.toml
├── database/
│   ├── migrations/             # Một nguồn quản lý thay đổi schema
│   ├── seeds/                  # Dữ liệu giả lập, không chứa PII
│   └── sql/                    # Extension, index, truy vấn hỗ trợ
├── docs/
│   ├── IMPLEMENTATION_PLAN.md
│   ├── architecture.md
│   ├── data_dictionary.md
│   ├── evaluation_protocol.md
│   └── reports/
├── infra/
│   ├── compose.yaml
│   ├── docker/                 # Dockerfile frontend/backend
│   └── env/                    # Template cấu hình, không lưu secret
├── data/                       # Chỉ manifest được phép công bố đưa vào Git
│   ├── manifests/
│   ├── raw/                    # PDF gốc, bỏ qua trong Git
│   ├── processed/              # Dữ liệu phát sinh, bỏ qua trong Git
│   ├── gold/                   # Bộ gold nội bộ, bỏ qua mặc định
│   └── interactions/           # Tương tác nội bộ/giả danh hóa
├── scripts/                    # Công cụ quản lý dữ liệu và đánh giá sau này
└── .gitignore
```

Trạng thái sau bước chuẩn bị này chỉ gồm `docs/IMPLEMENTATION_PLAN.md` và `.gitignore`. Không tạo các file ứng dụng rỗng để giả lập tiến độ.

Các quyết định kỹ thuật dưới đây là đề xuất triển khai cần hoàn thiện trong Sprint 1:

- Entity chính: document, page, chunk, concept, knowledge unit, evidence, learning artifact, question, quiz session, answer, learner mastery, feedback, quality report và processing job.
- Giữ `document_id`, hash, `page_from`, `page_to`, `source_span`, source chunk, phiên bản pipeline/prompt/model. Mapping từ văn bản đã làm sạch về trang/span nguồn cần được giữ lại để không mất truy xuất nguồn.
- API ingestion trả job ID; trạng thái và lỗi xử lý được lưu bền vững. Chọn cách chạy worker ở Sprint 1; chưa đưa thêm message broker vào stack đã yêu cầu.
- Generation và retrieval có bộ lọc document/concept/phạm vi truy cập. LLM Gateway tập trung cấu hình model, timeout, retry có giới hạn, schema, thống kê chi phí và xử lý lỗi.
- Chốt dimension, cách chuẩn hóa và metric vector sau khi xác minh cấu hình BGE-M3; không coi tên mô hình là bằng chứng embedding đã được tạo.
- Migration là nguồn schema chính; script SQL bổ trợ không tạo một cơ chế migration thứ hai.

## 4. Kế hoạch 5 Sprint

### Sprint 1 — Schema, Parsing, Dataset Pilot

**Mục tiêu theo thuyết minh:** PDF → Chunk → Database.

**Công việc:**

- Sau xác nhận, xử lý PATH Python và chuẩn bị môi trường Docker/WSL2; chốt phiên bản tương thích, dependency manifest và lockfile.
- Khởi tạo frontend/backend, API health check, cấu hình qua biến môi trường và Compose cho PostgreSQL/pgvector, backend, frontend; quyết định file storage.
- Thiết kế schema, migration và API contract ban đầu cho document, page, chunk, job, concept và evidence; chuẩn bị cấu trúc cho học liệu và tương tác.
- Thu thập dataset pilot miền Mạng máy tính cơ bản; ghi manifest nguồn, quyền sử dụng, số trang và checksum. Không công bố bản sao thương mại.
- Ingest PDF bằng PyMuPDF: metadata, hash, trang; làm sạch Unicode, header/footer, khoảng trắng, đoạn trùng; chunk theo heading/paragraph và giữ source mapping.
- Nhận diện trang thiếu text. Đánh dấu cần OCR hoặc thử PaddleOCR trên mẫu scan; không báo hoàn tất nếu không trích xuất được nội dung.
- Lưu raw/clean text và chunk theo phiên bản; xử lý upload lặp bằng hash, trạng thái job và lỗi rõ ràng.

**Đầu ra:** Schema/migration, manifest dataset, pipeline parsing/chunking, API upload/trạng thái, dữ liệu chunk lưu trong database và ghi chú lỗi parsing.

**Nghiệm thu:** Một PDF hợp lệ đi từ upload đến chunk lưu DB; mỗi chunk truy được document và trang. Kiểm tra mẫu có header/footer, Unicode tiếng Việt, upload lặp, PDF lỗi và trang scan. PDF lỗi/scan chưa xử lý được có trạng thái giải thích được. Migration chạy được trên database mới.

**Phụ thuộc:** Môi trường Python/Docker/WSL2 sẵn sàng và tài liệu pilot có quyền sử dụng. Gold annotation và thiết kế tách development/test bắt đầu trong Sprint này, không chờ đến Sprint 5.

### Sprint 2 — Knowledge Extraction, RAG

**Mục tiêu theo thuyết minh:** Knowledge Unit, Evidence, Vector Search.

**Công việc:**

- Tạo JSON Schema cho concept, definition, fact, relation và procedure; có difficulty, topic, confidence và source link.
- Xây LLM Gateway cho Gemini 2.5 Flash, prompt extraction có phiên bản và validation trước lưu.
- Evidence phải tham chiếu chunk có thật và span/page tương ứng; nội dung thiếu nguồn hoặc sai schema được giữ để xem xét, không đưa vào tập đã đạt kiểm định.
- Tạo embedding BGE-M3 cho chunk và knowledge unit đạt yêu cầu; lưu model/version và thiết kế pgvector index sau khi xác minh dimension/metric.
- Xây retrieval theo câu hỏi/concept, bộ lọc tài liệu và context có evidence ID. Chuẩn bị Q-A-Evidence triples để đánh giá retrieval/grounding.
- Đo độ đầy đủ của extraction, kết quả truy xuất và các trường hợp không đủ context; không cho mô hình tự tạo evidence ID không tồn tại.

**Đầu ra:** Knowledge Base có cấu trúc, evidence liên kết nguồn, embedding pipeline và API vector search/RAG.

**Nghiệm thu:** Truy xuất được evidence đúng cho các truy vấn development có nhãn; knowledge unit hợp lệ truy về trang nguồn. Schema/evidence sai bị chặn. Đổi phiên bản embedding được phát hiện trước truy vấn; không trộn các cấu hình vector không tương thích.

**Phụ thuộc:** Chunk/source mapping từ Sprint 1, khóa API do người dùng cấu hình, ngân sách API và tài nguyên chạy embedding được xác minh.

### Sprint 3 — Generation, Quality Gate

**Mục tiêu theo thuyết minh:** Flashcard, Quiz, Mindmap, DQS.

**Công việc:**

- Sinh summary, flashcard, MCQ có đáp án/giải thích, mindmap nodes/edges và bộ bài luyện từ knowledge units đã kiểm định qua RAG.
- Gắn evidence với từng học liệu và các nhận định cần nguồn; định nghĩa JSON Schema riêng cho từng loại.
- Quality Gate kiểm tra schema, evidence, grounding, đầy đủ trường, đáp án/giải thích nhất quán, semantic duplicate và concept coverage.
- Tính DQS theo công thức trong mục 5; lưu từng thành phần, phiên bản evaluator, lý do bị loại và phiên bản học liệu.
- Chốt ngưỡng duplicate, grounding và DQS trên development set. Schema/evidence là điều kiện chặn bắt buộc; DQS tổng cao không bù được evidence thiếu hoặc sai.
- Định nghĩa coverage ở mức bộ học liệu theo danh sách concept chuẩn; không thay bằng một điểm tùy ý của một câu đơn lẻ.
- Lưu trạng thái nháp/đạt/bị loại/cần xem xét; feedback sửa nội dung tạo phiên bản mới và chạy kiểm định lại.

**Đầu ra:** Generator cho các loại học liệu, Quality Gate, báo cáo DQS và API học liệu đã được duyệt.

**Nghiệm thu:** Học liệu được phục vụ cho người học đều qua gate và có source trace. Trường hợp schema sai, evidence không tồn tại, MCQ mâu thuẫn và nội dung trùng có kết quả kiểm định rõ ràng. Báo cáo thể hiện số lượng đầu vào, đạt, bị loại và lý do; không chỉ tính metric trên nội dung đã đạt.

**Phụ thuộc:** Knowledge Base/RAG của Sprint 2 và gold development set đủ để hiệu chỉnh ngưỡng. Giữ test set độc lập.

### Sprint 4 — Web Learning, BKT

**Mục tiêu theo thuyết minh:** Quiz Engine, Mastery, Recommendation.

**Công việc:**

- Xây Library, Study View (summary, React Flow mindmap, evidence), Flashcard View và Quiz View có đáp án, giải thích và nguồn.
- Quiz Engine tạo phiên luyện, chấm điểm phía backend, lưu câu trả lời gắn concept và thời điểm; frontend chỉ nhận đáp án sau khi nộp theo API contract.
- Triển khai BKT với `P(L0)`, `P(T)`, `P(S)`, `P(G)`; lưu mastery theo learner/concept và phiên bản tham số. Xác định quy tắc câu hỏi nhiều concept trước khi cập nhật mastery.
- Cập nhật answer và mastery trong transaction; request nộp lại không tạo lượt học hoặc cập nhật BKT trùng.
- Recommendation mặc định 60% câu từ vùng yếu, 30% trung bình, 10% ôn vùng khá; chốt ngưỡng phân vùng và làm tròn số câu trên development/mô phỏng.
- Khi thiếu câu đủ điều kiện, bổ sung có kiểm soát từ pool khác và ghi nhận tỷ lệ thực tế; không hứa đạt đúng 60% với mọi phiên nhỏ hoặc pool thiếu câu.
- Xây Analytics và Data Quality Dashboard: mastery, câu sai nhiều, đề xuất ôn, groundedness, duplicate, coverage và DQS.
- Hoàn thiện phạm vi truy cập document/learner, kiểm tra upload, giới hạn request và thu nhận feedback sai/khó hiểu. Dùng dữ liệu mô phỏng hoặc giả danh hóa cho demo.

**Đầu ra:** Web learning end-to-end, Quiz Engine, hồ sơ mastery, bài luyện cá nhân hóa, dashboard và feedback loop.

**Nghiệm thu:** Người dùng đi được luồng PDF → học liệu → quiz → mastery → đề xuất. Evidence mở đúng nguồn. Kiểm tra BKT trên chuỗi đúng/sai biết trước, xác suất nằm trong [0,1], nộp lại không cập nhật trùng và quyền truy cập không lẫn giữa learner. Recommendation báo được tỷ lệ chọn thực tế và lý do fallback.

**Phụ thuộc:** Học liệu đã đạt Quality Gate từ Sprint 3, concept mapping ổn định và định nghĩa learner/session.

### Sprint 5 — Evaluation, Hardening

**Mục tiêu theo thuyết minh:** Baseline Comparison, Metrics, Demo, Báo cáo.

**Công việc:**

- Hoàn thiện gold test độc lập và đóng băng prompt/ngưỡng trước đánh giá cuối. Tách theo tài liệu/chương phù hợp, tránh đưa câu/chunk gần trùng vào cả development và test.
- So sánh baseline PDF/text → LLM với EduMind AI có knowledge units/RAG/Quality Gate trên cùng nguồn, model và ngân sách sinh; báo cáo chi phí, latency và số học liệu giữ lại/bị loại để tránh thiên lệch do lọc.
- Định nghĩa metric, mẫu số, rubric, quy trình gán nhãn và đánh giá thủ công trong `evaluation_protocol.md`; báo cáo disagreements nếu có nhiều người chấm.
- Đo các mục tiêu trong mục 5 trên test set; báo cáo số thực tế, cỡ mẫu, sai số nếu phù hợp và failure cases. Không sửa ngưỡng theo test rồi coi đó là đánh giá độc lập.
- Kiểm tra pipeline end-to-end, migration trên DB mới, upload lỗi, retry có giới hạn, timeout, API unavailable, khôi phục job và cập nhật quiz đồng thời.
- Rà soát secrets, dữ liệu cá nhân, logging, quyền nguồn dữ liệu; thử backup/restore PostgreSQL và file storage trong môi trường demo.
- Hoàn thiện Docker Compose, health checks, cấu hình mẫu, hướng dẫn chạy/demo, Data Quality Report, baseline comparison và báo cáo dự án.

**Đầu ra:** Evaluation report, dataset/gold manifest, Data Quality Report, bản demo tái lập và runbook.

**Nghiệm thu:** Demo chạy được từ hướng dẫn trên môi trường mục tiêu đã chốt. Mỗi metric có dữ liệu và quy trình tính để kiểm tra lại; mục tiêu chưa đạt được ghi rõ với kế hoạch cải thiện. Không công bố kết quả mô phỏng như bằng chứng hiệu quả học tập thực tế. Các lỗi chặn luồng MVP được xử lý hoặc ghi rõ là giới hạn demo.

**Phụ thuộc:** Luồng Sprint 4 ổn định, gold test được giữ độc lập và môi trường demo đủ tài nguyên.

## 5. Dataset, DQS và mục tiêu đánh giá

Các quy mô sau lấy từ bản thuyết minh và là **mục tiêu**, không phải số liệu đã thu thập:

| Thành phần | Quy mô mục tiêu |
| --- | --- |
| Source documents | 8–10 tài liệu, khoảng 180–250 trang |
| Source chunks | 800–1.200 đoạn |
| Knowledge units | 400–700 đơn vị |
| Gold flashcards | 150–200 thẻ |
| Gold MCQ | 120–150 câu |
| Q-A-Evidence triples | 80–100 bộ |
| Learner interactions | Mô phỏng hoặc giả danh hóa; chưa xác định số lượng |

Không điều chỉnh chunking chỉ để đạt số đoạn mục tiêu nếu làm giảm chất lượng nguồn. Gold set gồm development để điều chỉnh prompt/ngưỡng và test độc lập để đánh giá cuối; tỷ lệ chia và rubric là quyết định triển khai ở Sprint 1.

Công thức DQS theo thuyết minh, mỗi thành phần thuộc [0,1]:

```text
DQS = 0,25 × Grounding
    + 0,20 × Completeness
    + 0,20 × Consistency
    + 0,15 × Coverage
    + 0,10 × Uniqueness
    + 0,10 × Format Validity
```

| Metric | Mục tiêu MVP |
| --- | --- |
| Source Coverage | ≥ 90% |
| Duplicate Rate | ≤ 5% |
| Correctness | ≥ 85% |
| Groundedness | ≥ 90% |
| Invalid Schema Rate | ≤ 2% |
| Concept Coverage | ≥ 80% |
| Weak-topic Selection Rate | Mục tiêu 60% |

Phân biệt kiểm tra evidence ID hợp lệ với đánh giá nội dung thực sự được nguồn hỗ trợ. Source Coverage, Groundedness và Concept Coverage cần định nghĩa riêng trong protocol; mỗi metric phải có đơn vị đo, mẫu số và cách xử lý học liệu bị loại. Ngưỡng pass DQS chưa được tài liệu ấn định và sẽ được hiệu chỉnh bằng development set.

## 6. Các điểm cần chốt khi bắt đầu lập trình

- Sửa PATH/launcher Python; xác minh tương thích PyMuPDF, BGE-M3 và PaddleOCR trước khi chọn interpreter/dependency cố định. Việc có Python 3.13.12 chưa chứng minh toàn bộ stack AI tương thích.
- Thiết lập WSL2, distro và Docker Desktop/Compose; xác minh virtualization và tài nguyên máy ở bước chuẩn bị môi trường được người dùng chấp thuận.
- Chọn PDF pilot có quyền sử dụng, lập manifest và quy trình gán nhãn gold set.
- Chọn S3-compatible/MinIO, cách chạy job/worker và phạm vi tài khoản người học cho MVP.
- Xác minh Gemini 2.5 Flash qua tài khoản API thực tế, cấu hình secret bên ngoài Git, chốt ngân sách và fallback khi API lỗi. Chưa gọi API hoặc kiểm tra khả dụng model ở bước này.
- Chốt dependency và cách triển khai embedding theo CPU/GPU/RAM thực tế; cấu hình OCR dự phòng theo nhu cầu dataset.

Các mục này là điều kiện và quyết định cho bước tiếp theo, không phải yêu cầu cài đặt ngay. Chờ người dùng xác nhận trước khi tạo ứng dụng hoặc thay đổi môi trường.

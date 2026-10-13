# Dependency matrix — AI Core

Ngày kiểm tra: 13/10/2026 (Asia/Saigon). Phạm vi hiện tại là metadata/contracts/config/pytest, chưa là full AI stack. Dependency manifest chính: `ai_core/pyproject.toml`. Không thay PATH, App Execution Aliases, Python launcher, Docker, WSL hoặc cấu hình hệ thống để chạy package.

## 1. Môi trường và dependency hiện tại

Interpreter thật đã xác minh: `C:\Users\nhath\AppData\Local\Programs\Python\Python313\python.exe`, Python **3.13.12 AMD64**. Lệnh `python` đang trỏ WindowsApps alias; launcher `py` chưa nhận interpreter. Chạy bằng executable thật để tạo `.venv` riêng tại workspace; không dùng interpreter alias như bằng chứng môi trường đã sẵn sàng.

| Thành phần | Requirement trong manifest | Vai trò | Mức xác minh và giới hạn |
| --- | --- | --- | --- |
| Python | `>=3.11` | Runtime package độc lập | 3.13.12 được chạy trực tiếp; chưa test toàn bộ range Python |
| Pydantic | `>=2.10,<3` | Runtime duy nhất: schema/validation/JSON Schema | Đã cài 2.14.1, pydantic-core 2.50.1; nền tảng đã chạy pytest, không chứng minh OCR/embedding |
| pytest | `>=8.3,<10`, extra `test` | Unit tests | Đã cài 9.1.1; chỉ development/test dependency |
| setuptools | `>=75`, build backend | Build/editable package | Đã cài 84.0.0; không là AI framework |
| Python stdlib | Theo interpreter | environment, pathlib, enums, thống kê metadata | Chưa cần NumPy/scikit-learn để validator metadata |

Pydantic cho phép tạo JSON Schema từ model và phân biệt validation/serialization; strict constraints của package được đặt cho IDs, SHA-256, counts và booleans. Không giả định toàn bộ model strict chỉ vì dùng Pydantic v2. [Tài liệu Pydantic chính thức](https://pydantic.dev/docs/validation/latest/get-started/).

Range trong manifest mô tả dependency policy; lock được tạo từ environment cài thực dùng để tái lập. Không viết số version cài đặt phỏng đoán hoặc coi wheel resolve thành bằng chứng mọi test đã pass. Kết quả test và exact resolved versions được ghi tại báo cáo lượt triển khai/README khi xác minh.

Workspace `.venv` đã tạo và cài nền tảng thành công. Lệnh `python -m pytest ai_core/tests -q` trên interpreter venv thực tế đã chạy **82 passed**; chưa chạy PyMuPDF, OCR, BGE-M3 hoặc Gemini. Xem [báo cáo kiểm chứng](PHASE0_VALIDATION_REPORT.md) để đọc điều kiện và giới hạn. [requirements-dev.lock](../../ai_core/requirements-dev.lock) là snapshot exact versions đã dùng trên Windows AMD64/CPython 3.13.12, không phải hashed lock đã xác minh mọi nền tảng.

## 2. Dependency tương lai — chưa cài để hoàn thành Phase 0

| Component | Phase/owner | Công nghệ theo thuyết minh | Trạng thái | Kiểm tra trước triển khai |
| --- | --- | --- | --- | --- |
| PDF parsing | Phase 1, Huy | PyMuPDF (`pymupdf`) | Chưa cài/chưa có engine | Wheel Windows/interpreter, import, tiny real PDF, malformed/empty/scan/layout/page limits |
| OCR fallback | Phase 1 tùy dataset, Huy | PaddleOCR + inference engine tương ứng | Chưa cài/chưa tải model | Python/native wheels, engine backend, language model, CPU/GPU, RAM, sample scan; opt-in |
| Embedding | Phase 2, Huy | `BAAI/bge-m3`; lựa chọn provider cần chốt | Chưa tải/chạy | Provider và runtime compatible, model revision, real dimension, token limit, normalization, CPU latency/memory |
| BGE runtime | Phase 2, Huy | Ví dụ chính thức dùng FlagEmbedding; torch/transformers phụ thuộc provider | Chưa chọn/pin/cài | Transitive versions/wheels, CPU/GPU policy và footprint; không thêm nhiều providers cùng lúc |
| LLM Gateway | Phase 2, Huy | Gemini 2.5 Flash, model qua environment | Chưa có provider/key/API call | Tài khoản có quyền model, SDK version, structured schema, timeout/retry/rate limit, usage/latency, ngân sách |
| Vector persistence | Phase 2, Đại | PostgreSQL + pgvector | Chưa có service/migration/adapter | Index dimension/model revision/metric, query filters, permissions, transaction, integration fixtures |
| Số liệu và metrics | Phase 2–5 khi cần, Huy | NumPy; scikit-learn khi có nhu cầu | Chưa cần ở nền tảng | Chỉ thêm khi module thực cần; xác minh numerical behavior và version |
| REST/worker/storage | Sprint chung, Đại | FastAPI, storage adapter và worker strategy | Chưa có code trong repo | Contract/service boundary, resource limits, persistence/job/error mapping |
| Web/Quiz/mindmap/dashboard | Sprint chung, Đại | Next.js/TypeScript/Tailwind/React Flow | Ngoài package AI | Đại quản lý dependency riêng, không buộc AI unit test chạy frontend |
| Deployment | Đại | Docker/Compose, WSL2 trên máy Windows nếu chọn | Chưa thiết lập theo kế hoạch ban đầu | Không là điều kiện chạy tests metadata; cần kế hoạch chung trước thay môi trường |

PyMuPDF docs ghi wheel theo nền tảng và Python stable ABI; tuy vậy vẫn cần thử wheel/import/PDF trên interpreter thực để xác nhận local compatibility. Dùng distribution `pymupdf`, không cài package khác tên `fitz`; docs mô tả xung đột đó. [PyMuPDF installation](https://pymupdf.readthedocs.io/en/latest/installation.html).

PaddleOCR distribution và optional groups có yêu cầu riêng; inference cần engine tương ứng. Vì thế tên package hoặc lower-bound Python trong docs không đủ chứng minh OCR stack trên Windows 3.13 đã chạy. Chọn capability tối thiểu và thử model/scan trước bật OCR. [PaddleOCR installation](https://www.paddleocr.ai/main/en/version3.x/installation.html).

Model card của BAAI mô tả BGE-M3 dense dimension 1024, sequence length 8192 và ví dụ FlagEmbedding. Đây là thông số nguồn tham khảo; vector runtime, normalization, revision và index metadata vẫn phải đo/ghi trong implementation. Không mặc định GPU hay dùng full max length/batch lớn trên máy chưa đo tài nguyên. [Model card BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3).

Giữ `gemini-2.5-flash` như default đề xuất trong cấu hình theo thuyết minh, không khẳng định API account hiện có quyền sử dụng. Danh mục Google hiện ghi hạn chế quyền truy cập Gemini 2.5 cho tài khoản đã dùng; cần kiểm tra tài khoản và endpoint trước triển khai, rồi thống nhất nếu phải đổi model. Không tự nâng model hoặc báo suy luận thành công từ default config. [Gemini model catalog](https://ai.google.dev/gemini-api/docs/models).

## 3. Cấu hình hiện có

`AIConfig.from_env()` đọc `EDUMIND_AI_` từ environment hoặc Mapping caller cung cấp; không tự đọc `.env`. `ai_core/.env.example` là mẫu cấu hình không secret. Unknown prefixed keys bị từ chối để tránh typo. Cấu hình provider credentials chưa triển khai; không đặt API key vào các field hiện có hoặc commit secret vào Git.

| Environment key suffix sau `EDUMIND_AI_` | Default đề xuất | Rule |
| --- | --- | --- |
| PIPELINE_VERSION | 0.1.0 | str không rỗng |
| MAX_DOCUMENT_BYTES | 52428800 | int > 0 |
| MAX_PAGES | 500 | int > 0 |
| OCR_ENABLED | false | `true/false/1/0` |
| CHUNK_SIZE_TOKENS | 512 | int > 0 |
| CHUNK_OVERLAP_TOKENS | 64 | int ≥0 và < chunk size |
| LLM_MODEL | gemini-2.5-flash | str không rỗng |
| LLM_TIMEOUT_SECONDS | 30 | float hữu hạn > 0 |
| LLM_MAX_RETRIES | 2 | int 0..5 |
| EMBEDDING_MODEL | BAAI/bge-m3 | str không rỗng |
| EMBEDDING_BATCH_SIZE | 8 | int > 0 |

Defaults là processing policy chưa tuning; parser/LLM/embedding chưa dùng chúng để xử lý nguồn thật. Khi triển khai module mới, test phải chứng minh enforcement và không phát lộ secret/input nhạy cảm qua errors/logs.

## 4. Thứ tự kiểm chứng và quản lý version

1. Cài/test dependency nền tảng trong workspace venv. Ghi exact package versions sau resolve và chạy pytest có output thực.
2. Tiếp theo kiểm chứng PyMuPDF bằng PDF fixture thật; không cài toàn bộ stack AI trước khi module cần.
3. OCR/embedding dùng environment sạch nếu cần tránh xung đột, nhưng lựa chọn Python khác phải có bằng chứng dependency và phối hợp môi trường nhóm; không tự sửa PATH hoặc thay hệ thống.
4. Pin model revision/provider/runtime và ghi cấu hình CPU/GPU, seed, token/normalization/index metadata trong experiment manifests; library lock không khóa được remote model behavior một mình.
5. LLM integration có mock unit tests riêng và real smoke tests khi đủ key/quyền/ngân sách. Benchmark API hàng loạt cần thông báo ước lượng và chấp thuận.

Không dùng dependency phiên bản tương lai đã đoán hoặc tên model như bằng chứng tương thích. Phase 0 không cần LangChain/LlamaIndex/message broker hoặc thư viện database runtime; chỉ thêm dependency khi chức năng và lợi ích kiểm chứng được.

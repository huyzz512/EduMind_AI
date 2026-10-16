# Dependency matrix — kiểm chứng 16/10/2026

Source of truth: [pyproject.toml](../../ai_core/pyproject.toml).
Môi trường hiện tại: workspace `.venv`, Windows AMD64, CPython 3.13.12.
Không thay Python/PATH hay cấu hình hệ thống.

| Thành phần | Requirement | Bản cài đã đọc trực tiếp | Mức kiểm chứng |
| --- | --- | --- | --- |
| Python | >=3.11 | 3.13.12 | Suite chạy trên máy này; chưa kiểm định mọi Python/platform |
| Pydantic | >=2.10,<3 | 2.14.1 | Models, schema exports và serialization |
| PyMuPDF | >=1.26,<2 | 1.28.2 | PDF tự sinh thật: Việt/English, nhiều trang, hỏng/scan/password/layout |
| NumPy | >=2,<3 | 2.5.4 | Local vectors/search và validation |
| pytest | >=8.3,<10; test extra | 9.1.1 | 296 passed, 2 skipped |
| FlagEmbedding | optional embedding extra | Chưa cài/xác minh | Fake loader tests; real BGE smoke chờ approved assets/runtime |
| Gemini REST | Python stdlib HTTP | Không cần SDK dependency | Injected HTTP tests và bounded real E2E smoke với gemini-3.5-flash-lite đã pass đến Quality Gate |
| OCR engine | Chưa thêm | Không có | Chỉ detection; opt-in OCR trả ocr_unavailable |
| PostgreSQL/pgvector | Ngoài AI package | Không triển khai | Đại cung cấp adapter và schema/migrations |

`pip check`: **No broken requirements found** trong môi trường lightweight.
`requirements-dev.lock` là snapshot đã cài cho lightweight dev, không khóa
FlagEmbedding/torch/transformers hoặc chứng minh tương thích runtime embedding.
Extra `embedding` cố ý chưa pin một runtime chưa được chạy; sau real smoke thành
công cần chốt riêng versions/wheels/device và snapshot runtime phù hợp.

## Cấu hình

AIConfig đọc `EDUMIND_AI_*` khi caller gọi `from_env()`; không tự nạp .env.
Default: max bytes 50 MiB, max pages 500, chunk target/max 512 words, overlap 64,
OCR false, default LLM model gemini-3.5-flash-lite, timeout 30s, retries 2, embedding
model BAAI/bge-m3 và batch 8. Chưa tuning. Pipeline chunker kế thừa chunk policy từ
recorded AIConfig khi không truyền ChunkConfig riêng. CLI flags/config override
được mô tả tại [CLI_GUIDE.md](CLI_GUIDE.md).

GeminiProviderConfig tách credentials: GEMINI_API_KEY hoặc GOOGLE_API_KEY; model,
timeout và retries lấy các biến tương ứng. API key dùng SecretStr, exclude khỏi
serialization/repr. Request ceiling mặc định 1 MiB và output cap 4096 model tokens;
request byte limit là guard engineering, không thay token budget thật của model.
Tên model đề xuất không chứng minh tài khoản có access hoặc endpoint còn khả dụng.

BGE cần EDUMIND_BGE_LOCAL_PATH, EDUMIND_BGE_REVISION, local snapshot đã được cấp
quyền tải riêng. Adapter kiểm tra revision/assets/fingerprint/dimension, tokenizer
length, nonempty inputs, finite vectors và normalization. Chưa inference thật,
chưa đo RAM/CPU/GPU. Không cài optional dependencies nặng hoặc tải model trong lượt
hoàn thiện này. Dùng offline smoke test hướng dẫn trong CLI guide sau khi được cấp.

## Ranh giới tích hợp

API/backend/frontend/worker/deployment/database dependencies do Đại quản lý riêng.
Không buộc AI Core tests chạy Docker hoặc web app. Production cần chốt môi trường
worker/concurrency, bounds và provider cost policy trước integration load testing.
Các output fixture không được dùng để nhận compatibility/quality cho stack chưa chạy.

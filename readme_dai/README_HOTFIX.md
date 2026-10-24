# HOTFIX DIAGNOSTIC – EduMind AI – 24/10/2026

Các file thay đổi:
- `.gitignore`: `models/` thành `/models/`, chỉ bỏ qua model weights ở gốc; không bỏ qua `backend/app/db/models` ORM.
- `backend/app/services/learning.py`: ghi số `valid/needs_review/invalid`, mã lỗi và phiên bản prompt khi HTTP 409, không ghi PDF/key.
- `frontend/components/document-quiz.tsx`: nhập chủ đề và câu hỏi cụ thể thay vì chuỗi cố định `Ôn tập PDF` / `Tạo câu trắc nghiệm từ kiến thức có nguồn`.
- `frontend/components/document-learning.tsx`: bỏ nội dung mẫu quá chung cho Summary/Flashcard/Mindmap, yêu cầu chủ đề và câu hỏi cụ thể.

LƯU Ý QUAN TRỌNG:
1. ZIP dự án người dùng gửi THIẾU `backend/app/db/models/`. Tự kiểm tra thư mục này tại máy Windows. Nó không nằm trong HOTFIX vì không thể phục hồi chính xác ORM gốc từ ZIP bị thiếu. Nếu có trong máy: `git add -f backend/app/db/models` rồi commit, hoặc cập nhật `.gitignore` như bản sửa và `git add backend/app/db/models` (tuyệt đối không commit `models/bge-m3` chứa weights).
2. Không dùng gói patch này để thay nguyên dự án; sao lưu rồi chép đè đúng các file nêu trên.
3. `git pull` không làm container Docker cập nhật. Sau khi kiểm tra ORM phải build lại Backend và Frontend theo lệnh dưới đây. GIỮ DB volume.

Tại CMD, thư mục dự án:

    git status --short
    git ls-files backend/app/db/models
    docker compose --env-file .env.docker -f infra\docker\compose.full.yml build backend frontend
    docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --no-build --force-recreate backend frontend

Kiểm tra phiên bản AI Core trong image:

    docker compose --env-file .env.docker -f infra\docker\compose.full.yml exec backend python -c "from edumind_ai_core.knowledge.extraction import EXTRACTION_PROMPT_VERSION; from edumind_ai_core.generation.services import GENERATION_PROMPT_VERSION; print(EXTRACTION_PROMPT_VERSION, GENERATION_PROMPT_VERSION)"

Kết quả từ source ZIP mới phải là:

    knowledge-extraction-v4 learning-content-v3

Nếu vẫn gặp 409, đọc log:

    docker compose --env-file .env.docker -f infra\docker\compose.full.yml logs --since=10m backend

AI Core unit tests trong ZIP gốc trước patch: 299 passed, 2 skipped. Chưa kiểm thử Docker / Gemini / BGE thật hoặc build Next.js. HOTFIX không thay đổi AI Core và không bypass Quality Gate.

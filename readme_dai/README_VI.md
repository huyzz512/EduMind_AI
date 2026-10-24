# EduMind AI — 3 file Frontend hoàn chỉnh (25/10/2026)

## Nội dung và đường dẫn cài

Sao chép và ghi đè đúng ba file này vào thư mục dự án `E:\java1\EduMind_AI-main`:

1. `frontend/lib/topic-suggestions.ts` (MỚI)
2. `frontend/components/document-learning.tsx` (THAY THẾ)
3. `frontend/components/document-quiz.tsx` (THAY THẾ)

**Không chép `README_VI.md` đè lên file dự án.** Tạo bản sao lưu các file cũ trước khi thay thế. Mã được đối chiếu từ ZIP `EduMind_AI-main (3).zip`; nếu đồng đội đã sửa tiếp trên GitHub thì nên xem diff/merge trước khi ghi đè.

## Chức năng

- Tự động hiển thị chủ đề từ `chunk.heading`, đề mục nội dung PDF, chủ đề học liệu đã tạo và tên tệp PDF.
- Khi người dùng **đã tích ô đồng ý**, có thể nhấn **AI đề xuất thêm** để dùng Gemini thông qua API có sẵn `/api/v1/retrieval/answer`, yêu cầu backend kiểm tra citation và chỉ lấy gợi ý khi có nguồn.
- Chọn chủ đề tự điền câu hỏi tìm kiếm RAG tương ứng với Tóm tắt, Flashcard, Mindmap hoặc MCQ. Có thể sửa thủ công.
- Không gọi Gemini ngầm khi mở trang (tránh phát sinh phí, tránh lộ PDF khi chưa đồng ý).
- Không tự bỏ qua `QualityGateService`, không xuất đáp án Quiz trước khi nộp, giữ lại chức năng lật thẻ, tóm tắt, mindmap, Quiz, lịch sử và BKT.
- Việt hóa lỗi thường gặp HTTP 409/500/503/422 và giữ mã yêu cầu để tra log nếu có.
- Giới hạn gọi trùng khi đang tạo.

## Kiểm tra và chạy (Windows CMD)

```bat
cd /d E:\java1\EduMind_AI-main
cd frontend
npm run lint:types
npm run test:contracts
cd ..
```

Nếu bạn chạy Frontend bằng Docker Compose như dự án trước:

```bat
docker compose --env-file .env.docker -f infra\docker\compose.full.yml config -q
docker compose --env-file .env.docker -f infra\docker\compose.full.yml build frontend
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --no-build --no-deps --force-recreate frontend
```

Chỉ thay Frontend; **không build lại Backend bằng migrate**, không chạy `down -v` hoặc xóa volume PostgreSQL. Reload trình duyệt sau khi container `frontend` healthy.

## Lưu ý về lỗi gốc

- 3 file này KHÔNG thể sửa tận gốc `invalid_evidence_schema`, `unknown_evidence_id` bên AI Core. Nếu không có kiến thức `valid`, Backend vẫn trả HTTP 409 theo đúng kiểm định.
- Nếu Next.js proxy báo 500 khi Backend xử lý lâu (trước đây có request >90 giây), cần kiểm tra log dịch vụ `frontend`; không thể đảm bảo giải quyết chỉ bằng 3 file này.
- Nút AI đề xuất dùng Gemini thật qua API RAG có sẵn, phụ thuộc model BGE-M3, Gemini, trích dẫn nguồn và có thể phát sinh chi phí. Nếu thất bại, có thể chọn gợi ý từ đề mục PDF.

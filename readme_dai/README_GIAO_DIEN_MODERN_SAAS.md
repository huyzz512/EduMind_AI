# EduMind AI – Frontend Modern EdTech SaaS (Dashboard + PDF Reader)

## Nội dung cập nhật

- Thống nhất typography toàn trang: font hệ thống có hỗ trợ tiếng Việt (`Be Vietnam Pro` nếu đã cài, tiếp đến `Inter`, `Segoe UI`), heading tối đa font-bold; nền Slate-50/Slate-900 và màu nhấn Violet-600, border mờ, shadow nhẹ. Không tải font từ mạng lúc build Docker.
- Header responsive với tìm nhanh PDF theo tên, hoạt động Quiz gần đây (không phải thông báo đẩy), avatar, nút chuyển Light/Dark và menu mobile.
- Dashboard Bento: biểu đồ điểm Quiz **trong 7 ngày gần nhất**, danh sách PDF đọc dở và % trang, flashcard mới nhất đã qua Quality Gate (lật thẻ), lịch sử câu hỏi trên thiết bị, thống kê BKT.
- Reader split-screen: trái khoảng 60% PDF gốc, phải khoảng 40% nguồn tài liệu qua Retrieval; kéo mép thay đổi 40–72% trên desktop, dùng phím trái/phải khi focus separator, thu gọn panel; mobile xếp dọc.
- Thanh công cụ PDF: chuyển trang, phóng/thu, tìm và tô sáng từ khóa trong **văn bản đã trích xuất**; chuyển giữa PDF gốc và văn bản (không nhúng file PDF vào URL công khai).
- Chat: prompt chips, bubble người dùng/trợ lý, trích dẫn trang bấm để chuyển trang PDF, trạng thái đang tìm nguồn. Backend hiện chỉ có retrieval (không tạo câu trả lời LLM), nên UI **không giả lập câu trả lời AI**. Nếu dùng embedding fixture, có cảnh báo nhỏ.
- Endpoint PDF riêng `GET /api/v1/documents/{document_id}/file`, bắt buộc JWT và kiểm tra quyền sở hữu. Frontend đọc thành `Blob` URL tạm, thu hồi URL khi đóng màn hình.

## Đặc điểm dữ liệu

- Progress đọc PDF: **lưu trong localStorage trên thiết bị** theo ID người dùng, không phải đồng bộ PostgreSQL.
- Lịch sử câu hỏi: chỉ lưu câu hỏi, document ID và thời điểm trong localStorage trên thiết bị; không ghi nội dung PDF hoặc JWT.
- Flashcard Dashboard: chọn từ học liệu loại flashcard có trạng thái `accepted`; ưu tiên cái mới nhất, không tự sinh dữ liệu giả.
- Notifications: danh sách các Quiz đã nộp gần đây, không phải notification server theo thời gian thực.
- Tìm kiếm header: tìm tài liệu theo **tên PDF**, không phải search vector toàn hệ thống.
- Việc điều khiển `#page`/`#zoom` trong trình xem PDF gốc phụ thuộc trình duyệt. Trình đọc văn bản cung cấp cách xem/tô sáng dự phòng.

## Cách cập nhật vào dự án sau Bước 12

1. Backup toàn bộ `frontend/` và riêng `backend/app/api/v1/endpoints/documents.py`.
2. Giải nén ZIP ở thư mục gốc dự án `E:\\java1\\EduMind_AI-main`, dùng VS Code Compare với file đã tự sửa trước khi ghi đè.
3. Giữ nguyên `.env`, `.env.docker`, `frontend/.env.local`, `ai_core/`, Database và upload PDF. **Không cần migration.**
4. Đảm bảo dự án có package `@xyflow/react` như từ Bước 8. Không cần thư viện mới cho bản giao diện này.

### Chạy trực tiếp trên Windows

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd install
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
npm.cmd run dev
```

Backend chạy riêng:

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Nếu Docker đang chiếm port 8000 thì **không chạy đồng thời uvicorn** trên port này.

### Chạy Docker Bước 12

```bat
cd /d E:\java1\EduMind_AI-main
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --build
docker compose --env-file .env.docker -f infra\docker\compose.full.yml ps
```

Mở `http://127.0.0.1:3000/dashboard` hoặc thư viện tài liệu -> một PDF.

## Kiểm thử đã chạy trong môi trường tạo gói

- `node --test frontend/tests/contracts.test.mjs`: 12/12 passed.
- TypeScript source parse (`.ts/.tsx`): 25 file, 0 parse diagnostic.
- `pytest backend/tests/test_pdf_upload.py backend/tests/test_security_step11.py`: 21 passed trên SQLite in-memory.
- **Chưa chạy `npm run build`/`tsc --noEmit` thành công trong môi trường đóng gói** do không thể cài npm dependencies. Hãy kiểm tra hai lệnh trên Windows trước khi build Docker.

## File liên quan chính

- `frontend/app/globals.css`, `frontend/tailwind.config.ts`: design system, typography.
- `frontend/components/site-shell.tsx`, `ui-icon.tsx`: header/search/theme/notification.
- `frontend/app/dashboard/page.tsx`: Bento Dashboard.
- `frontend/components/document-reader.tsx`, `document-detail.tsx`: PDF + RAG split-screen.
- `frontend/lib/learning-local.ts`, `frontend/lib/api.ts`: tiến độ/lịch sử local và fetch PDF bảo mật.
- `backend/app/api/v1/endpoints/documents.py`: trả PDF cho owner.
- `backend/tests/test_pdf_upload.py`: kiểm tra 401/404/200 PDF.

## Nếu có lỗi

- Thiếu module `@xyflow/react`: `cd frontend && npm.cmd install @xyflow/react@^12`.
- PDF không hiển thị: kiểm tra endpoint `/file` (JWT) và file có còn trên backend/uploads; chọn chế độ **Đọc văn bản** để xem phần đã trích xuất.
- Không thấy tiến độ/flashcard: phải mở PDF qua màn hình reader hoặc đã có flashcard `accepted` và tài liệu trạng thái hoàn tất.
- Nếu Docker báo build lỗi, gửi nguyên log TypeScript/Next.js; chưa cần xóa database.

# EduMind AI — Bước 6: Frontend Next.js + TypeScript + Tailwind CSS

**Phần thực hiện:** Phạm Quốc Đại — Frontend và tích hợp REST API từ Backend Bước 4–5.
**Nguyên tắc:** Không sửa `ai_core/`, `backend/`, `database/`, `infra/`, `.venv` hoặc mật khẩu PostgreSQL.

## 1. Chức năng đã code

| Chức năng | Trang / API Backend |
| --- | --- |
| Trang giới thiệu | `/` |
| Đăng ký | `/register` → `POST /api/v1/auth/register` (JSON) |
| Đăng nhập | `/login` → `POST /api/v1/auth/login` (form urlencoded: username=email, password) |
| Thông tin người dùng | `GET /api/v1/auth/me` |
| Thư viện tài liệu, tìm kiếm tên | `/documents` → `GET /api/v1/documents` |
| Upload PDF | `POST /api/v1/documents/upload`, form-data field `file` |
| Chi tiết tài liệu | `/documents/[id]` → `GET /api/v1/documents/{id}` |
| Theo dõi job | `GET /api/v1/documents/{id}/jobs/{job_id}` (job ID từ kết quả upload) |
| Xem trang PDF | `GET /api/v1/documents/{id}/pages` |
| Xem chunks và provenance | `GET /api/v1/documents/{id}/chunks` |

**Không có ở Bước 6:** React Flow mindmap, flashcards, quiz engine, RAG search, embeddings, admin dashboard, refresh token, OCR. Các mục này sẽ được thực hiện về sau khi backend đã có API thực tế. Không làm giao diện giả dữ liệu nghiên cứu.

## 2. Chép file vào dự án hiện có

Giải nén `EduMind_AI_Frontend_Buoc6.zip`, sao chép **chỉ** thư mục `frontend/` vào:

```text
E:\java1\EduMind_AI-main\frontend\
```

Không copy ghi đè những phần của Bước 1–5. Nếu `frontend/` có code riêng của bạn, nên sao lưu/đối chiếu từng file trước.

Cấu trúc:

```text
frontend/
├── app/
│   ├── globals.css
│   ├── layout.tsx
│   ├── page.tsx
│   ├── login/page.tsx
│   ├── register/page.tsx
│   ├── documents/page.tsx
│   └── documents/[id]/page.tsx
├── components/
│   ├── auth-provider.tsx
│   ├── auth-guard.tsx
│   ├── site-shell.tsx
│   ├── status-badge.tsx
│   ├── error-message.tsx
│   └── document-detail.tsx
├── lib/
│   ├── api.ts
│   └── types.ts
├── .env.local.example
├── .gitignore
├── package.json
├── tsconfig.json
├── tailwind.config.ts
├── postcss.config.mjs
├── next.config.ts
└── next-env.d.ts
```

## 3. Chuẩn bị môi trường trên Windows

Cần Node.js (khuyên dùng bản LTS tương thích Next 15, ví dụ Node.js 20.9+ hoặc 22.x), npm, VS Code và Backend Bước 5 hoạt động.

Terminal A: PostgreSQL chạy trong Docker và Backend:

```bat
cd /d E:\java1\EduMind_AI-main
docker compose -f infra\docker\compose.db.yml ps
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000/docs`; thử `/api/v1/health/db` và tài khoản đăng nhập.

Terminal B: Frontend:

```bat
cd /d E:\java1\EduMind_AI-main\frontend
node --version
npm.cmd --version
copy .env.local.example .env.local
npm.cmd install
npm.cmd run dev
```

Mở `http://127.0.0.1:3000`.

**Lưu ý**: `NEXT_PUBLIC_API_BASE_URL` trong `frontend/.env.local` phải là `http://127.0.0.1:8000/api/v1` (KHÔNG phải `/docs`, không thêm `/auth/login`). Nếu thay `.env.local`, hãy dừng `npm run dev` (Ctrl+C) và chạy lại.

**Không** đưa `DATABASE_URL`, PostgreSQL password, `JWT_SECRET_KEY`, access token vào `.env.local` hoặc mã Frontend. Next.js public env sẽ được đưa vào JavaScript gửi cho trình duyệt.

## 4. Thao tác thử toàn bộ chức năng

1. Mở `http://127.0.0.1:3000`, bấm **Đăng ký**, nhập tên, email và password ≥8 ký tự; hệ thống gọi Backend và tự đăng nhập.
2. Truy cập **Thư viện tài liệu** → **Tải PDF lên**, chọn PDF có text, không quá 15 MiB.
3. Backend trả `document_id` và `job_id`. Frontend chuyển sang `/documents/{document_id}?job={job_id}` và tự kiểm tra Job 3 giây/lần nếu còn `queued` hoặc `running`.
4. Khi `completed`, xem **Trang** và **Chunks**, mở **Thông tin nguồn** để xem `source_spans`.
5. Nếu `needs_ocr`: đó là trạng thái Backend báo thiếu text layer; chưa có OCR nên không giả tạo văn bản. Nếu `failed`, kiểm tra `error_code` và thông báo.
6. Bấm **Tài liệu** để trở về thư viện, thử tìm theo tên. Thử **Đăng xuất** và truy cập lại `/documents`; hệ thống chuyển về đăng nhập.
7. Upload lại cùng PDF: API có thể trả `duplicate=true`, Frontend mở lại tài liệu/job cũ (không tạo tài liệu mới).

## 5. Giải thích mã quan trọng

- `lib/types.ts`: Kiểu TS khớp Pydantic schemas Step4/5: `User`, `TokenResponse`, `DocumentItem`, `UploadResponse`, `ProcessingJob`, `DocumentPage`, `DocumentChunk`. Không tự đổi field `document_id` thành `id`.
- `lib/api.ts`: Một nơi gọi `fetch` tới FastAPI, truyền `Authorization: Bearer <token>` và xử lý `detail` cho lỗi HTTP. `login` dùng `application/x-www-form-urlencoded`, `uploadPdf` dùng FormData và **không tự đặt Content-Type multipart**.
- `components/auth-provider.tsx`: Giữ `token`, `user` trong React context **trong RAM**, tự đăng xuất khi token hết hạn hoặc khi bấm Đăng xuất. **F5/reload → cần đăng nhập lại** vì không lưu token vào localStorage; đây là chủ đích an toàn hơn cho MVP (nhưng không thay thế auth production).
- `components/auth-guard.tsx`: Chặn giao diện `/documents` khi chưa login. Backend vẫn **bắt buộc** xác minh JWT và lọc `owner_id` trong mọi API; guard phía trình duyệt không phải bảo mật thực sự.
- `app/documents/page.tsx`: Xử lý UI upload PDF; check file .pdf + giới hạn sơ bộ 15 MiB để UX tốt. Backend phải xác nhận lại file thực tế. Nhận `document_id`, `job_id` và chuyển sang trang chi tiết.
- `components/document-detail.tsx`: Poll trạng thái job **chỉ khi biết job_id và đang queued/running**, dừng polling khi `completed/failed/needs_ocr`. Nội dung trang/chunks lấy từ API thật (không có dữ liệu demo).
- `app/globals.css`: Các class Tailwind dùng chung, có thể chỉnh màu và layout tại đây.

## 6. Kiểm tra chất lượng

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
```

Trong đó `test:contracts` chỉ kiểm tra cấu trúc route/API theo code tĩnh (không thay thế test API thật). Khi đạt cả `lint:types` và `build`, TypeScript và bản build Next.js hợp lệ **trên máy bạn**. Nếu muốn vừa sửa code vừa chạy, `npm.cmd run dev` cho HMR.

**Trạng thái kiểm tra khi đóng gói:** cấu trúc route, endpoint/field và cú pháp TS/TSX đã được kiểm tra tĩnh; môi trường tạo ZIP không truy cập được npm registry nên **chưa chạy được `npm install`/`next build`**. Cần chạy hai lệnh trên sau khi tải về để xác nhận trên Windows. Không báo đã build khi chưa build thực.

## 7. Lỗi thường gặp

| Lỗi | Xử lý |
| --- | --- |
| `'next' is not recognized` | Đang sai thư mục hoặc chưa chạy `npm.cmd install` trong `frontend/` |
| `Failed to fetch` / `Không kết nối được FastAPI` | Uvicorn chưa chạy, URL trong `.env.local` sai hoặc CORS sai |
| CORS chặn `localhost:3000` | Backend `CORS_ORIGINS` cần chứa `http://127.0.0.1:3000` hoặc `http://localhost:3000` đúng với URL đang mở; restart Uvicorn |
| 401 khi đăng nhập | Kiểm tra email/password đúng với DB Bước 4; JWT config đúng |
| Đăng nhập xong bấm F5 lại bị yêu cầu login | Token được lưu RAM, đây là hành vi chủ đích của bản MVP |
| 413 khi upload | File vượt 15 MiB (MAX_UPLOAD_BYTES của backend) |
| 415 khi upload | Không phải PDF hợp lệ (đuôi .pdf không đủ đảm bảo) |
| needs_ocr | File scan ảnh chưa được OCR |
| `/documents` hiển thị trống | Kiểm tra tài khoản đã upload tài liệu và API GET /documents trả 200 |
| Port 3000 bị chiếm | Dừng ứng dụng đang chạy trên cổng 3000 rồi khởi động lại |

## 8. Giới hạn / kế hoạch tiếp theo

- Frontend kết nối trực tiếp FastAPI bằng URL public trong môi trường local; không có BFF/proxy, SSR auth hay cookie session.
- JWT chỉ giữ RAM, không có refresh token/revocation. Để deploy production cần HTTPS, session cookies HttpOnly, CSRF strategy, CSP, kiểm soát tốc độ, quản lý phiên, xử lý timeout và thử nghiệm trình duyệt.
- Polling dùng HTTP GET 3 giây/lần cho một job; chưa có SSE/WebSocket, chưa có worker queue bền vững.
- Không tạo nút xóa tài liệu vì Backend Bước 5 chưa có DELETE API, không tạo trang mindmap/quiz/flashcards khi API chưa hỗ trợ.

**Kết quả nghiệm thu Bước 6:** người dùng có thể đăng ký/đăng nhập, tải PDF, xem danh sách, xem job và văn bản trang/chunks từ Backend thật trên trình duyệt.

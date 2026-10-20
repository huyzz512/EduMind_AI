# EduMind AI – Sửa đăng nhập F5, tài liệu Trang chủ, bật AI thật

## Gói sửa

Đây là **PATCH** chép vào dự án đã ghép đủ Bước 1–12, không phải ZIP toàn bộ EduMind AI. Chỉ ghi đè file trùng tên khi đã sao lưu. Không đụng vào `ai_core/`, DB, uploads, các `.env` đang dùng hoặc dữ liệu PostgreSQL.

### A. Đăng nhập không mất khi F5

- Backend có `POST /api/v1/auth/session-login` trả hồ sơ người dùng, đặt **HttpOnly SameSite=Lax** session cookie `edumind_session` (72 giờ mặc định; giới hạn cấu hình 1–168 giờ). Không trả JWT của phiên qua JavaScript.
- `GET /api/v1/auth/me` hỗ trợ **Bearer** (Swagger) hoặc session cookie (web); POST bảo vệ bằng kiểm tra `Origin` khi xác thực qua cookie.
- `POST /api/v1/auth/session-logout` xóa cookie; menu Đăng xuất gọi endpoint này.
- Frontend dùng `credentials: "include"`, tự hỏi `/auth/me` khi khởi động để khôi phục phiên; không redirect tới Đăng nhập trong khi đang khôi phục.
- Cookie không phải refresh token có lưu DB; đây là session JWT ký số có hạn 72 giờ. Không có danh sách thu hồi server-side cho cookie đã bị đánh cắp. Đối với Internet production nên bổ sung kho session/thu hồi, CSRF defense-in-depth, HTTPS, proxy hardening, secrets management.
- **Giữ nguyên `JWT_SECRET_KEY` hiện tại** để tài khoản và phiên xác thực không bị vô hiệu vì đổi khóa. Giữ nguyên DB.

### B. Trang chủ có tài liệu

- `document.status` của Backend sau khi xử lý xong thực tế là **`processed`**, không phải `completed` (đó là trạng thái **Job**). Trang chủ và Thư viện nay nhận `processed` và hiển thị các file khác cả khi đang xử lý. Các file lỗi/đang chờ vẫn hiển thị với badge đúng trạng thái.
- Nếu **Thư viện cũng hoàn toàn trống**, không phải do bộ lọc: kiểm tra đang đăng nhập đúng người, API `GET /api/v1/documents`, DB volume nào đang dùng. Docker Compose mới **không tự mang dữ liệu từ Compose DB cũ**. Không dùng `docker compose down -v`.

### C. AI thật, KHÔNG tự tạo giả

- Backend hiện có sẵn BGE-M3 + Gemini adapters trong `ai_core` của Huy. Patch bổ sung biến Docker để thật sự nạp chúng, mount weights đọc-only và có lựa chọn build `FlagEmbedding`.
- API `POST /api/v1/retrieval/answer`: chỉ hoạt động nếu cả **`EMBEDDING_MODE=real_model` và `LLM_MODE=real_model`**, đã có BGE-M3 local pinned weights và Gemini API key, **đồng thời người dùng tự chọn đồng ý chuyển đoạn trích PDF tới Gemini**.
- Gemini trả câu trả lời JSON có các `chunk_id` trích dẫn, Backend kiểm tra chúng đúng với các chunk đã truy xuất; nguồn không tồn tại -> 502, không hiển thị trích dẫn giả. Nếu không có bằng chứng thì từ chối trả lời dạng khẳng định.
- UI Reader có checkbox **Hỏi Gemini bằng nguồn từ PDF**, mặc định tắt. Khi tắt vẫn có tìm nguồn PDF; khi bật, nếu thiếu cấu hình thì trả 503 rõ ràng thay vì âm thầm dùng fixture.
- Tóm tắt, Flashcards, Mindmap, MCQ đã có pipeline gọi Gemini thật trong `backend/app/services/learning.py` và checkbox xin phép xử lý ngoài. **Học liệu `fixture_test` đã tạo trong DB từ trước vẫn là dữ liệu thử nghiệm**, không tự biến thành dữ liệu AI thật. Cần lập chỉ mục lại theo BGE thật và tạo học liệu mới.
- Không cam kết AI suy luận chính xác tuyệt đối; Quality Gate chỉ kiểm tra kỹ thuật, cần đối chiếu nguồn.

## 1. Cập nhật ở Windows

1. Sao lưu `E:\java1\EduMind_AI-main\frontend` và `backend` (hoặc commit Git trước).
2. Giải nén ZIP này, chép các thư mục `frontend/`, `backend/`, `infra/`, `tools/` vào `E:\java1\EduMind_AI-main` và Compare các file có thay đổi.
3. **Không sao chép đè** `backend/.env`, `.env.docker`, `frontend/.env.local`.
4. Đặt **`NEXT_PUBLIC_API_BASE_URL=/api/v1`** vào `frontend/.env.local`, vì `frontend/next.config.ts` đã có rewrite đến FastAPI localhost:8000. Khởi động lại Next.js sau khi đổi file `.env.local`. Sử dụng nhất quán `127.0.0.1` hoặc `localhost`, không trộn hai hostname khi kiểm tra cookie.
5. Trong `backend/.env`, tùy chọn thêm `BROWSER_SESSION_HOURS=72`.

**Chạy trực tiếp** (phải có PostgreSQL chạy):

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Mở terminal khác:

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd install
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
npm.cmd run dev
```

Truy cập `http://127.0.0.1:3000`, **đăng xuất và đăng nhập lại một lần** để nhận cookie mới. Nhấn F5: phải còn tài khoản. Vào `Trang chủ`, tài liệu cũ sẽ hiển thị. Đừng vừa chạy Docker Backend ở cổng 8000 vừa chạy Uvicorn cổng 8000.

## 2. Chuyển thật – trường hợp chạy trực tiếp trên Windows

BGE-M3 là mô hình embedding chạy **trên máy**, cần tải weights nhiều GB **một lần** từ Hugging Face. Cài tiện ích nếu bạn chấp nhận tải model:

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pip install huggingface_hub
.\.venv\Scripts\python.exe tools\download_bge_m3.py
.\.venv\Scripts\python.exe -m pip install -e ".\ai_core[embedding]"
```

Script sẽ in commit SHA 40 ký tự và đường dẫn model ở `models/bge-m3/snapshots/<SHA>`.

Mở `backend/.env`, **giữ nguyên DB/JWT**, thêm/sửa:

```dotenv
EMBEDDING_MODE=real_model
LLM_MODE=real_model
BGE_MODEL_REVISION=THAY_BANG_SHA_40_KY_TU_SCRIPT_DA_IN
BGE_MODEL_PATH=E:/java1/EduMind_AI-main/models/bge-m3/snapshots/THAY_BANG_SHA_40_KY_TU_SCRIPT_DA_IN
BGE_DEVICE=cpu
GEMINI_API_KEY=KHOA_CUA_BAN_KHONG_GUI_CHO_AI_HOAC_GITHUB
LLM_MODEL=gemini-2.5-flash
BROWSER_SESSION_HOURS=72
```

Không đưa khóa Gemini lên Client/Next.js hoặc Git. BGE CPU có thể tốn hàng GB RAM và thời gian xử lý lớn. BGE yêu cầu snapshot đúng revision 40 ký tự và đủ weights. Gemini cần API key có quyền truy cập model, kết nối mạng và có thể phát sinh phí; không có các điều kiện này, **không thể tuyên bố là đã chạy inference thật**.

Restart FastAPI. Với từng PDF cũ: gọi `POST /api/v1/retrieval/documents/{id}/index` để tạo **BGE index mới** (được phân biệt khỏi fixture bằng metadata); tạo lại học liệu trong các trang Tóm tắt, Thẻ ghi nhớ, Sơ đồ tư duy, Quiz. Tích ô đồng ý chuyển dữ liệu trước khi tạo/hỏi Gemini.

## 3. Chuyển thật – chạy Docker Compose

Cần **Docker Desktop có đủ RAM (khuyến nghị ít nhất 8–12 GiB RAM khả dụng cho BGE CPU)** và model weights trong:

`E:\java1\EduMind_AI-main\models\bge-m3\snapshots\<SHA>`

Trong `.env.docker` (file riêng, không commit), giữ password/JWT đang dùng và chỉnh:

```dotenv
EMBEDDING_MODE=real_model
LLM_MODE=real_model
INSTALL_REAL_EMBEDDING=true
GEMINI_API_KEY=YOUR_PRIVATE_GEMINI_KEY
LLM_MODEL=gemini-2.5-flash
BGE_MODEL_REVISION=YOUR_EXACT_40_CHAR_SHA
BGE_MODEL_PATH=/models/bge-m3/snapshots/YOUR_EXACT_40_CHAR_SHA
BGE_DEVICE=cpu
BROWSER_SESSION_HOURS=72
```

Compose bind-mount `../../models:/models:ro` chỉ ở Backend và dùng build arg để cài `ai_core[embedding]`. Model không được đưa vào Docker image. `models/` phải nằm ngoài Git; `.dockerignore` đã loại nó khỏi build context.

```bat
cd /d E:\java1\EduMind_AI-main
python tools\validate_docker_env.py
docker compose --env-file .env.docker -f infra\docker\compose.full.yml config --quiet
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --build
docker compose --env-file .env.docker -f infra\docker\compose.full.yml ps
```

Website: `http://127.0.0.1:3000`; Swagger: `http://127.0.0.1:8000/docs`.

**Lưu ý:** Bản `.env.docker` hiện có của bạn vẫn là `fixture_test` nếu chưa sửa. ZIP không được phép tự thay bí mật/mật khẩu của bạn.

## 4. Kiểm tra dữ liệu và chạy test không phá DB

- Swagger Authorize/Bearer cũ vẫn dùng được; website dùng HttpOnly session. Trong DevTools > Application > Cookies, cookie `edumind_session` phải có cờ **HttpOnly**, SameSite Lax, Path `/api/v1`.
- F5 vẫn đăng nhập trong thời hạn cookie, Logout sau đó F5 phải ở trạng thái khách.
- Nếu Trang chủ thiếu PDF, vào Swagger đã xác thực gọi `GET /api/v1/documents` kiểm tra dữ liệu `status: processed`. Nếu API trả `[]`, kiểm tra tài khoản/DB volume, không tạo lại hoặc xóa database.
- Quiz, dashboard và các bài Summary/Flashcards cũ tiếp tục sử dụng API như cũ.

Chạy tại thư mục root:

```bat
.\.venv\Scripts\python.exe -m pytest backend\tests -q
cd frontend
npm.cmd run test:contracts
node --test tests\live-auth-documents.test.mjs
npm.cmd run lint:types
npm.cmd run build
```

**Kiểm thử tại môi trường tạo gói**: 75/75 Backend tests (SQLite in-memory) và 29/29 Frontend source/contract tests đạt; các file TS/TSX sửa đã qua transpilation syntax. Đây **không phải** bằng chứng BGE/Gemini thật chạy trên máy bạn. Không chạy được Docker Engine/Next production build đầy đủ trong môi trường tạo gói.

## 5. Bảo mật và dữ liệu cũ

- Không dùng `docker compose down -v` (sẽ xóa dữ liệu DB volume).
- Nếu đã từng chạy Compose database riêng rồi chuyển sang `compose.full.yml`, các volume không tự hợp nhất. Để chuyển dữ liệu, cần sao lưu và khôi phục có kiểm soát PostgreSQL cùng uploads.
- Browser session hiện dùng JWT ký số, HttpOnly cookie, giới hạn Origin trên API ghi, SameSite Lax, 72 giờ. **Chưa hỗ trợ server-side revocation khi cookie bị đánh cắp** và không phải cấu hình triển khai Internet hoàn chỉnh; cần TLS và session-store nếu public production.
- Không commit `.env.docker`, `.env`, weights hoặc PDF người dùng vào GitHub.

# 09 · Hướng dẫn chạy web EduMind AI trên máy Đại

[Mục lục](README.md) · [Cài đặt đầy đủ](02_CAI_DAT_VA_VAN_HANH.md)

Cập nhật: **13/12/2026**. Các bước dưới dành cho dự án đã được cấu hình tại **E:\project\EduMind_AI-main**: ứng dụng chạy local, PostgreSQL chạy bằng Docker. Trình duyệt truy cập duy nhất **http://127.0.0.1:3000**.

## Bước 1 — Mở Docker Desktop và terminal

Mở **Docker Desktop**, đợi Docker Engine khởi động xong. Trong VS Code, chọn **Terminal → New Terminal → PowerShell**, rồi chạy:

```powershell
Set-Location 'E:\project\EduMind_AI-main'
```

Các lệnh còn lại đều chạy từ thư mục này. Máy đang dùng đã có `.venv`, thư viện frontend, model và cấu hình API. Giữ nguyên `backend/.env`, `.env.docker`, `frontend/.env.local`. Nếu cài trên máy mới, làm theo tài liệu [02](02_CAI_DAT_VA_VAN_HANH.md) trước.

## Bước 2 — Kiểm tra web có đang chạy không

```powershell
.\.venv\Scripts\python.exe tools/run_local.py status
```

Nếu backend, pdf, v2 và frontend đều báo **running**, chuyển đến **Bước 5** để kiểm tra kết nối và mở web. Nếu tất cả đã dừng, tiếp tục Bước 3. Nếu chỉ một số dịch vụ chạy, dùng lệnh khởi động lại ở phần dưới để tránh chạy trùng tiến trình.

## Bước 3 — Khởi động database dùng chung

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.db.yml up -d --wait --wait-timeout 120 postgres
```

Đợi lệnh hoàn tất thành công rồi mới chạy bước tiếp theo. `--wait` chờ database khỏe, tránh API khởi động khi PostgreSQL chưa sẵn sàng. Kiểm tra nếu cần:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.db.yml ps
```

Database là **edumind_db**, container `edumind-ai-postgres-1`, cổng local `127.0.0.1:5433`. Dữ liệu nằm trong volume hiện có; lệnh khởi động không tạo một database test riêng.

## Bước 4 — Khởi động backend, hai worker và frontend

Lần đầu chạy sau khi sửa/cập nhật code:

```powershell
.\.venv\Scripts\python.exe tools/run_local.py start --build
```

Script tự chạy migration, build frontend, rồi khởi động:

| Thành phần | Vai trò |
| --- | --- |
| Backend, cổng 8000 | API nội bộ |
| PDF worker | Xử lý tài liệu tải lên |
| V2 worker | Chuẩn bị tri thức và tạo học liệu AI |
| Frontend, cổng 3000 | Web và proxy `/api/v1` tới backend |

Thành công khi terminal hiện:

```text
Web: http://127.0.0.1:3000
```

Nếu code/cấu hình không đổi và đã có bản build, những lần khởi động sau chỉ cần:

```powershell
.\.venv\Scripts\python.exe tools/run_local.py start
```

Launcher chạy các dịch vụ nền; không cần mở thêm terminal chạy uvicorn, worker hoặc `npm run dev`. Worker AI có thể cần thêm thời gian nạp model; xem trạng thái hệ thống trong tab **AI Pipeline v2** trước khi tạo học liệu.

## Bước 5 — Kiểm tra kết nối và mở Cốc Cốc

```powershell
.\.venv\Scripts\python.exe tools/smoke_docker.py
```

Mong đợi **4 dòng PASS** cho trang chủ, health, database và bảo vệ đăng nhập. `auth/me` trả **401** trong bài smoke là đúng vì bài kiểm tra không đăng nhập. Script chỉ kiểm tra kết nối/quyền truy cập, không gọi LLM và không chứng minh chất lượng học liệu.

Mở **http://127.0.0.1:3000** bằng Cốc Cốc, hoặc chạy:

```powershell
Start-Process -FilePath 'C:\Program Files\CocCoc\Browser\Application\browser.exe' -ArgumentList 'http://127.0.0.1:3000'
```

Nếu đường dẫn trình duyệt trên máy khác, mở Cốc Cốc thủ công và nhập địa chỉ web.

## Bước 6 — Đăng nhập và sử dụng

1. Đăng nhập tài khoản **dai@example.com**. Tài khoản này đã có quyền quản trị.
2. Mật khẩu mới được lưu riêng tại `tmp/private/dai-admin-access.json`. Mở file trên máy để xem; mật khẩu cũ trong ảnh trước đây đã được thay. Cập nhật mật khẩu đã lưu của Cốc Cốc nếu trình duyệt còn điền bản cũ.
3. Vào **Tài liệu**, mở `EduMind_AI_Tai_lieu_test_CSDL.pdf` đã có trong tài khoản, hoặc tải PDF khác.
4. Dùng **Đọc PDF & hỏi đáp**, **Sơ đồ tư duy**, **Chất lượng dữ liệu** để xem nguồn/tổng quan. Mindmap tổng quan mở từ dữ liệu đã có; nếu chưa đủ quan hệ kiến thức được kiểm định, giao diện sẽ báo rõ.
5. Trong **AI Pipeline v2**, chờ worker sẵn sàng, kiểm tra tri thức đã chuẩn bị. Khi cần tạo mới, bật đồng ý gửi nguồn tới OpenAI rồi chọn thao tác. Các thao tác AI chủ động có thể phát sinh phí API.
6. Trang **Quản trị** hiển thị sử dụng AI và hàng đợi duyệt góp ý. Trang **Mật khẩu & tài khoản** cho phép tự đổi mật khẩu.

Học liệu `needs_review` chưa được công bố là kết quả kiểm định, không phải lỗi đăng nhập hay database. Các lỗi Core còn mở và kết quả thực tế nằm tại [06](06_KIEM_THU_VA_XU_LY_SU_CO.md) và [07](07_BAN_GIAO_HUY.md).

## Khởi động lại sau khi sửa code hoặc cấu hình

Đảm bảo database đang chạy, rồi dùng:

```powershell
.\.venv\Scripts\python.exe tools/run_local.py restart --build
.\.venv\Scripts\python.exe tools/smoke_docker.py
```

Nếu chỉ khởi động lại cùng bản build, dùng `restart` không có `--build`. Thay `backend/.env` cần khởi động lại cả API/worker; launcher thực hiện đồng bộ các dịch vụ này.

## Dừng khi dùng xong

Dừng ứng dụng local, giữ database và PDF:

```powershell
.\.venv\Scripts\python.exe tools/run_local.py stop
```

Nếu muốn dừng cả PostgreSQL, sau khi các ứng dụng dùng database đã dừng:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.db.yml stop postgres
```

Dùng `stop` để giữ dữ liệu. Không dùng `down -v` vì có thể xóa volume database.

## Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
| --- | --- |
| Không nhận lệnh `docker` | Kiểm tra Docker Desktop đã cài/mở; đóng và mở lại terminal sau khi cài để cập nhật PATH. |
| Không kết nối được Docker Engine | Đợi Docker Desktop khởi động, chạy lại Bước 3. |
| Không thấy `.venv\Scripts\python.exe` | Kiểm tra đúng thư mục `E:\project\EduMind_AI-main`; nếu là máy mới, cài môi trường theo tài liệu 02. |
| `Shared PostgreSQL is unavailable` | Chạy Bước 3, đợi database healthy; kiểm tra cấu hình DB hiện hành trong backend/.env. |
| Báo cổng 3000/8000 đang được dùng | Xem `status`. Nếu là phiên launcher hiện tại, dùng `restart --build`. Nếu đang chạy full Docker, dừng các service ứng dụng Docker trước khi chạy local; hướng dẫn ở tài liệu 02. Không mở phiên khác ở 3001/8001. |
| Không đăng nhập được với mật khẩu trong ảnh cũ | Dùng mật khẩu mới trong file riêng tư ở Bước 6. |
| UI chưa cập nhật sau khi sửa | Dùng `restart --build`, đợi build xong rồi tải lại trang. |
| Worker AI chưa sẵn sàng | Chờ nạp model, làm mới trạng thái AI Pipeline v2; kiểm tra log v2 nếu vẫn offline. |
| Web mở nhưng báo chưa kết nối được máy chủ | Chạy smoke; nếu FAIL, kiểm tra status và log backend/frontend bên dưới. |

Đọc log trong PowerShell:

```powershell
Get-Content tmp/local-runtime/backend.stderr.log -Tail 40
Get-Content tmp/local-runtime/pdf.stderr.log -Tail 40
Get-Content tmp/local-runtime/v2.stderr.log -Tail 40
Get-Content tmp/local-runtime/frontend.stderr.log -Tail 40
```

Tóm tắt chuỗi khởi động khi ứng dụng đang dừng: **mở Docker Desktop → vào thư mục dự án → chạy database và đợi healthy → chạy launcher → smoke → mở http://127.0.0.1:3000**.

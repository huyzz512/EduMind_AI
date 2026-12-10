# EduMind AI — Đại: tự đánh giá, motion UI và tích hợp

> Cập nhật 11/12/2026: [BKT V2, bảo mật và Compact UI](README_COMPACT_FULLSTACK.md)
> thay thế các giới hạn lịch sử bên dưới về BKT V2, auth limiter và thu hồi phiên.

> Vòng tính năng tiếp theo được bàn giao tại [Product Highlights](README_PRODUCT_HIGHLIGHTS.md),
> gồm dẫn chứng chéo, mindmap BKT, Command Palette và Focus Studio/hàng đợi ôn tập.

Ngày kiểm tra: 10/12/2026. Phạm vi: Full-stack / Product & Integration Lead.
Không thay đổi thuật toán, provider, schema hoặc ngưỡng Quality Gate/BKT của Huy trong `ai_core/`.

## 1. Tự đánh giá trước thay đổi

Đã đối chiếu frontend, endpoints/services/worker backend, migration 0001–0011,
Compose/Dockerfiles, `docs/ai/INTEGRATION_CONTRACT.md` và tài liệu bàn giao trong `readme_dai/`.
Tài liệu các bước cũ mô tả các mốc lịch sử; mã hiện tại có worker riêng và tự lập chỉ mục khi tạo học liệu.

| Mảng | Đã có | Điểm yếu tìm thấy |
| --- | --- | --- |
| Frontend / UX | Token màu light/dark đạt kiểm tra contrast, focus ring, responsive, empty state, nhiều skeleton | Chưa có motion chung; flashcard đổi chữ tức thì; một số vùng tải chỉ hiện chữ; thiếu count-up, thanh mastery động và điều khiển nhánh mindmap |
| AI V2 | PostgreSQL durable queue; lease/token/heartbeat; backoff có giới hạn; Redis wakeup dự phòng polling; idempotency; chỉ phục vụ accepted | `setInterval` có thể gọi chồng; lỗi job hiển thị mã/raw detail tiếng Anh; frontend không có deadline; lỗi tải artifact hoàn tất chưa có đường retry tải lại hiệu quả |
| Học tập / BKT | Quiz v1 chấm trên server; khóa session và advisory lock theo learner/concept; answers, mastery, session commit nguyên tử; fingerprint chống nộp lặp | Thiếu phản hồi chuyển câu và biểu diễn mastery; tự đánh dấu flashcard và quiz V2 chưa cập nhật BKT v1, cần giữ mô tả đúng |
| Vận hành / bảo mật | HttpOnly cookie, Origin guard cho cookie mutation, ACL theo owner, auth limiter, request ID/log có lọc, health API/DB/worker, private uploads | Auth limiter theo process; chưa có thu hồi từng phiên phía server; log lỗi startup worker có thể in traceback driver; container V2 hiện hữu bị lệch cấu hình DB |

Kiểm thử nền: frontend 67 pass / 3 fail. Hai kiểm tra còn đòi Google font dù repo đã chuyển sang
font hệ thống; một kiểm tra nhầm rate limiting với quota. Backend 157 pass / 1 fail / 8 skip:
test cũ kỳ vọng 409 khi chưa lập chỉ mục thủ công, trong khi service đã tự index tài liệu có quyền truy cập.

## 2. Thay đổi đã triển khai

- Motion CSS dùng 150/250/350ms và `cubic-bezier(0.22, 1, 0.36, 1)`; vào trang bằng fade,
  thẻ/danh sách vào theo nhịp, micro-interaction nút/tab/badge. Không thêm dependency.
- Shimmer cho route, trang chủ, thư viện, dashboard, PDF, quiz và V2; giữ thông báo screen reader.
- Flashcard hai mặt 3D có backface ẩn, slide theo chiều đổi thẻ, vuốt ngang và điều khiển phím.
  Đổi thẻ giữ focus bàn phím; tiến độ dùng scaleX. Dấu nhớ vẫn chỉ lưu theo user/document trên thiết bị.
- Quiz chuyển từng câu và giữ lựa chọn, tìm câu chưa trả lời khi nộp thiếu;
  highlight đúng/sai chỉ sau server chấm, rung nhẹ câu sai, viền sáng một lần khi điểm >=80%.
  Thanh mastery dùng đúng `mastery_next`/mastery server trả về; thử nộp lại dùng cùng session.
- Mindmap giữ các cạnh có evidence, thu/mở nhánh với fade, xử lý đồ thị có chu trình,
  highlight cạnh khi hover/focus điều khiển nhánh; zoom/fit/đưa node vào giữa trong 250ms.
- Dashboard đếm số trong 350ms, vẽ đường tiến độ, chuyển độ rộng phân bố BKT.
  Số liệu vẫn lấy từ API; số null hiển thị dấu gạch. Screen reader đọc giá trị cuối.
- `prefers-reduced-motion` tắt CSS animation/transition; hook dùng cho counter, zoom/pan và scroll chat.
- Polling đợi lần đọc trước kết thúc, dừng khi tab ẩn, kiểm tra ngay khi quay lại, dọn timer/listener.
  Hủy GET cũ khi refresh/unmount; PDF vẫn tự theo dõi khi mở lại mà URL không còn `job`.
- Deadline bao gồm cả đọc response body: GET/PDF 30 giây, POST 180 giây tương ứng proxy local.
  Không tự retry POST; timeout nhắc làm mới trạng thái trước khi gửi lại vì worker có thể vẫn chạy.
- Lỗi provider/parser/worker và Quality Gate V2 chuyển sang tiếng Việt; giữ request ID,
  phân biệt rate limit/quota, không in `safe_detail` hoặc raw provider body trong lỗi job.
  Retry trạng thái cũng tải lại artifact đã hoàn tất nếu lần tải trước thất bại.
- Worker xóa probe cũ khi startup, thoát bằng mã lỗi và log event an toàn khi DB không sẵn sàng;
  lỗi dọn heartbeat lúc shutdown không che mất lỗi gốc hoặc để lại probe healthy.
- Đồng bộ test với font hệ thống và auto-index hiện hành; bổ sung kiểm tra ACL của auto-index,
  từ chối tài liệu không có chunks, deadline/cancellation/polling/đồ thị và lỗi worker startup/shutdown.

Không cần migration mới. Các ràng buộc và cơ chế giao dịch hiện có vẫn được kiểm tra qua backend suite.
Không tự bật feature flag, gửi PDF tới AI hoặc cập nhật container/secret/volume đang chạy.

## 3. Các file thay đổi

| Nhóm | File |
| --- | --- |
| App / layout | `frontend/app/{globals.css,layout.tsx,loading.tsx,template.tsx,page.tsx}`, `frontend/app/{documents,dashboard}/page.tsx` |
| UI chung | `frontend/components/{site-shell,status-badge,motion-primitives,pipeline-stepper}.tsx` |
| Học tập / workspace | `frontend/components/{document-detail,document-flashcard-deck,document-quiz,document-reader,document-v2-lab,learning-mindmap}.tsx` |
| Client integration | `frontend/lib/{api,api-transport,polling,ai-errors,vi-labels,mindmap-display}.ts` |
| Frontend tests | `frontend/tests/{ai-errors,contracts,theme-a11y,motion-integration}.test.mjs`, `frontend/package.json` (thêm `npm test`) |
| Worker / backend tests | `backend/app/workers/health.py`, `backend/tests/{test_learning,test_worker_health_failures}.py` |
| Bàn giao | `readme_dai/README_MOTION_INTEGRATION_AUDIT.md` |

## 4. Kết quả kiểm tra

| Kiểm tra | Kết quả |
| --- | --- |
| `npm.cmd test` | 78/78 pass, gồm theme-a11y, flashcard-deck, ui-v3-controls và contracts |
| `npm.cmd run lint:types` | Pass |
| `npm.cmd run build` | Next.js production build thành công; không tải Google font |
| Toàn bộ `backend/tests` | 169/169 pass, không skip khi bật PostgreSQL test cô lập |
| Compose `config --quiet` | Pass |
| Backend đang chạy `/api/v1/health/db` | HTTP 200 |
| Chrome headless, API fixture riêng | Desktop 1440px; mobile 390px và 320px; light/dark; reduced motion; không runtime exception |

Browser smoke đã kiểm tra lật/đổi thẻ, giữ focus phím, quiz chỉ lộ đáp án sau nộp,
mastery bar, thu/mở mindmap, dịch lỗi V2 và thao tác retry.
Ảnh và kết quả chạy nằm trong `tmp/motion-ui-review/` (thư mục tạm không commit).
Fixture chỉ được chèn trong profile Chrome kiểm thử; không thêm dữ liệu giả vào sản phẩm.
Chưa chạy paid OpenAI/BGE end-to-end hoặc load test; các kết quả trên không phải benchmark AI.

## 5. Kiểm tra nhanh local

Từ thư mục gốc, PowerShell:

```powershell
Push-Location frontend
npm.cmd test
npm.cmd run lint:types
npm.cmd run build
Pop-Location

# PostgreSQL test tự tạo cluster trên cổng tạm, không dùng database đang chạy.
$env:EDUMIND_TEST_POSTGRES_BIN = 'C:\Program Files\PostgreSQL\18\bin'
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --basetemp=tmp/pytest-motion-local
Remove-Item Env:EDUMIND_TEST_POSTGRES_BIN
```

Nếu PostgreSQL binaries ở nơi khác, thay đường dẫn trên. Nếu bỏ biến opt-in,
8 test PostgreSQL concurrency/migration sẽ skip; các test khác vẫn chạy.
Để xem UI local khi Docker đã chiếm cổng 3000: trong `frontend/` chạy
`npm.cmd run dev -- --port 3001`, mở `http://127.0.0.1:3001`.

## 6. Docker và vấn đề worker hiện hữu

Quan sát chỉ đọc: backend có DATABASE_URL khớp Compose hiện tại và DB health trả 200;
`edumind-ai-v2-worker-1` có DATABASE_URL khác cả backend lẫn Compose,
log báo PostgreSQL từ chối mật khẩu. Đây là container có cấu hình cũ, không phải lỗi thuật toán AI.
Không in giá trị thông tin đăng nhập trong báo cáo.

Kiểm tra cấu hình và đưa bản code mới vào image:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 config --quiet
# Dockerfile backend được khai báo tại service migrate; các worker dùng chung image.
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 build migrate frontend
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 up -d
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 ps
```

Để chỉ đồng bộ cấu hình worker cũ khi các dịch vụ phụ thuộc đang healthy:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 up -d --no-deps --force-recreate v2-worker
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 logs --since=2m v2-worker
```

Lệnh trên không xóa volume hoặc đổi mật khẩu. Sau khi chạy, kiểm tra worker healthy,
V2 UI báo worker online, upload PDF thử và xác nhận lỗi/retry bằng tài liệu có quyền sử dụng.
Nếu chưa cấu hình model/feature flag thật, V2 vẫn là tính năng opt-in và sẽ báo chưa sẵn sàng.
Các giới hạn production còn lại: limiter nhiều replica, thu hồi phiên, TLS, backup/restore,
log tập trung và kiểm thử tải cần được triển khai trong môi trường phù hợp.

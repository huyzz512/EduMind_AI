# EduMind AI — Đại: BKT V2, vận hành và giao diện gọn

> Vòng tiếp theo: [Tối ưu context, cache và usage LLM](README_TOKEN_OPTIMIZATION.md), gồm migration 0013.

Ngày bàn giao: 11/12/2026. Chỉ phạm vi Full-stack / Product & Integration Lead.
Không sửa file, thuật toán, schema hoặc ngưỡng trong `ai_core/`.

## Thay đổi

- **BKT V1 ↔ V2:** Quiz V2 chỉ chấm câu accepted, ánh xạ blueprint tới đúng unit/concept
  trong cùng tài liệu và revision. Hai luồng dùng chung adapter `record_bkt_observation`
  trong `services/learning.py`; giữ engine và tham số AI Core. Khóa job rồi khóa learner/concept
  theo thứ tự; submission, điểm và mastery commit cùng transaction. Cùng đáp án trả kết quả cũ;
  đáp án khác bị từ chối. Dashboard hợp nhất điểm V1/V2 và cùng bảng mastery.
- Bài V2 lịch sử đã chấm không tự chạy lại BKT. Bài chưa chấm nhưng thiếu metadata hợp lệ
  trả `quiz_concept_mapping_unavailable`, có thông báo tiếng Việt để tạo bài mới.
- **PDF:** sanitizer dùng chung trong processing, DTO page/chunk và sources; thêm
  `display_text` / `display_quote`. Loại glyph PUA/hộp lỗi và nhãn rời, nối dòng mềm,
  giữ tiêu đề/danh sách. Raw text, canonical cleaned text, chunk, quote, hash và offsets
  không bị viết lại. Drawer highlight trên bản nguồn chính xác.
- Backend thêm `GET /learning/documents/{id}/topic-suggestions`, có owner guard, chỉ dùng
  đề mục/chủ đề accepted hợp lệ. Frontend lọc lại glyph lỗi, tên ảnh/slide và ký hiệu rời.
- **Auth:** migration `0012_user_token_version.py`, `User.token_version=1`, claim `tv` trong
  JWT/cookie và kiểm tra với DB. `POST /auth/change-password` nhận `current_password`,
  `new_password`; `POST /auth/logout-all` thu hồi toàn bộ token/cookie. Đổi mật khẩu khóa user
  trước khi kiểm tra; cookie mutation vẫn kiểm tra Origin. Frontend không lưu JWT vào storage.
- **Rate limit:** Redis Lua tăng bộ đếm/đặt TTL nguyên tử; key không chứa IP thô;
  connect/read deadline 200ms, chạy ngoài event loop, circuit breaker 5 giây. Đã cấu hình Redis
  mà Redis lỗi: tạm từ chối auth với 429 + Retry-After, không nhân hạn mức theo replica.
  Không cấu hình URL: limiter local có giới hạn cho phát triển. Compose dùng Redis DB 1 cho auth,
  DB 0 cho wakeup; Redis chạy cả khi tắt V2. Vẫn dùng transport peer, không tin X-Forwarded-For.
  Đăng nhập, đăng ký và đổi mật khẩu đều chịu giới hạn.
- **Admin:** `GET /admin/jobs/failed?limit=50`; `POST /admin/jobs/{pdf|v2}/{job_id}/requeue`.
  Kiểm tra admin, khóa job, revision/consent/flag/hạn mức active của V2; tối đa 2 lần retry thủ công.
  Không retry PDF đã có pages/chunks hoặc job active; gọi lặp khi queued không thêm job.
  Danh sách không trả raw error/provider body.
- **Storage:** `DELETE /documents/{id}` chỉ owner, trả 409 khi có job queued/running.
  Chặn path thoát upload root/symlink. Rename file private trước commit, phục hồi nếu DB lỗi;
  commit rồi unlink; DB cascade dọn dữ liệu phụ thuộc. Không xóa thư mục đệ quy.
  Nếu unlink lỗi, log `document_quarantine_cleanup_pending`; file `.ID.delete-*` không còn
  truy cập qua API, operator cần dọn lại. Nếu process chết giữa rename/commit, đối chiếu DB
  trước khi phục hồi hoặc dọn file quarantine.
  Đã sửa race Windows khi `Path.resolve()` trả tiền tố `\\?\` khác nhau giữa root/file;
  chỉ chuẩn hóa drive/UNC tương đương khi so sánh, vẫn chặn escape và device namespace.
- **Docker:** một `backend.Dockerfile` cài đủ Redis, kiểm tra import hai worker; bỏ Dockerfile
  hotfix/redisfix. Backend, PDF worker và V2 worker dùng cùng environment anchor/DATABASE_URL.
  Không thay secret, volume hoặc rollout container sản phẩm trong vòng này.
- **UI:** container `max-w-6xl`, body 15px, section 18–20px, card p4/p5, hero/header gọn.
  Ba thống kê thư viện cùng một hàng trên mobile. Header có nút submit desktop/mobile;
  thư viện có Tìm kiếm/Xóa, đồng bộ query URL khi tìm ngay trên cùng route.
- **Quiz:** bỏ prefix đáp án khi render, keycap A–D, giữ radio native cho bàn phím/screen reader;
  stepper/toàn bộ, hover, chọn, đúng/sai, mastery và nút nguồn. Chỉ gộp câu cùng stem chuẩn hóa
  và cùng tập lựa chọn riêng biệt; ánh xạ theo text sang **toàn bộ ID gốc** khi submit,
  kể cả option đổi thứ tự. Không gộp theo suy đoán ngữ nghĩa.
- Reader/sources/flashcard dễ đọc với 72ch, line-height 1.7, giữ zoom và dẫn chứng.
  Motion 150/250/300ms, curve hiện hành, reduced motion và flashcard 3D được giữ.

## File chính

| Nhóm | File |
| --- | --- |
| BKT / Dashboard | `backend/app/services/{learning,quiz,v2_quiz,dashboard}.py`, `db/models/ai_v2.py` |
| Text / topic / nguồn | `services/{text_display,pdf_processing,learning_sources}.py`, `schemas/documents.py`, `api/v1/endpoints/learning.py` |
| Auth / limiter | `core/{security,rate_limit,http_hardening,config}.py`, `api/dependencies.py`, `endpoints/auth.py`, `schemas/auth.py`, `db/models/user.py`, `backend/.env.example`, migration 0012 |
| Admin / storage | `endpoints/{admin,documents}.py`, `services/storage.py` |
| App / UI | `frontend/app/{globals.css,page.tsx,documents/page.tsx}`, `components/{site-shell,document-quiz,document-v2-lab,document-reader,document-detail,document-flashcard-deck,evidence-button}.tsx` |
| Frontend helpers | `frontend/lib/{text,topic-suggestions,quiz-display,types,ai-errors}.ts` |
| Test | `backend/tests/{test_product_integration,test_v2_ui_quiz_stage4,test_worker_postgres}.py`, `frontend/tests/{compact-product,ui-v3-controls}.test.mjs` |
| Hạ tầng | `infra/docker/{backend.Dockerfile,compose.full.yml}` |

## Kiểm chứng

| Kiểm tra | Kết quả |
| --- | --- |
| `npm.cmd test` | 91/91 pass |
| `npm.cmd run lint:types` | Pass |
| `npm.cmd run build` | Production build pass |
| Toàn bộ backend, bật PostgreSQL test riêng | 194/194 pass, không skip |
| Storage Windows đồng thời | 2.000 thao tác tổng hợp, không lỗi containment; upload concurrency PostgreSQL pass |
| Redis container tạm | 3 instance / 30 request đồng thời chỉ cho 5; TTL reset; ngắt Redis thì deny |
| Compose config | Pass, không in thông tin đăng nhập |
| Browser production + fixture riêng | 390px/1440px; tìm kiếm, Quiz duplicate/nguồn/Esc, text cleanup, 3D, dark/reduced motion; không runtime exception |

Hồi quy browser vòng Product Highlights cũng pass: Mindmap BKT/minimap, Spotlight,
Focus/phím tắt, floating toolbar, hàng đợi ôn tập và hủy retrieval khi query thay đổi.

Ảnh/kết quả: `tmp/compact-ui-review/`; script Redis: `tmp/redis-integration-check.py`.
Đây là kiểm thử adapter và fixture UI; chưa chạy paid OpenAI/BGE end-to-end hoặc benchmark AI.

## Chạy lại và triển khai

Từ repo root, PowerShell:

```powershell
Push-Location frontend
npm.cmd test
npm.cmd run lint:types
npm.cmd run build
Pop-Location
$env:EDUMIND_TEST_POSTGRES_BIN = 'C:\Program Files\PostgreSQL\18\bin'
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --basetemp=tmp/pytest-compact-local
Remove-Item Env:EDUMIND_TEST_POSTGRES_BIN
```

Backend cần dependency từ `backend/pyproject.toml`, gồm Redis. Nếu không bật biến PostgreSQL,
10 test PostgreSQL skip. Cluster test dùng cổng tạm riêng, không dùng DB sản phẩm.

Local, dùng DATABASE_URL môi trường đích và virtualenv đã cài backend:

```powershell
Push-Location backend
python -m alembic -c alembic.ini upgrade head
Pop-Location
```

Token cũ thiếu `tv` bị thu hồi; cần đăng nhập lại sau nâng cấp.

Docker, sau khi sao lưu theo quy trình môi trường đích:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 config --quiet
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 build migrate frontend
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 up -d
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 ps
```

Migrate chạy 0012 trước API/worker. `up -d` đồng bộ anchor mới cho worker cấu hình cũ,
không xóa volume. Đã kiểm tra config, chưa chạy rollout lên container sản phẩm.

Kiểm tra màn hình: `/documents` ở 390px, tìm trên header rồi tìm/Xóa trong thư viện;
mở Quiz, chuyển từng câu/toàn bộ, chọn đáp án, nộp và mở nguồn/Esc; mở reader/sources/flashcard
kiểm tra dòng vụn và glyph lỗi. Với V2 đã bật/cấu hình, nộp Quiz mới rồi mở Dashboard đối chiếu
điểm/mastery; gửi lại cùng payload phải trả cùng kết quả và không cập nhật mastery lần hai.

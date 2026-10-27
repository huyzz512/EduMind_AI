# EduMind AI (bản (4)) – bản vá chẩn đoán Quality Gate cho Tóm tắt/Mindmap

## Vấn đề đã xác nhận qua source

- Nút "AI đề xuất thêm" sử dụng `answerQuestion` (API retrieval/answer). Điều này không làm cho học liệu mới vượt `QualityGateService`.
- `QualityGateService` yêu cầu đầy đủ 6 điểm (grounding, completeness, consistency, coverage, uniqueness, format_validity); nếu có điểm `None`, DQS không tính được và học liệu có thể `needs_review`.
- `frontend/lib/vi-labels.ts` hiện chưa phân biệt các mã lỗi quan trọng (`components_not_evaluated`, `mindmap_no_sourced_relations`, v.v.) nên hiển thị cảnh báo quá chung.
- `generateLearning()` cũ truy xuất tối đa 5 chunks, budget 1024 tokens; với sơ đồ có nhiều quan hệ, phạm vi này có thể chưa đủ.

## File thay đổi

1. `backend/app/schemas/learning.py` – thêm `quality_components` (không thêm raw candidate).
2. `backend/app/services/learning.py` – trả điểm thành phần an toàn, ghi log `learning_quality_decision` với mã lỗi/điểm chưa đánh giá; vẫn ẩn payload khi `needs_review/rejected`.
3. `backend/tests/test_learning.py` – test điểm thành phần và che payload.
4. `frontend/lib/types.ts` – trường `quality_components` là **optional**, tương thích API trước.
5. `frontend/lib/api.ts` – mindmap: top_k=8, token_budget=2600; summary: top_k=7, token_budget=2100; flashcard/mcq giữ top_k=5 và 1024. Tất cả <= giới hạn schema. Tăng context có thể tăng chi phí/thời gian Gemini.
6. `frontend/lib/vi-labels.ts` – thông báo tiếng Việt chính xác cho nguyên nhân bị từ chối, không hiện engineering warnings vốn tồn tại với mọi ứng viên.
7. `frontend/lib/topic-suggestions.ts` – bỏ khẳng định sai rằng "chủ đề chưa cụ thể" là nguyên nhân duy nhất của HTTP 409.
8. `frontend/components/document-learning.tsx` – xem DQS và 6 tiêu chí đánh giá; lý do cụ thể của trạng thái `needs_review`.
9. `frontend/tests/contracts.test.mjs` – kiểm tra wiring của phần hiển thị.

## Cách áp dụng

1. Sao lưu hoặc commit mã nguồn đang có (`git status`, `git diff`), không ghi đè phiên bản người khác vừa push mà chưa đối chiếu.
2. Giải nén ZIP vào `E:\java1\EduMind_AI-main` (sao chép đúng các đường dẫn trong gói) hoặc dùng VS Code Compare để hợp nhất với code mới.
3. Trong CMD tại thư mục dự án:

```
.\.venv\Scripts\python.exe -m pytest backend\tests\test_learning.py -q
.\.venv\Scripts\python.exe -m pytest ai_core\tests -q
cd frontend
npm run lint:types
npm run test:contracts
cd ..
```

4. Để dùng image Backend có sẵn thư viện PyTorch và tránh tải lại model/thư viện (yêu cầu file `infra/docker/backend.hotfix.Dockerfile` và tag `edumind-backend:base` từ lần trước):

```
docker image inspect edumind-backend:base
docker build --pull=false -f infra/docker/backend.hotfix.Dockerfile -t edumind-backend:local .
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --no-build --no-deps --force-recreate backend
```

Nếu không còn image base, kiểm tra `docker images` và tạo tag đúng từ image Backend đang chạy; không dùng `docker compose down -v`.

5. Build và cập nhật Frontend:

```
docker compose --env-file .env.docker -f infra\docker\compose.full.yml build frontend
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --no-build --no-deps --force-recreate frontend
```

6. Kiểm tra thông tin lý do Quality Gate:

```
docker compose --env-file .env.docker -f infra\docker\compose.full.yml logs --since=15m backend | findstr /i "learning_quality_decision"
```

## Các điều **không** được khẳng định

- Gemini gợi ý chủ đề là hợp lệ theo PDF **không có nghĩa** summary/mindmap sẽ `accepted`.
- Bản vá không bypass bất kỳ hard gate hay hạ ngưỡng DQS nào. Nếu PDF không có quan hệ bằng chứng hoặc nội dung sinh ra được paraphrase mà chưa có evaluator, `needs_review` là kết quả phù hợp.
- Bản vá không sửa `ai_core` của Huy (để tránh đè bản cập nhật vừa merge). Nếu log vẫn có `unknown_evidence_id`, `uncertain_knowledge_claim`, `mindmap_edge_relation_not_grounded`, Huy cần xử lý bằng chứng/generation theo mã lỗi mới.

## Đã kiểm thử từ ZIP (4) trong sandbox

- `ai_core/tests`: **309 passed, 2 skipped** (BGE/Gemini thật chưa kiểm tra).
- `backend/tests/test_learning.py`: **6 passed**.
- `frontend/tests/contracts.test.mjs`: **14 passed**.
- TypeScript/TSX: cú pháp của các file thay đổi **không có lỗi**. Chưa chạy `next build` hay thử trên container/model thật của máy bạn.

Không xóa PostgreSQL, dữ liệu PDF hoặc trọng số BGE-M3.

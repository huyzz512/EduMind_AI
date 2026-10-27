# Sửa lỗi EduMind AI: `learning review explains missing metrics` (13/14)

## Vì sao xảy ra?

Bản nâng cấp giao diện đã giữ lại `LearningCard` cũ, làm mất phần hiển thị `missingMetrics` từ bản vá Quality Gate, đồng thời có thể làm mất `quality_components`, một số mã lỗi Quality Gate tiếng Việt và mức truy xuất RAG. Đó là nguyên nhân `assert.ok(card.includes('missingMetrics'))` không đạt. Đây là test kiểm tra hợp đồng mã nguồn, không phải bằng chứng AI Core lỗi.

## Cách cập nhật an toàn

1. Đặt `fix_edumind_learning_quality_merge.py` ở **thư mục gốc** `E:\java1\EduMind_AI-main` (ngang hàng với `frontend`, `backend`).
2. Kiểm tra thay đổi đang có:

   ```bat
   cd /d E:\java1\EduMind_AI-main
   git status --short
   ```

3. Chạy script:

   ```bat
   .\.venv\Scripts\python.exe fix_edumind_learning_quality_merge.py
   ```

   Hoặc `py -3 fix_edumind_learning_quality_merge.py` nếu không có Python trong `.venv`.

4. Script chỉ hợp nhất đúng 4 file:
   - `frontend/components/document-learning.tsx` — nguyên nhân `needs_review`, `missingMetrics`, DQS và 6 điểm đánh giá, giữ phần Flashcard tự đánh giá đang có.
   - `frontend/lib/types.ts` — `quality_components` optional.
   - `frontend/lib/vi-labels.ts` — các mã lỗi Quality Gate và lọc cảnh báo không chặn.
   - `frontend/lib/api.ts` — giữ nguyên API quản trị/Quiz mới, tăng top_k/budget phù hợp với Summary/Mindmap, sửa thông báo 409 không tự quy lỗi cho chủ đề.

   Nếu một đoạn đã có, script bỏ qua. Nếu cấu trúc file khác dự kiến, script dừng và không sửa file nào. File được thay đổi sẽ có bản sao lưu `.before_quality_merge` cùng thư mục.

5. Kiểm thử:

   ```bat
   cd frontend
   npm run lint:types
   npm run test:contracts
   ```

   Nếu đã tạo `frontend/tests/enhancements.test.mjs`:

   ```bat
   node --test tests/enhancements.test.mjs
   ```

6. Chỉ sau khi kiểm thử thành công mới build lại Frontend:

   ```bat
   cd ..
   docker compose --env-file .env.docker -f infra\docker\compose.full.yml build frontend
   docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --no-build --no-deps --force-recreate frontend
   ```

## Kiểm thử của bản hợp nhất

- 14/14 hợp đồng (gồm test bị lỗi) + 5/5 test nâng cấp: PASS trên bản nguồn ZIP (4) đã áp dụng nâng cấp.
- TypeScript transpile syntax: 0 lỗi trên 4 file được sửa.
- Chạy lại script lần hai: không đổi file nào (idempotent).
- Chưa xác nhận `tsc --noEmit`, Next production build hoặc Docker trên máy người dùng.

## Không làm

- Không chỉnh Backend/AI Core/Huy, không đụng DB hay PDF.
- Không thay đổi Quality Gate để cưỡng ép `needs_review` thành `accepted`.
- Không xóa phần Admin, khôi phục Quiz, Flashcard tự đánh giá hay seed ngẫu nhiên.
- Không khẳng định rằng học liệu sẽ được duyệt sau sửa UI. Các giá trị `grounding=None`/`consistency=None` vẫn cần Backend và AI Core thực sự đánh giá.

Lưu ý: Nếu bạn đã chạy nhiều bản ZIP và `git apply`, trạng thái file có thể khác bản dựng thử. Script sẽ dừng nếu không tìm thấy vị trí sửa an toàn, thay vì ghi đè.

# EduMind AI – Sửa số câu hỏi Quiz (phiên bản Frontend)

## Vì sao chọn 5 nhưng chỉ có 1?

Trong AI Core `MCQGenerator` trả về **một candidate MCQ cho mỗi yêu cầu tạo** (file `ai_core/edumind_ai_core/generation/services.py`). Ô `Số câu luyện tập` được gửi khi `startQuiz` chọn câu từ ngân hàng đã `accepted`. Nếu ngân hàng chỉ có 1 câu, ấn bắt đầu lấy được 1 câu.

## Bản sửa làm gì?

- `frontend/components/document-quiz.tsx`: Nút **Tạo đủ câu** (thay vì tạo một câu) đọc số lượng câu **đủ điều kiện** từ `/quiz/.../recommendations` rồi thực hiện lần lượt các lần gọi `/learning/.../generate`, mỗi lần tối đa một câu. Sau mỗi lần, kiểm tra ngân hàng thực tế; dừng khi đủ số câu, khi lỗi, khi hai lần liên tiếp không tăng số câu hợp lệ, hoặc khi người dùng yêu cầu dừng.
- Giao diện hiển thị `đã có X/Y câu`, tiến độ gọi AI, **Dừng tạo thêm**, và **Làm với X câu hiện có** khi không thể tạo đủ.
- Bắt đầu làm bài với `Y` câu sẽ từ chối nếu chưa đủ, trừ khi người dùng chủ động chọn làm với số câu hiện có. Tránh trường hợp chọn 5 nhưng im lặng nhận 1.
- Không nhân bản câu hỏi, không bỏ Quality Gate, không tiết lộ đáp án trước khi chấm. Vẫn cho Gemini gợi ý chủ đề, hiện tên chủ đề và sử dụng lịch sử chấm/BKT.

### Các file

- `frontend/components/document-quiz.tsx`: phiên bản mới được sửa chính.
- `frontend/components/document-learning.tsx` và `frontend/lib/topic-suggestions.ts`: giữ đồng bộ với gói 3 file trước đó, **không có sửa chữa mới** cho hai file này.

## Cài đặt (Windows CMD)

1. Sao lưu file `frontend/components/document-quiz.tsx` hiện tại nếu đã chỉnh riêng.
2. Giải nén tại `E:\\java1\\EduMind_AI-main` để giữ nguyên cấu trúc thư mục. Nếu hai file còn lại đã được cài từ bộ trước, chỉ cần chép đè `document-quiz.tsx`.
3. Kiểm tra: `cd /d E:\\java1\\EduMind_AI-main\\frontend` rồi `npm run lint:types` và `npm run test:contracts`.
4. Về gốc dự án `cd /d E:\\java1\\EduMind_AI-main` và chạy:

   ```bat
   docker compose --env-file .env.docker -f infra\\docker\\compose.full.yml config -q
   docker compose --env-file .env.docker -f infra\\docker\\compose.full.yml build frontend
   docker compose --env-file .env.docker -f infra\\docker\\compose.full.yml up -d --no-build --no-deps --force-recreate frontend
   ```

Không build lại Backend, không xóa PostgreSQL, không tải lại PyTorch.

## Hạn chế quan trọng

- Khi người dùng chọn 5 và ngân hàng đang có 1, giao diện có thể cần thêm 4 lượt tạo MCQ thành công; mỗi lượt có thể mất khoảng một phút hoặc lâu hơn và **có thể phát sinh chi phí Gemini**.
- Các yêu cầu có thể bị HTTP 409/500 hoặc Quality Gate không chấp nhận. Khi đó không thể bảo đảm tự động đủ 5 câu. Hệ thống sẽ hiển thị số câu thực có; không sinh câu giả.
- Lỗi nguồn hiện còn được báo `invalid_evidence_schema`, `unknown_evidence_id` ở AI Core phải được sửa riêng tại mô-đun Evidence/Extraction. Bản này KHÔNG bỏ các quy tắc bảo đảm tính chính xác.
- Đây là cải tiến Frontend dựa trên API hiện có. Muốn tạo hàng loạt nhanh và ít request hơn, cần thiết kế endpoint batch + job queue và mở rộng hợp đồng AI Core để sinh nhiều MCQ được kiểm định độc lập trong một tác vụ.

## Đã kiểm tra

- Kiểm tra cú pháp TypeScript TSX bằng TypeScript `transpileModule`: không có diagnostics.
- `node --test frontend/tests/contracts.test.mjs`: 12/12 đạt trên bản mã nguồn zip dùng làm nền.
- Chưa chạy được integration real-Gemini/PostgreSQL/Docker trên máy Windows của bạn, vì vậy không khẳng định đã xác nhận 5/5 câu ở môi trường thật.

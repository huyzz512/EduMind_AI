# EDUMIND AI — BƯỚC 10: DASHBOARD HỌC TẬP (PHẠM QUỐC ĐẠI)

Bản cập nhật chỉ chứa **file mới/sửa trên dự án đã hoàn thành Bước 9**. Đây là phần frontend, REST API và thống kê thuộc Đại; không viết lại công thức BKT của Huy.

## I. Đầu ra

- API JWT `GET /api/v1/dashboard/me/overview?recent_limit=12` trả dữ liệu riêng của người đăng nhập.
- Trang Next.js `/dashboard` hiển thị thẻ thống kê, biểu đồ điểm Quiz theo thời gian, phân bổ mastery BKT, các khái niệm cần ôn tập, lịch sử Quiz mới nhất.
- Chưa có lịch sử Quiz: phần trăm trả về `null`, giao diện hiển thị **Chưa có dữ liệu**, không đánh đồng với 0%.
- **Không tạo bảng/migration**: chỉ đọc `documents`, `quiz_sessions`, `learner_mastery` do Bước 3–9 đã tạo.
- **Không cài thư viện đồ thị**: vẽ line chart bằng SVG và thanh tỷ lệ bằng Tailwind, tránh lỗi cài npm như trước.

## II. Cập nhật project

Thư mục gốc dự kiến: `E:\java1\EduMind_AI-main`.

1. Giải nén ZIP Bước 10 vào thư mục bất kỳ, ví dụ `E:\Downloads\Buoc10`.
2. Sao chép **chỉ** thư mục `backend/` và `frontend/` trong ZIP vào thư mục gốc dự án, *hợp nhất thư mục*.
3. Nếu các file `router.py`, `config.py`, `api.ts`, `types.ts`, `site-shell.tsx`, `contracts.test.mjs` của bạn đã tự thay đổi, **sao lưu và dùng VS Code Compare trước khi ghi đè**.
4. Giữ nguyên `ai_core/`, `.git/`, `backend/.env`, `backend/alembic.ini`, `frontend/.env.local`, `database/`, `infra/`, `backend/uploads/` và volume PostgreSQL.
5. Mật khẩu DB bạn đang sử dụng **vẫn nằm trong `backend/.env`**; không đưa nó vào Frontend hoặc file Git.

File mới:

| File | Mục đích |
|---|---|
| `backend/app/schemas/dashboard.py` | Pydantic schema an toàn cho thống kê cá nhân |
| `backend/app/services/dashboard.py` | Truy vấn/tổng hợp chỉ đọc từ Quiz, Document, LearnerMastery |
| `backend/app/api/v1/endpoints/dashboard.py` | API `/dashboard/me/overview`, dùng JWT |
| `backend/tests/test_dashboard.py` | Kiểm thử 6 tình huống bằng SQLite memory |
| `frontend/app/dashboard/page.tsx` | Giao diện Dashboard, SVG chart và mức BKT |

File cập nhật:

| File | Thay đổi |
|---|---|
| `backend/app/api/v1/router.py` | Đăng ký router Dashboard |
| `backend/app/core/config.py` | Phiên bản API 0.8.0 |
| `frontend/lib/types.ts` | Types Dashboard |
| `frontend/lib/api.ts` | Hàm gọi `studentDashboard` có JWT |
| `frontend/components/site-shell.tsx` | Tab Dashboard khi đã đăng nhập |
| `frontend/tests/contracts.test.mjs` | Kiểm tra API và UI wiring |

## III. Lệnh chạy trên VS Code Windows

**Terminal 1 – PostgreSQL** (ở thư mục gốc):

```bat
cd /d E:\java1\EduMind_AI-main
docker compose -f infra\docker\compose.db.yml up -d
docker compose -f infra\docker\compose.db.yml ps
```

Nếu PostgreSQL trước đó đã `healthy`, không cần tạo lại volume hay xóa database.

**Không cần chạy migration 0006**. Nên kiểm tra migration cuối Bước 9 đang tồn tại:

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini current
```

Nếu kết quả là `0005_quiz_bkt (head)`, database đã ở phiên bản đủ cho Bước 10. Nếu không, kiểm tra migration cũ trước khi thực hiện `upgrade head`; không tự `downgrade` database đang có dữ liệu.

**Terminal 2 – FastAPI**:

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 3 – Next.js**:

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd run dev
```

Mở `http://127.0.0.1:3000/dashboard` sau khi **đăng nhập**. Do JWT lưu trong React RAM, nếu bấm F5 thì cần đăng nhập lại như Bước 6.

## IV. Kiểm tra Swagger

1. Mở `http://127.0.0.1:8000/docs`.
2. Nhấn **Authorize**, đăng nhập bằng email/password của **tài khoản EduMind AI**, **không** dùng tài khoản PostgreSQL.
3. Mở `GET /api/v1/dashboard/me/overview`.
4. Nhấn Try it out. Có thể để `recent_limit=12` (giới hạn 1–30).
5. Nhấn Execute; `200` sẽ trả JSON có các trường `summary`, `score_trend`, `mastery_distribution`, `focus_concepts`, `recent_quizzes`, `bkt_parameter_versions`.

Không dùng thông tin học viên khác hoặc user ID trong URL: Server lấy `user.id` từ JWT.

Ví dụ dữ liệu minh họa (KHÔNG phải kết quả chạy thật của bạn):

```json
{
  "summary": {
    "total_documents": 2,
    "processed_documents": 2,
    "completed_quizzes": 2,
    "total_questions_answered": 7,
    "correct_answers": 5,
    "accuracy_percent": 71.43,
    "average_quiz_score_percent": 65.0,
    "latest_quiz_score_percent": 80.0
  }
}
```

Đây chỉ là phần `summary` để minh họa; phản hồi đầy đủ có thêm các trường đã liệt kê ở trên.

## V. GIẢI THÍCH CODE QUAN TRỌNG

### 1. Chỉ lấy dữ liệu thuộc tài khoản đăng nhập

`backend/app/api/v1/endpoints/dashboard.py`:

```python
user: Annotated[User, Depends(get_current_user)]
return get_student_dashboard(db, user_id=user.id, recent_limit=recent_limit)
```

- `get_current_user` xác minh JWT rồi lấy tài khoản còn hoạt động.
- `user.id` lấy từ token hợp lệ, **không** lấy từ query người dùng tự nhập.
- Trong service, SQL có cả `QuizSession.owner_id == user_id` **và** `Document.owner_id == user_id` để tránh đọc chéo tài liệu.

### 2. Hai loại phần trăm khác nhau

Trong `backend/app/services/dashboard.py`:

```python
accuracy = round(100.0 * total_correct / total_answered, 2) if total_answered else None
average = round(100.0 * average_ratio, 2) if average_ratio is not None else None
```

- **Tỷ lệ đúng** = tổng số câu đúng / tổng số câu đã trả lời (mỗi câu có trọng số như nhau).
- **Điểm trung bình bài Quiz** = trung bình cộng điểm % của những Quiz đã nộp (mỗi bài có trọng số như nhau).
- Ví dụ: Quiz 1 đúng 1/2 = 50%; Quiz 2 đúng 4/5 = 80%. Điểm TB bài = 65%; tỷ lệ đúng chung = 5/7 ≈ 71,43%.
- Nếu chưa có Quiz hoàn thành: 2 giá trị là `null` thay vì 0.

### 3. Không tự chế ngưỡng BKT

```python
from edumind_ai_core.bkt.engine import classify_mastery
counts[classify_mastery(state.mastery)] += 1
```

Ngưỡng yếu/trung bình/khá được **AI Core của Huy** định nghĩa. Đại dùng lại hàm này, tránh tạo một bộ ngưỡng khác trên giao diện. Tham số BKT của Bước 9 hiện chỉ là **giả định chưa được fit**.

### 4. Vẽ biểu đồ không cần thêm npm package

`frontend/app/dashboard/page.tsx` dùng SVG `<polyline>` với các điểm có X theo thứ tự nộp Quiz, Y từ điểm phần trăm 0–100. Không cần thêm Recharts, Chart.js hay thay đổi package.json.

### 5. Dashboard không lưu dữ liệu thống kê riêng

Mọi thao tác tại API Dashboard là SELECT. Không ghi thêm điểm, không cập nhật mastery, không tạo bảng mới. Số liệu đổi sau khi Quiz được nộp ở Bước 9 và người dùng nhấn **Làm mới**.

## VI. KIỂM THỬ AN TOÀN

Tại thư mục gốc:

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Ở môi trường tạo bộ code: **55 passed** (49 test cũ + 6 test Dashboard) trên **SQLite in-memory**, không dùng PostgreSQL thật.

Các test Dashboard kiểm tra: không đăng nhập bị 401; tổng hợp đúng các tỷ lệ; ngăn dữ liệu tài khoản khác; giới hạn tham số; chỉ đọc không ghi dữ liệu; trường hợp tài khoản mới chưa có Quiz.

Kiểm tra Frontend:

```bat
cd frontend
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
```

Ở môi trường tạo bộ code: **9/9 contract tests passed**, TypeScript/TSX đã qua kiểm tra cú pháp (transpile). **Chưa chạy `next build` hoàn chỉnh** do không có bộ dependencies npm cài tại đây; hãy xác nhận `lint:types` và `build` trên máy của bạn. Nếu xuất hiện `Module not found: '@xyflow/react/dist/style.css'`, quay lại bước cài `@xyflow/react@^12` bạn đã làm trước đó.

## VII. HẠN CHẾ / NGHIỆM THU

- Chỉ hiển thị điểm của Quiz đã `submitted`. Quiz đang làm chưa tính điểm.
- Biểu đồ dùng tối đa 12 Quiz mặc định; có thể thay `recent_limit` 1–30 qua Swagger.
- Thống kê tính tại thời điểm gọi API. Dashboard chưa có cập nhật realtime/websocket.
- Chỉ báo cáo số liệu thật sau khi bạn chạy trên PostgreSQL của mình.
- Không tạo kết luận chắc chắn về năng lực học tập từ BKT; mastery dựa trên tham số giả định.
- Chưa đưa lên internet; trước production cần hoàn thiện hardening, audit dependencies, CSP và monitoring.

**Bước 11 theo lộ trình:** logging, kiểm thử hệ thống, phân quyền, bảo mật, xử lý lỗi và hoàn thiện trải nghiệm trước deployment.

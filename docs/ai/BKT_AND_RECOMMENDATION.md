# BKT và đề xuất ôn tập độc lập

Engine nằm ở `edumind_ai_core/bkt/engine.py`; các model tại
`contracts/learning.py`, selection tại `recommendation/service.py`.

Với prior `p`, slip `s`, guess `g`, transition `t`, Bayes cho câu đúng là
`p(1-s)/[p(1-s)+(1-p)g]`; câu sai là `ps/[ps+(1-p)(1-g)]`. Sau observation,
`next = posterior+(1-posterior)t`. Prediction trước observation là
`p(1-s)+(1-p)g`. Hàm từ chối bool/string/NaN/Infinity và xác suất ngoài [0,1].
Observation có likelihood bằng 0 gây `ImpossibleObservationError`.

Defaults L0=.4, T=.1, S=.1, G=.25, thresholds .5/.8 được công bố là **giả định
cấu hình**, không phải tham số đã fit hoặc threshold đã calibrated. Mô phỏng
giữ isolation theo learner/concept, reject observation ID trùng, thời gian đảo
thứ tự và recorded prior không khớp history. Không kết luận learner tiến bộ
ngoài đời từ mô phỏng này.

MVP chỉ cập nhật concept chính khi một câu liên quan nhiều concept. Producer
Quiz Engine của Đại phải cấp primary concept đã được nhóm thống nhất.
`BKTService.update(BKTObservation)` trả `BKTMasteryResult`; Đại quản lý lưu
answer/mastery atomically, uniqueness/idempotency và authorization.

Recommendation chỉ sử dụng câu có `validation_status=accepted`. Dùng Hamilton
largest remainder để làm tròn tỷ lệ mặc định 60/30/10; hòa remainder ưu tiên
weak rồi medium rồi strong. Pool được sắp ID trước shuffle với seed, do đó
đảo thứ tự input vẫn tái lập được. Thiếu pool sẽ lấy câu còn lại theo weak →
medium → strong; báo actual counts/distribution và lý do fallback. Mỗi câu
được tính theo concept chính một lần; không trộn mastery của concept phụ.
Không chọn được câu thì actual distribution là null.

Input: `RecommendationRequest`, approved pool `RecommendationQuestion[]`,
mapping mastery theo concept. Output: `RecommendationResult` có IDs unique,
target/actual counts, seed, policy/threshold version. Module không tạo quiz
session, chấm câu trả lời hoặc ghi database.

Tests kiểm tra bằng reference fractions, chuỗi đúng/sai/xen kẽ, biên 0/1,
zero likelihood, cold start, learner isolation, multi-concept policy,
Hamilton rounding, eligibility, seed và shortage fallback. Đây là verification
thuật toán; **NOT YET EXPERIMENTALLY VALIDATED** trên người học thật.

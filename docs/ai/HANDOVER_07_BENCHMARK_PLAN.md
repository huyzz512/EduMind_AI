# Kế hoạch dữ liệu người gán nhãn cho bàn giao 07

Ngày 11/12/2026. **Chưa thu thập corpus, chưa gán nhãn, chưa chạy model thật.**
Đây là kế hoạch nghiên cứu; không phải kết quả benchmark hay hiệu chỉnh threshold.
Áp dụng cùng [Evaluation protocol](EVALUATION_PROTOCOL.md) và
[Benchmark guide](BENCHMARK_GUIDE.md).

## Corpus pilot đề xuất

Mục tiêu ban đầu: 30 PDF có quyền sử dụng rõ ràng trong 3 nhóm: sinh học,
mạng máy tính và vật lý/công thức. Con số này là quy mô pilot dự kiến, chưa phải
cỡ mẫu đủ chứng minh cải thiện học tập. Không lấy PDF riêng tư để chia sẻ fixture.

- 90 trang được chép gold: phân tầng text layer tốt, dấu Việt/NFD, lỗi font,
  scan, bảng/nhiều cột và công thức. Mỗi nhóm cần ghi số mẫu thực tế, có thể overlap.
- 120 MCQ, tối đa 360 hint theo mức và rationale cho toàn bộ distractor; lưu cả
  abstention, generation failure và bị gate từ chối. Ít nhất 1/4 ca kiểm tra
  homonym/alias mơ hồ, nguồn thiếu/stale, quote lặp/cross-page, formula, injection.
- Hai người gán nhãn độc lập, một người phân xử bất đồng. Ghi annotator pseudonym,
  thời điểm, nguồn/quyền, rubric và prediction hash. Model output hoặc verified
  admin note chỉ tạo ứng viên annotation, không trở thành gold tự động.
- Split theo document/hash và nhóm near-duplicate đã review: 60% development,
  20% validation, 20% held-out test. Không đưa trang cùng PDF hoặc biến thể của
  cùng câu vào hai split. Trước khi freeze cần kiểm tra số lượng từng tầng.

## Nhãn và provenance

Mỗi record giữ `document_id`, PDF SHA-256, page/quote/offset, chunk version/ID/hash,
preparation key, concept registry version, artifact/item ID, prediction SHA-256,
prompt/model/evaluator/rubric versions và split. Các nhãn mới về hint, distractor
và sense cần schema annotation riêng được duyệt; không nhét field lạ vào
`GoldRecord`/`HumanEvaluationRecord` đang chạy.

Rubric cần gán riêng:

1. Text: gold transcription, normalization rule có version; formula giữ cấu
   trúc, số mũ, chỉ số, dấu và đơn vị. Người chấm không xem score của model.
2. Hint: grounding, hữu ích về sư phạm, mức độ dẫn dắt, có chỉ đáp án/loại trừ
   tới còn một option không; chấm cả chuỗi hint để phát hiện rò rỉ tích lũy.
3. Distractor: option có hợp lý không, có đúng duy nhất một key không, lý do sai
   có được nguồn chứng minh không. Không xem “khác đáp án” là evidence cho rationale.
4. Concept: sense identity và alias; cùng tên khác nghĩa, nhiều concept/câu,
   primary concept của quan sát BKT, ổn định qua preparation mới.
5. Evidence: reference validity và entailment là hai nhãn tách biệt; unknown
   mapping/quote không tìm thấy không được đoán thành exact.

## Metrics và denominator

| Chỉ số | Numerator / denominator | Chưa đủ dữ liệu |
| --- | --- | --- |
| CER | edit distance / tổng ký tự gold theo normalization đã freeze | null nếu không có gold; có thể >1 |
| Formula exact match | số công thức đúng theo canonicalization / số có gold | null; báo riêng trường hợp semantic equivalence chưa chấm |
| OCR calibration | engine probability bins đối chiếu event đúng đã định nghĩa | không tính nếu engine chưa xuất confidence hoặc chưa có gold |
| Hint leakage | số hint/chuỗi bị adjudicate là lộ / số hint/chuỗi được adjudicate | Báo coverage = số đã chấm / toàn bộ ứng viên |
| Hint grounding | supported claims / toàn bộ claims có verdict quyết định | Báo uncertain và chưa chấm riêng, không coi là supported |
| Distractor support | rationale có căn cứ / rationale đã adjudicate | Báo số withheld/null và tổng distractor cần rationale |
| Concept consistency | binding đúng sense / binding adjudicated; số ID đổi qua repeat | Tách label rename, scope change, registry migration |
| Reference validity | reference hợp lệ / toàn bộ reference output | Evidence thiếu tính failure, không loại khỏi mẫu |
| Gate acceptance/rejection | accepted/rejected/needs_review/failed / toàn bộ requests và candidates tương ứng | Không chỉ báo trên accepted subset |
| Latency/usage | physical calls, retries, latency p50/p95, provider token counts | Thiếu usage giữ null; budget UTF-8 không phải billed tokens |

Các khoảng tin cậy cần bootstrap theo document (tránh coi hints của cùng question
là các quan sát độc lập). Báo n và tỷ lệ annotation coverage cạnh mọi metric.
Agreement trước adjudication báo riêng; không suy ra model accuracy từ agreement.

## Thiết kế so sánh và điều kiện release

Giữ cùng corpus/split/query, model/revision, prompt, policy về số candidate và
quality rubric. So sánh context đầy đủ với compact context, ghi nguồn đủ/thiếu,
abstention, physical calls, tokens từ provider và kết quả quality. Không nới gate
để context gọn trông tốt hơn. Hiệu quả chi phí chỉ tính với price table có ngày
hiệu lực; chưa có giá/usage đối chứng thì chi phí tiết kiệm chưa được đo.

Reviewer không biết nhánh baseline/compact. Không gửi gold key vào generation.
Lưu predictions và fingerprint trước human review; không tái dùng nhãn cho output
đã sinh lại. Tách metrics V1 sáu component và V2 bảy component, không gộp DQS.

Hiệu chỉnh chỉ trên development/validation; bản đề xuất threshold mới phải ghi
version, metric theo từng nhóm, regression và rollback. Test split chỉ mở sau
freeze. BKT cần dữ liệu interaction có quyền/ẩn danh và phép đánh giá riêng
(log loss/Brier, temporal/learner split); fixture primary-only không chứng minh
độ hiệu chuẩn mastery hay tác động học tập. Không thay BKT/threshold đang phục vụ
trong đợt bàn giao này.

Huy phụ trách corpus, rubric, evaluator, offline experiment và báo cáo. Đại cung
cấp export có quyền, source/version identity, adapter/staging và product telemetry.
Đợt chạy model trả phí/model download cần quyền và ngân sách của nhóm trước khi chạy.

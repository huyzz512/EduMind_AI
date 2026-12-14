/** Labels for UI only. API keys/IDs are never modified. */
export const QUIZ_STATUS: Record<string, string> = {
  submitted: "Đã nộp bài",
  in_progress: "Đang làm bài",
  draft: "Bản nháp",
  completed: "Đã hoàn thành",
  pending: "Đang chờ",
  accepted: "Đã đạt kiểm tra",
  needs_review: "Cần xem lại",
  rejected: "Chưa đạt kiểm tra",
  failed: "Không thành công",
  ready: "Sẵn sàng",
  running: "Đang xử lý",
  queued: "Đang chờ xử lý",
  uploaded: "Đã tải lên",
  needs_ocr: "Cần nhận dạng chữ",
};

const REASON_LABELS: Record<string, string> = {
  flashcard_answer_repeats_question: "Đáp án thẻ lặp lại câu hỏi hoặc tiêu đề.",
  generation_claim_links_invalid: "Học liệu chưa liên kết đầy đủ với dẫn chứng nguồn",
  ai_contract_validation_failed: "Kết quả AI chưa đúng cấu trúc được kiểm định",
  insufficient_weak_pool: "Chưa đủ câu hỏi cho nhóm kiến thức cần ôn tập",
  insufficient_medium_pool: "Chưa đủ câu hỏi ở mức độ trung bình",
  insufficient_strong_pool: "Chưa đủ câu hỏi ở mức độ nâng cao",
  insufficient_total_eligible_pool: "Ngân hàng chưa có đủ câu hỏi phù hợp",
  insufficient_pool: "Chưa đủ câu hỏi để tạo bài luyện tập theo yêu cầu",
  insufficient_context: "Chưa tìm được đủ nội dung nguồn liên quan",
  insufficient_evidence: "Nội dung chưa có đủ bằng chứng từ tài liệu",
  missing_evidence: "Thiếu tham chiếu tới tài liệu gốc",
  missing_source: "Không tìm thấy nguồn đối chiếu",
  low_grounding: "Nội dung chưa bám sát tài liệu nguồn",
  low_dqs: "Nội dung chưa đáp ứng kiểm tra chất lượng",
  schema_invalid: "Dữ liệu chưa đúng định dạng",
  invalid_schema: "Dữ liệu chưa đúng định dạng",
  duplicate: "Nội dung bị trùng lặp",
  duplicate_candidate: "Nội dung bị trùng lặp",
  components_not_evaluated: "Chưa tính được điểm chất lượng vì thiếu một hoặc nhiều kết quả đánh giá",
  mindmap_no_sourced_relations: "Chưa tìm được quan hệ trực tiếp giữa các khái niệm có trích dẫn từ PDF",
  knowledge_unit_needs_review: "Kiến thức gốc chưa được xác thực đầy đủ",
  semantic_duplicate_requires_review: "Nội dung có thể trùng học liệu đã tạo, cần đánh giá thêm",
  grounding_below_configured_threshold: "Một số khẳng định chưa được nguồn PDF chứng minh đủ mức yêu cầu",
  dqs_below_configured_threshold: "Điểm chất lượng học liệu chưa đạt ngưỡng sử dụng",
  unsupported_answer_claim: "Câu trả lời có khẳng định chưa được PDF hỗ trợ",
  unknown_evidence_id: "Học liệu tham chiếu bằng chứng không tồn tại trong phần nguồn được chọn",
  unknown_knowledge_unit: "Học liệu tham chiếu đơn vị kiến thức không tồn tại trong phần nguồn được chọn",
  mindmap_node_concept_mismatch: "Một nút sơ đồ không tương ứng chính xác với khái niệm đã kiểm định",
  mindmap_node_evidence_mismatch: "Một nút sơ đồ chưa gắn đúng bằng chứng từ PDF",
  mindmap_edge_relation_not_grounded: "Quan hệ nối giữa hai khái niệm không có phát biểu nguồn trực tiếp",
  candidate_knowledge_concept_mismatch: "Khái niệm sử dụng chưa khớp kiến thức đã kiểm định",
  candidate_knowledge_lineage_mismatch: "Nguồn gốc kiến thức và học liệu không khớp",
  invalid_candidate_schema: "Dữ liệu học liệu AI tạo chưa đúng cấu trúc bắt buộc",
  confirmed_duplicate_mcq: "Câu trắc nghiệm trùng với câu đã được chấp nhận",
  insufficient_evidence_abstention: "Chưa có đủ bằng chứng trong PDF để trả lời câu hỏi này",
  semantic_review_failed: "Dịch vụ đối chiếu chất lượng chưa hoàn tất kiểm tra",
  semantic_review_unavailable: "Chưa có kết quả đối chiếu chất lượng độc lập",
  quality_gate_not_configured: "Bộ kiểm định chất lượng chưa được cấu hình đầy đủ",
  claim_unsupported: "Có thông tin chưa được bằng chứng trong PDF hỗ trợ",
  claim_uncertain: "Bằng chứng chưa đủ rõ để xác nhận nội dung",
  grounding_below_threshold: "Mức độ bám sát nguồn chưa đạt yêu cầu",
  correctness_below_threshold: "Độ đúng của nội dung chưa đạt yêu cầu",
  dqs_below_threshold: "Điểm chất lượng tổng hợp chưa đạt yêu cầu",
  duplicate_mcq: "Có câu hỏi trùng lặp",
  duplicate_flashcard: "Có thẻ ghi nhớ trùng lặp",
  mcq_answer_leakage: "Cấu trúc câu hỏi làm lộ đáp án",
  mcq_pedagogical_structure: "Cấu trúc câu hỏi chưa đạt yêu cầu học tập",
  flashcard_pedagogical_structure: "Cấu trúc thẻ ghi nhớ chưa phù hợp",
  quality_review_required: "Có nội dung cần được kiểm tra thêm trước khi công bố",
};

export function quizStatusLabel(value: string | undefined | null): string {
  if (!value) return "Chưa xác định";
  return QUIZ_STATUS[value] ?? "Đang cập nhật";
}

/** Never expose opaque internal validation codes to learners. */
export function reasonLabel(code: string): string {
  const text = code.trim();
  if (!text) return "Cần kiểm tra lại nội dung";
  if (REASON_LABELS[text]) return REASON_LABELS[text];
  // Some API reports contain full Vietnamese phrases instead of codes.
  if (/[À-ỹ]/u.test(text) && !/^[a-z_\d.-]+$/i.test(text)) return text;
  return "Nội dung cần được kiểm tra thêm trước khi sử dụng";
}

export function reasonsForUser(codes: string[]): string[] {
  // Quality Gate attaches these notices to *every* candidate, accepted or not.
  // They are engineering metadata, not the explanation for a review decision.
  const nonBlockingNotices = new Set(["acceptance_thresholds_not_calibrated", "answer_content_grounding_rubric"]);
  return [...new Set(codes.filter(code => !nonBlockingNotices.has(code)).map(reasonLabel).filter(Boolean))];
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "Chưa có thời gian";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Chưa có thời gian";
  return new Intl.DateTimeFormat("vi-VN", {
    hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric",
  }).format(date);
}

export function masteryLevelLabel(category: string | undefined): string {
  switch (category) {
    case "weak": return "Cần ôn thêm";
    case "medium": return "Đang tiến bộ";
    case "strong": return "Đã nắm khá vững";
    default: return "Đang theo dõi";
  }
}

/** Fallback number is presentation order, not a fabricated concept title. */
export function readableConceptLabel(id: string, index: number, names: Record<string, string> = {}): string {
  const label = names[id]?.trim();
  return label || `Khái niệm ${index + 1}`;
}

export function formatPercent(fraction: number): string {
  return `${(Math.max(0, Math.min(1, fraction)) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`;
}

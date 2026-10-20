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
  return [...new Set(codes.map(reasonLabel).filter(Boolean))];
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

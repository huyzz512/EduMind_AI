/** Translate stable backend error codes without revealing upstream responses. */
export function aiServiceErrorMessage(detail: unknown): string | null {
  if (typeof detail !== "string") return null;
  const code = /AI processing failed: ([a-z0-9_]+)/.exec(detail)?.[1];
  const messages: Record<string, string> = {
    provider_authentication: "OpenAI từ chối xác thực. Cần kiểm tra khóa truy cập AI của hệ thống.",
    provider_permission_denied: "Tài khoản AI chưa được cấp quyền truy cập dịch vụ hoặc model này.",
    provider_model_not_found: "Model OpenAI đã cấu hình không khả dụng cho tài khoản này.",
    provider_rate_limited: "OpenAI đang giới hạn tốc độ lượt gọi hoặc token. Hãy chờ rồi thử lại, hoặc kiểm tra rate limit của organization/project.",
    provider_insufficient_quota: "Organization/project OpenAI đã hết credit hoặc chạm giới hạn sử dụng/chi tiêu. Hãy kiểm tra Billing và Limits của đúng project chứa API key.",
    provider_billing: "Tài khoản dịch vụ AI cần được kiểm tra hạn mức hoặc thanh toán.",
    provider_timeout: "OpenAI phản hồi quá chậm. Vui lòng thử lại sau.",
    provider_network_error: "Backend chưa kết nối được tới OpenAI. Vui lòng kiểm tra kết nối rồi thử lại.",
    provider_unavailable: "OpenAI đang tạm thời không khả dụng. Vui lòng thử lại sau.",
    provider_bad_request: "OpenAI không chấp nhận cấu hình yêu cầu hiện tại. Cần kiểm tra model và tham số AI.",
    provider_incomplete: "OpenAI trả kết quả chưa hoàn chỉnh. Vui lòng thử lại.",
  };
  if (code && messages[code]) return messages[code];
  if (/BGE-M3 model is not available|Local BGE model path and pinned revision required/.test(detail)) {
    return "Mô hình embedding BGE-M3 chưa sẵn sàng. Cần kiểm tra mô hình trên hệ thống.";
  }
  if (detail.includes("OpenAI API key is not configured")) return "Hệ thống chưa được cấu hình khóa truy cập OpenAI.";
  if (detail.includes("LLM disabled: configure LLM_MODE")) return "Chức năng AI chưa được bật trên hệ thống.";
  if (detail.includes("Embedding disabled: configure EMBEDDING_MODE")) return "Chức năng lập chỉ mục AI chưa được bật trên hệ thống.";
  if (detail.includes("Unable to persist learning artifact")) return "Không lưu được học liệu vào cơ sở dữ liệu. Vui lòng thử lại sau.";
  return null;
}

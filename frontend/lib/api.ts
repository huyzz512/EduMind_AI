import type { DocumentMindmapOverview, AdminReviewContext, ContentReviewRecord } from "@/lib/types";
import type {
  DocumentChunk, DocumentItem, DocumentPage,
  ProcessingJob, TokenResponse, UploadResponse, User, RetrievalSearchResponse, IndexResponse, LearningArtifact, ArtifactType, QuizSession, QuizResult, QuizHistory, MasteryRecord, QuizRecommendation, StudentDashboard, CitedAnswer, V2PipelineStatus, V2Job, V2Preparation, V2GenerationKind, V2ArtifactResponse, V2QuizResult,
} from "@/lib/types";
import { aiServiceErrorMessage, aiServiceErrorCode } from "@/lib/ai-errors";
import { withRequestDeadline } from "@/lib/api-transport";
import type { AIUsageReport } from "@/lib/types";
import type { ArtifactSources, ReviewTarget } from "@/lib/types";
import type { DocumentQualityReport, ContentReviewTarget, ContentReviewHistory, ContentReviewReason } from "@/lib/types";
import type { CommunitySummary, CommunityDetail, CommunityOptions, CommunityGrade } from "@/lib/types";

export type QuizFilter = { conceptId?: string; topic?: string };

// HttpOnly cookie authentication. This marker is NOT a secret or a JWT.
export const SESSION_AUTH_MARKER = "@browser-session";
// NEXT_PUBLIC_* are public; never put DB passwords, JWT signing keys or OpenAI secrets here.
const BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1"
).replace(/\/$/, "");

export type ValidationIssue = { field: string; type: string };

/** FastAPI intentionally omits submitted values but returns safe field paths and error types. */
function readValidationIssues(payload: unknown): ValidationIssue[] {
  if (!payload || typeof payload !== "object" || !("errors" in payload)) return [];
  const errors = (payload as { errors?: unknown }).errors;
  if (!Array.isArray(errors)) return [];
  return errors.slice(0, 8).flatMap((item): ValidationIssue[] => {
    if (!item || typeof item !== "object" || !("loc" in item) || !("type" in item)) return [];
    const { loc, type } = item as { loc: unknown; type: unknown };
    if (!Array.isArray(loc) || typeof type !== "string") return [];
    const field = loc.map(String).slice(0, 5).join(".");
    return field ? [{ field, type }] : [];
  });
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly requestId?: string,
    public readonly validationIssues: ValidationIssue[] = [],
    public readonly code?: string,
  ) {
    // Step 11: show a server-generated trace ID without exposing internal errors.
    super(requestId ? `${message} (Mã yêu cầu: ${requestId})` : message);
    this.name = "ApiError";
  }
}


function describeError(
  detail: unknown,
  status?: number,
  validationIssues: ValidationIssue[] = [],
): string {
  const serviceMessage = aiServiceErrorMessage(detail);
  if (serviceMessage) return serviceMessage;
  // The 422 payload includes safe schema paths. Explain them instead of the
  // unhelpful English string "Invalid request data". Never echo submitted data.
  if (status === 422) {
    if (validationIssues.length) {
      const detailText = validationIssues.slice(0, 3).map(({ field, type }) => {
        const name = field.replace(/^body\./, "");
        const reason = type === "extra_forbidden" ? "Backend chưa hỗ trợ"
          : type === "missing" ? "bắt buộc"
          : type === "string_too_long" ? "quá dài"
          : type === "string_too_short" ? "quá ngắn"
          : type === "greater_than" || type === "greater_than_equal" ? "quá nhỏ"
          : type === "less_than" || type === "less_than_equal" ? "quá lớn"
          : `không hợp lệ (${type})`;
        return `${name}: ${reason}`;
      }).join("; ");
      return `Dữ liệu gửi đến Backend chưa phù hợp: ${detailText}.`;
    }
    if (typeof detail === "string" && detail !== "Invalid request data") {
      // AI Core's safe error code (e.g. AI processing failed: ...) is not a
      // Pydantic request-body validation failure; preserve it for diagnosis.
      return detail;
    }
    return "Dữ liệu gửi đến Backend không hợp lệ. Kiểm tra yêu cầu và phiên bản API.";
  }

  if (status === 500) {
    return "Máy chủ gặp lỗi khi xử lý yêu cầu. Hãy thử lại hoặc kiểm tra nhật ký hệ thống.";
  }

  const httpMessages: Record<string, string> = {
    "Authentication required": "Bạn cần đăng nhập để tiếp tục.",
    "Invalid or expired access token": "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.",
    "Invalid request origin": "Phiên truy cập không hợp lệ. Hãy mở lại ứng dụng và đăng nhập.",
    "Too many authentication requests. Try again later.": "Bạn đã thử đăng nhập quá nhiều lần. Hãy chờ một lúc rồi thử lại.",
    "V2 job limit reached; try again later": "Đã đạt giới hạn công việc AI. Hãy chờ công việc hiện tại hoàn tất rồi thử lại.",
    "Job not eligible for retry": "Công việc này không còn lượt thử lại. Hãy làm mới trạng thái.",
    "Idempotency key conflict": "Yêu cầu đang trùng với một công việc có thông số khác. Hãy làm mới trạng thái trước khi gửi lại.",
    "Quiz already submitted": "Bài trắc nghiệm đã được nộp. Hãy xem kết quả hoặc bắt đầu bài mới.",
    "Database is unavailable": "Cơ sở dữ liệu tạm thời chưa sẵn sàng. Hãy thử lại sau.",
    "V2 job preview is not enabled": "AI Pipeline v2 chưa được bật trên hệ thống.",
    "V2 generation preview is disabled": "Tính năng tạo học liệu V2 chưa được bật trên hệ thống.",
    "V2 preparation preview is disabled": "Tính năng trích xuất tri thức V2 chưa được bật trên hệ thống.",
    "Document must be processed before v2 preflight": "Hãy chờ PDF được xử lý xong trước khi kiểm tra V2.",
    "Document must be processed": "Hãy chờ PDF được xử lý xong trước khi tiếp tục.",
    "Document not found": "Không tìm thấy tài liệu hoặc bạn không còn quyền truy cập.",
    "Job not found": "Không tìm thấy công việc hoặc bạn không còn quyền truy cập.",
    "Learning source not found": "Dẫn chứng của học liệu này chưa khả dụng hoặc học liệu không còn được chấp nhận. Hãy làm mới trạng thái.",
  };
  if (typeof detail === "string" && httpMessages[detail]) return httpMessages[detail];
  if (status === 502 || status === 504) return "Kết nối tới máy chủ bị gián đoạn. Hãy làm mới trạng thái trước khi gửi lại yêu cầu.";

  if (typeof detail === "string") {
    if (
      detail.includes(
        "No validated knowledge extracted"
      )
    ) {
      return "AI chưa đối chiếu được kiến thức với bằng chứng trong PDF. Hãy kiểm tra nguồn và Quality Gate; không nhất thiết do chủ đề.";
    }

    if (
      detail.includes("No indexed RAG context")
    ) {
      return "Tài liệu chưa được lập chỉ mục AI. Hãy lập chỉ mục PDF trước khi tạo học liệu.";
    }

    return detail;
  }

  if (status === 503) {
    return "Dịch vụ AI hiện chưa sẵn sàng.";
  }

  if (status === 422) {
    return "Dữ liệu yêu cầu không hợp lệ. Hãy kiểm tra chủ đề và câu hỏi.";
  }

  return "Yêu cầu không thành công.";
}


type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  token?: string;
  body?: BodyInit;
  headers?: Record<string, string>;
  signal?: AbortSignal;
};

function retrievalLimits() {
  const saving = typeof document !== "undefined" && document.documentElement.dataset.lowBandwidth === "true";
  return saving ? { top_k: 3, token_budget: 768 } : { top_k: 5, token_budget: 1024 };
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.token && options.token !== SESSION_AUTH_MARKER) headers.set("Authorization", `Bearer ${options.token}`);

  let response: Response;
  let payload: unknown;
  try {
    const result = await withRequestDeadline(async signal => {
      const response = await fetch(`${BASE_URL}${path}`, {
        method: options.method ?? "GET",
        headers,
        body: options.body,
        cache: "no-store",
        credentials: "include",
        signal,
      });
      const payload: unknown = await response.json().catch(error => {
        if (signal.aborted) throw error;
        return null;
      });
      return { response, payload };
    }, options.signal, options.method === "POST" ? 180_000 : 30_000);
    response = result.response;
    payload = result.payload;
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    if (error instanceof Error && error.name === "TimeoutError") throw new ApiError(0, error.message);
    throw new ApiError(0, "Chưa kết nối được máy chủ. Hãy kiểm tra kết nối và nhấn Làm mới để thử lại.");
  }

  if (!response.ok) {
    const detail = payload && typeof payload === "object" && "detail" in payload
      ? payload.detail : undefined;
    // CORS expose_headers in FastAPI makes X-Request-ID readable by browser JS.
    const requestId = response.headers.get("X-Request-ID") ?? undefined;
    const validationIssues = response.status === 422 ? readValidationIssues(payload) : [];
    throw new ApiError(response.status, describeError(detail, response.status, validationIssues), requestId, validationIssues, aiServiceErrorCode(detail) ?? undefined);
  }
  return payload as T;
}

export const api = {
  documentQuality(token: string, documentId: string, signal?: AbortSignal): Promise<DocumentQualityReport> {
    return request(`/documents/${encodeURIComponent(documentId)}/quality`, { token, signal });
  },
  contentReviews(token: string, documentId: string, target: ContentReviewTarget, signal?: AbortSignal): Promise<ContentReviewHistory> {
    const query = new URLSearchParams({ target_type: target.type, target_id: target.id });
    return request(`/learning/documents/${encodeURIComponent(documentId)}/reviews?${query}`, { token, signal });
  },
  reportContent(token: string, documentId: string, data: {target_type: ContentReviewTarget["type"];target_id:string;
    expected_revision:string;client_request_id:string;reason:ContentReviewReason;suggestion:string}, signal?: AbortSignal): Promise<ContentReviewHistory> {
    return request(`/learning/documents/${encodeURIComponent(documentId)}/reviews`, {
      token, method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(data), signal,
    });
  },
  // FastAPI OAuth2PasswordRequestForm can FORM fields 'username' (email) and 'password'.
  login(email: string, password: string): Promise<TokenResponse> {
    const form = new URLSearchParams({ username: email, password });
    return request<TokenResponse>("/auth/login", {
      method: "POST", body: form,
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
  },

  // Unlike the Swagger Bearer endpoint, browser login returns profile only.
  sessionLogin(email: string, password: string): Promise<User> {
    return request<User>("/auth/session-login", {
      method: "POST", body: new URLSearchParams({ username: email, password }),
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
  },

  async sessionLogout(): Promise<void> {
    await request<void>("/auth/session-logout", { method: "POST" });
  },

  register(data: { email: string; full_name: string; password: string }): Promise<User> {
    return request<User>("/auth/register", {
      method: "POST", body: JSON.stringify(data),
      headers: { "Content-Type": "application/json" },
    });
  },

  me(token: string): Promise<User> {
    return request<User>("/auth/me", { token });
  },

  listDocuments(token: string, signal?: AbortSignal): Promise<DocumentItem[]> {
    return request<DocumentItem[]>("/documents", { token, signal });
  },

  /** Secure download: a bearer token is required, then use a temporary object URL in the browser. */
  async getPdfBlob(token: string, documentId: string, signal?: AbortSignal): Promise<Blob> {
    try {
      return await withRequestDeadline(async requestSignal => {
        const response = await fetch(`${BASE_URL}/documents/${encodeURIComponent(documentId)}/file`, {
          headers: { ...(token === SESSION_AUTH_MARKER ? {} : { Authorization: `Bearer ${token}` }), Accept: "application/pdf" },
          credentials: "include", cache: "no-store", signal: requestSignal,
        });
        if (!response.ok) throw new ApiError(response.status, response.status === 404
          ? "Không tìm thấy file PDF gốc." : "Không thể mở PDF. Vui lòng thử lại.",
          response.headers.get("X-Request-ID") ?? undefined);
        return response.blob();
      }, signal, 30_000);
    } catch (error) {
      if (error instanceof ApiError || error instanceof Error && error.name === "AbortError") throw error;
      throw new ApiError(0, error instanceof Error && error.name === "TimeoutError" ? error.message : "Không kết nối được máy chủ để tải PDF. Hãy thử lại.");
    }
  },

  getDocument(token: string, id: string, signal?: AbortSignal): Promise<DocumentItem> {
    return request<DocumentItem>(`/documents/${encodeURIComponent(id)}`, { token, signal });
  },

  uploadPdf(token: string, file: File): Promise<UploadResponse> {
    const form = new FormData();
    form.append("file", file); // DUNG ten 'file' cua FastAPI UploadFile.
    // KHONG dat Content-Type cho FormData: trinh duyet tu them multipart boundary.
    return request<UploadResponse>("/documents/upload", {
      method: "POST", token, body: form,
    });
  },

  getJob(token: string, docId: string, jobId: string, signal?: AbortSignal): Promise<ProcessingJob> {
    return request<ProcessingJob>(
      `/documents/${encodeURIComponent(docId)}/jobs/${encodeURIComponent(jobId)}`,
      { token, signal },
    );
  },

  getPages(token: string, docId: string, signal?: AbortSignal): Promise<DocumentPage[]> {
    return request<DocumentPage[]>(
      `/documents/${encodeURIComponent(docId)}/pages`, { token, signal },
    );
  },

  // Step 7: JWT protected index and source-only RAG context.
  indexDocument(token: string, docId: string, signal?: AbortSignal): Promise<IndexResponse> {
    return request<IndexResponse>(`/retrieval/documents/${encodeURIComponent(docId)}/index`, {
      method: "POST", token, signal,
    });
  },

  searchChunks(token: string, docId: string, query: string, signal?: AbortSignal): Promise<RetrievalSearchResponse> {
    return api.indexDocument(token, docId, signal).then(() => request<RetrievalSearchResponse>("/retrieval/search", {
      method: "POST", token, signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, document_ids: [docId], ...retrievalLimits() }),
    }));
  },

  /** OpenAI answers only when user explicitly agrees to external processing. */
  answerQuestion(token: string, docId: string, query: string, signal?: AbortSignal, responseStyle: "answer" | "explain" | "example" | "socratic" = "answer"): Promise<CitedAnswer> {
    return api.indexDocument(token, docId, signal).then(() => request<CitedAnswer>("/retrieval/answer", {
      method: "POST", token, signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query, document_ids: [docId], ...retrievalLimits(),
        allow_external_processing: true, response_style: responseStyle,
      }),
    }));
  },

  // Step 8: only the backend/Quality Gate decides accepted vs needs_review.
  listLearning(token: string, docId: string, signal?: AbortSignal): Promise<LearningArtifact[]> {
    return request<LearningArtifact[]>(
      `/learning/documents/${encodeURIComponent(docId)}/artifacts`, { token, signal },
    );
  },

  artifactSources(token: string, docId: string, artifactId: string, signal?: AbortSignal): Promise<ArtifactSources> {
    return request<ArtifactSources>(`/learning/documents/${encodeURIComponent(docId)}/artifacts/${encodeURIComponent(artifactId)}/sources`, { token, signal });
  },

  reviewTargets(token: string, signal?: AbortSignal): Promise<ReviewTarget[]> {
    return request<ReviewTarget[]>("/quiz/me/review-targets", { token, signal });
  },

  async generateLearning(token: string, docId: string, kind: ArtifactType, query: string, topic: string, consent: boolean, variationIndex = 0): Promise<LearningArtifact> {
    // Learning generation requires indexed RAG context. Prepare it here so
    // users can generate from the learning screen without visiting search first.
    await api.indexDocument(token, docId);
    // Keep the larger PDF retrieval window used by the summary/mindmap screens.
    const topK = kind === "mindmap" ? 8 : kind === "summary" ? 7 : 5;
    const tokenBudget = kind === "mindmap" ? 2600 : kind === "summary" ? 2100 : 1024;
    const path = `/learning/documents/${encodeURIComponent(docId)}/generate`;
    const base = { artifact_type: kind, query, topic, top_k: topK, token_budget: tokenBudget, allow_external_processing: consent };
    // API v3 uses extra="forbid" and does not support variation_index; v4 does.
    // Sending variation_index: 0 to every request triggers 422 on older Backend images.
    const body = { ...base, ...(variationIndex > 0 ? { variation_index: variationIndex } : {}) };
    const send = (payload: typeof body | typeof base) => request<LearningArtifact>(path, {
      method: "POST", token,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    try {
      return await send(body);
    } catch (error) {
      // Retry ONLY when Pydantic explicitly rejected the optional unknown field.
      // Such a request is rejected before any AI call: no duplicate OpenAI charge.
      if (variationIndex > 0 && error instanceof ApiError && error.status === 422
        && error.validationIssues.some(issue => issue.field === "body.variation_index" && issue.type === "extra_forbidden")) {
        return send(base);
      }
      throw error; // Do NOT disguise genuine validation/Quality Gate errors.
    }
  },


  // AI Core v2 preview: authenticated, owner-scoped; the v1 screens remain untouched.
  v2DocumentStatus(token: string, docId: string, signal?: AbortSignal): Promise<V2PipelineStatus> {
    return request<V2PipelineStatus>(`/pipeline-v2/documents/${encodeURIComponent(docId)}/status`, { token, signal });
  },
  v2Jobs(token: string, docId: string, signal?: AbortSignal): Promise<V2Job[]> {
    return request<V2Job[]>(`/pipeline-v2/documents/${encodeURIComponent(docId)}/jobs`, { token, signal });
  },
  v2Preparations(token: string, docId: string, signal?: AbortSignal): Promise<V2Preparation[]> {
    return request<V2Preparation[]>(`/pipeline-v2/documents/${encodeURIComponent(docId)}/preparations`, { token, signal });
  },
  v2SubmitJob(token: string, docId: string, kind: "document_preflight" | "knowledge_prepare" | "learning_generate",
    consent: boolean, idempotencyKey: string, generationKind?: V2GenerationKind, count = 1, question?: string): Promise<V2Job> {
    return request<V2Job>(`/pipeline-v2/documents/${encodeURIComponent(docId)}/jobs`, {
      method: "POST", token,
      headers: { "Content-Type": "application/json", "Idempotency-Key": idempotencyKey },
      body: JSON.stringify({ job_type: kind, allow_external_processing: consent,
        ...(kind === "learning_generate" && generationKind === "qa" ? {question} : {}),
        ...(kind === "learning_generate" ? { generation_kind: generationKind, count } : {}) }),
    });
  },
  v2Job(token: string, id: string): Promise<V2Job> {
    return request<V2Job>(`/pipeline-v2/jobs/${encodeURIComponent(id)}`, { token });
  },
  v2Cancel(token: string, id: string): Promise<V2Job> {
    return request<V2Job>(`/pipeline-v2/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST", token });
  },
  v2Retry(token: string, id: string): Promise<V2Job> {
    return request<V2Job>(`/pipeline-v2/jobs/${encodeURIComponent(id)}/retry`, { method: "POST", token });
  },
  v2Artifacts(token: string, id: string, signal?: AbortSignal): Promise<V2ArtifactResponse> {
    return request<V2ArtifactResponse>(`/pipeline-v2/jobs/${encodeURIComponent(id)}/artifacts`, { token, signal });
  },
  v2QuizSubmit(token: string, id: string, answers: { item_id: string; selected_option_id: string }[]): Promise<V2QuizResult> {
    return request<V2QuizResult>(`/pipeline-v2/jobs/${encodeURIComponent(id)}/quiz/submit`, {
      method: "POST", token, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
  },
  v2QuizResult(token: string, id: string): Promise<V2QuizResult> {
    return request<V2QuizResult>(`/pipeline-v2/jobs/${encodeURIComponent(id)}/quiz/result`, { token });
  },

  // Admin overview is role-gated on FastAPI; client visibility is NOT authorization.
  documentMindmapOverview(token:string, documentId:string, signal?:AbortSignal):Promise<DocumentMindmapOverview> {
    return request(`/learning/documents/${encodeURIComponent(documentId)}/mindmap-overview`, {token,signal});
  },
  documentTopics(token:string, documentId:string, signal?:AbortSignal):Promise<{topics:string[]}> {
    return request(`/learning/documents/${encodeURIComponent(documentId)}/topic-suggestions`, {token,signal});
  },
  adminReviews(token:string, signal?:AbortSignal):Promise<ContentReviewRecord[]> {
    return request("/admin/content-reviews", {token,signal});
  },
  adminReviewContext(token:string, id:string, signal?:AbortSignal):Promise<AdminReviewContext> {
    return request(`/admin/content-reviews/${encodeURIComponent(id)}`, {token,signal});
  },
  adminReviewDecision(token:string, id:string, data:{decision:"verified"|"dismissed";note:string;expected_revision:string}, signal?:AbortSignal):Promise<ContentReviewRecord> {
    return request(`/admin/content-reviews/${encodeURIComponent(id)}/decision`, {token,signal,method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  },
  changePassword(token:string, currentPassword:string, newPassword:string, signal?:AbortSignal):Promise<void> {
    return request("/auth/change-password", {token,signal,method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({current_password:currentPassword,new_password:newPassword})});
  },
  adminOverview(token: string): Promise<{ users: number; documents: number }> {
    return request<{ users: number; documents: number }>("/admin/overview", { token });
  },
  adminAiUsage(token: string, days = 7): Promise<AIUsageReport> {
    return request<AIUsageReport>(`/admin/ai-usage?days=${encodeURIComponent(days)}`, { token });
  },

  // Step 10: backend always derives user_id from JWT (never a client-provided id).
  studentDashboard(token: string, signal?: AbortSignal): Promise<StudentDashboard> {
    return request<StudentDashboard>("/dashboard/me/overview", { token, signal });
  },

  // Step 9: no answer keys returned by startQuiz / getQuiz.
  startQuiz(token: string, docId: string, count: number, filter?: QuizFilter): Promise<QuizSession> {
    return request<QuizSession>(`/quiz/documents/${encodeURIComponent(docId)}/sessions`, {
      method: "POST", token, body: JSON.stringify({ requested_count: count, seed: Math.floor(Math.random() * 2147483647), ...(filter?.conceptId ? { concept_id: filter.conceptId } : filter?.topic ? { topic: filter.topic } : {}) }),
      headers: { "Content-Type": "application/json" },
    });
  },
  getQuiz(token: string, id: string): Promise<QuizSession> {
    return request<QuizSession>(`/quiz/sessions/${encodeURIComponent(id)}`, { token });
  },
  getQuizResult(token: string, id: string): Promise<QuizResult> {
    return request<QuizResult>(`/quiz/sessions/${encodeURIComponent(id)}/result`, { token });
  },
  submitQuiz(token: string, id: string, answers: { item_id: string; selected_option_id: string }[]): Promise<QuizResult> {
    return request<QuizResult>(`/quiz/sessions/${encodeURIComponent(id)}/submit`, {
      method: "POST", token, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
  },
  quizHistory(token: string): Promise<QuizHistory[]> {
    return request<QuizHistory[]>("/quiz/me/history", { token });
  },
  myMastery(token: string, signal?: AbortSignal): Promise<MasteryRecord[]> {
    return request<MasteryRecord[]>("/quiz/me/mastery", { token, signal });
  },
  quizRecommendation(token: string, docId: string, count: number, filter?: QuizFilter, signal?: AbortSignal): Promise<QuizRecommendation> {
    return request<QuizRecommendation>(`/quiz/documents/${encodeURIComponent(docId)}/recommendations`, {
      method: "POST", token, signal, body: JSON.stringify({ requested_count: count, seed: Math.floor(Math.random() * 2147483647), ...(filter?.conceptId ? { concept_id: filter.conceptId } : filter?.topic ? { topic: filter.topic } : {}) }),
      headers: { "Content-Type": "application/json" },
    });
  },

  getChunks(token: string, docId: string, signal?: AbortSignal): Promise<DocumentChunk[]> {
    return request<DocumentChunk[]>(
      `/documents/${encodeURIComponent(docId)}/chunks`, { token, signal },
    );
  },
  communityList(token: string, offset = 0, limit = 12, signal?: AbortSignal) {
    return request<{ items: CommunitySummary[]; next_offset: number | null }>(`/community?offset=${offset}&limit=${limit}`, { token, signal });
  },
  communityDetail(token: string, id: string, signal?: AbortSignal) { return request<CommunityDetail>(`/community/${encodeURIComponent(id)}`, { token, signal }); },
  communityOptions(token: string, docId: string, signal?: AbortSignal) { return request<CommunityOptions>(`/documents/${encodeURIComponent(docId)}/community`, { token, signal }); },
  communityPublish(token: string, docId: string, title: string, ids: string[], signal?: AbortSignal) {
    return request<CommunityDetail>(`/documents/${encodeURIComponent(docId)}/community`, { token, signal, method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title, artifact_ids: ids, confirm_rights: true }) });
  },
  communityWithdraw(token: string, id: string, signal?: AbortSignal) { return request<void>(`/community/${encodeURIComponent(id)}`, { token, signal, method: "DELETE" }); },
  communityVote(token: string, id: string, voted: boolean, signal?: AbortSignal) { return request<CommunitySummary>(`/community/${encodeURIComponent(id)}/vote`, { token, signal, method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voted }) }); },
  communityStudy(token: string, id: string, signal?: AbortSignal) { return request<CommunitySummary>(`/community/${encodeURIComponent(id)}/study`, { token, signal, method: "POST" }); },
  communityQuiz(token: string, id: string, answers: { item_id: string; selected_option_id: string }[], signal?: AbortSignal) { return request<CommunityGrade>(`/community/${encodeURIComponent(id)}/quiz`, { token, signal, method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answers }) }); },
};

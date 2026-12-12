import type { ArtifactType, DocumentChunk, LearningArtifact } from "@/lib/types";
import { aiServiceErrorMessage } from "@/lib/ai-errors";

/**
 * Topic candidates are extracted from the user's actual PDF metadata/text.
 * These are suggestions, NOT independently verified AI-generated facts.
 * OpenAI suggestions use the existing cited-answers API, opt-in only.
 */
export function cleanTopic(raw: string): string {
  return raw
    .replace(/\.pdf$/i, "")
    .replace(/[_\u2013\u2014]+/g, " ")
    .replace(/^[\s*#>\-\u2022\d.)]+/u, "")
    .replace(/\s+/g, " ")
    .trim();
}

function isUsefulTopic(value: string): boolean {
  if (/[\uE000-\uF8FF\uFFFD▯□■]/u.test(value)) return false;
  const topic = cleanTopic(value);
  if (/^(?:nguồn|source|tác giả|author|trang|page)\s*[:\d]/iu.test(topic) || /^edumind ai\s*\//iu.test(topic) || /edumind.*(?:kiểm thử|tài liệu|test)/iu.test(topic)) return false;
  if (/^(?:khái niệm (?:nguồn|đích)|quan hệ\s*:)/iu.test(topic)) return false;
  if (topic.split(/\s+/).length>13) return false;
  if (topic.length < 3 || topic.length > 120) return false;
  if (!/[\p{L}]/u.test(topic)) return false;
  if ((topic.match(/\p{L}/gu)?.length ?? 0) < 3) return false;
  if (/^(?:bức ảnh|hình ảnh|slide|slides|image|picture)[.!?:]*$/iu.test(topic)) return false;
  if (/^(?:[A-Za-z]\s*[:=+?]\s*)+$/u.test(topic)) return false;
  if (/^(trang|page|mục lục|table of contents|tài liệu|nội dung|chương|phụ lục|giới thiệu|kết luận)$/iu.test(topic)) return false;
  if (/^https?:\/\//i.test(topic)) return false;
  return true;
}

export function mergeTopicSuggestions(...groups: ReadonlyArray<readonly string[]>): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const group of groups) {
    for (const raw of group) {
      const value = cleanTopic(raw);
      if (!isUsefulTopic(value)) continue;
      const key = value.normalize("NFC").toLocaleLowerCase("vi-VN");
      if (seen.has(key)) continue;
      seen.add(key);
      result.push(value);
      if (result.length >= 12) return result;
    }
  }
  return result;
}

export function buildTopicSuggestions(
  filename: string,
  chunks: readonly DocumentChunk[],
  artifacts: readonly LearningArtifact[] = [],
): string[] {
  const headings = chunks.map(chunk=>chunk.heading??"");
  const definitionSubjects:string[]=[];const sourceLines:string[]=[];
  for(const chunk of chunks.slice(0,80)) {
    for(const raw of chunk.text.split(/\r?\n/)) {
      const line=cleanTopic(raw);
      if(isUsefulTopic(line)&&line.length<=90&&!/[.!?;:]$/.test(line)&&! /\b(?:là|ví dụ|cụ thể)\b/iu.test(line))sourceLines.push(line);
    }
    for(const match of chunk.text.matchAll(/(?:^|[.!?\n])\s*([A-ZÀ-ỸĐ][\wÀ-ỹ -]{2,55}?)\s+(?:là|được định nghĩa là)\b/gu))definitionSubjects.push(match[1]);
  }
  const candidates=mergeTopicSuggestions(definitionSubjects,headings,sourceLines,artifacts.filter(item=>item.status==="accepted").map(item=>item.topic));
  return candidates.length?candidates.slice(0,12):mergeTopicSuggestions([cleanTopic(filename)]).slice(0,12);
}

/**
 * Parse numbered/bullet lines from the existing real OpenAI cited answer.
 * Caller MUST require at least one backend-validated citation before using this.
 */
export function parseAiTopicSuggestions(answer: string): string[] {
  const matches: string[] = [];
  for (const line of answer.split(/\r?\n/)) {
    const text = line.trim()
      .replace(/^\*{0,2}(?:\d{1,2}[.)]|[-*\u2022])\s*/u, "")
      .replace(/^\*{0,2}(?:Chủ đề|Topic)\s*\d*\s*:\s*/iu, "")
      .replace(/\*\*/g, "")
      .replace(/\s*\([^)]*trang\s*\d+[^)]*\)\s*$/iu, "")
      .trim();
    if (!isUsefulTopic(text) || text.length > 100) continue;
    if (/^(không đủ|không tìm|tài liệu không|xin lỗi)/iu.test(text)) continue;
    matches.push(text);
  }
  return mergeTopicSuggestions(matches).slice(0, 8);
}

export function topicQuestion(kind: ArtifactType, topic: string): string {
  const target = cleanTopic(topic);
  switch (kind) {
    case "summary":
      return `Các khái niệm và kiến thức trọng tâm về ${target} được trình bày như thế nào trong PDF?`;
    case "flashcard":
      return `Những định nghĩa, đặc điểm và kiến thức quan trọng về ${target} được nêu trong PDF là gì?`;
    case "mindmap":
      return `Các khái niệm và mối quan hệ giữa chúng về ${target} được giải thích như thế nào trong PDF?`;
    case "mcq":
      return `Những định nghĩa, đặc điểm và mối quan hệ quan trọng về ${target} trong tài liệu là gì?`;
  }
}

export function aiTopicRequest(): string {
  return "Dựa CHỈ vào các đoạn PDF được truy xuất, hãy liệt kê 5 chủ đề kiến thức cụ thể và quan trọng được thực sự đề cập trong tài liệu, thích hợp để tạo tóm tắt, thẻ ghi nhớ, sơ đồ tư duy hoặc trắc nghiệm. Mỗi dòng đúng một chủ đề, đánh số 1. đến 5. Không giải thích, không thêm kiến thức ngoài PDF. Nếu nguồn không đủ, hãy nói rõ không đủ nguồn.";
}

/** Learner-friendly status messages; keep any server request ID for debugging. */
export function learningErrorMessage(error: unknown, fallback = "Không tạo được học liệu."): string {
  if (!error || typeof error !== "object") return fallback;
  const info = error as { status?: number; message?: string; requestId?: string };
  const message = typeof info.message === "string" ? info.message : fallback;
  const suffix = info.requestId ? ` (Mã yêu cầu: ${info.requestId})` : "";
  const serviceMessage = aiServiceErrorMessage(message);
  if (serviceMessage) return `${serviceMessage}${suffix}`;
  if (info.status === 409) {
    if (message.includes("No indexed RAG context")) {
      return `PDF chưa được lập chỉ mục AI. Hãy lập chỉ mục tài liệu trước khi tạo học liệu.${suffix}`;
    }
    if (message.includes("No validated knowledge extracted")) {
      return `AI đã truy xuất PDF nhưng chưa xác thực được kiến thức có bằng chứng. Đây có thể là lỗi đối chiếu nguồn trong AI Core, không đồng nghĩa chủ đề quá chung.${suffix}`;
    }
    return `${message}${info.requestId && !message.includes(info.requestId) ? suffix : ""}`;
  }
  if (info.status === 500) return `Máy chủ gặp lỗi khi xử lý học liệu. Kiểm tra log Backend và Next.js.${suffix}`;
  if (info.status === 503) {
    // ApiError may already contain a translated provider-specific message.
    if (message && message !== fallback && message !== "Dịch vụ AI hiện chưa sẵn sàng.") {
      return `${message}${info.requestId && !message.includes(info.requestId) ? suffix : ""}`;
    }
    return `Dịch vụ AI hiện chưa sẵn sàng. Vui lòng thử lại sau.${suffix}`;
  }
  if (info.status === 422) return `Yêu cầu hoặc dữ liệu AI không hợp lệ. ${message}${info.requestId && !message.includes(info.requestId) ? suffix : ""}`;
  return message;
}

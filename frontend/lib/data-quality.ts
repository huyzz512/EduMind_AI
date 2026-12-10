import type { DataStageState, DocumentQualityReport, PageQuality, V2Job } from "@/lib/types";

export const DATA_STEPS = [
  {id:"read",label:"Đọc PDF (OCR)"}, {id:"clean",label:"Làm sạch văn bản"},
  {id:"chunk",label:"Phân đoạn (Chunking)"}, {id:"embed",label:"Nhúng Vector"},
  {id:"quality",label:"Cổng chất lượng (Quality Gate)"},
] as const;

export function isQualityReport(value: unknown): value is DocumentQualityReport {
  if (!value || typeof value !== "object") return false;
  const report = value as Partial<DocumentQualityReport>;
  return typeof report.document_id === "string" && Array.isArray(report.stages) && Array.isArray(report.pages)
    && typeof report.chunk_count === "number" && !!report.quality;
}

export function pipelineStates(report?: DocumentQualityReport | null, job?: V2Job | null, stage?: string | null) {
  const states: Record<string,DataStageState> = Object.fromEntries(DATA_STEPS.map(step => [step.id,"pending"]));
  for (const step of report?.stages ?? []) if (step.id in states) states[step.id] = step.state;
  const current = stage ?? job?.stage;
  const stageMap: Record<string,string> = {parsing:"read",ocr:"read",cleaning:"clean",text_cleaning:"clean",
    chunking:"chunk",embedding:"embed",indexing:"embed",hybrid_retrieval:"embed",generation_and_quality:"quality"};
  const id = current ? stageMap[current] : undefined;
  if (id && job?.status === "running") states[id] = "running";
  if (id && job?.status === "failed") states[id] = "failed";
  return states;
}

const measured = (value: number | null | undefined): value is number => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
export function pageQualityDisplay(page?: PageQuality) {
  if (!page) return {tone:"unknown",score:null,basis:"Chưa đo"};
  const confidence = measured(page.extraction_confidence) ? page.extraction_confidence : null;
  const score = confidence ?? (measured(page.character_integrity) ? page.character_integrity : null);
  const basis = confidence !== null ? "Độ tin cậy parser" : score !== null ? "Toàn vẹn ký tự" : "Chưa đo";
  if (page.needs_ocr || page.character_count === 0 || page.broken_character_count > 0) return {tone:"danger",score,basis};
  if (score === null) return {tone:"unknown",score,basis};
  const caution = page.warnings.some(code => /formula|ocr_unverified|font/.test(code));
  return {tone:score < .5 ? "danger" : score < .8 || caution ? "warning" : "success",score,basis};
}

export function qualityWarningLabel(code: string): string {
  const labels: Record<string,string> = {needs_ocr:"Trang cần OCR để nhận dạng chữ.", no_extracted_text:"Chưa trích xuất được văn bản.",
    broken_font_characters:"Phát hiện ký tự hộp lỗi, ký tự thay thế hoặc lỗi font.", ocr_unverified:"Kết quả OCR chưa được xác minh.",
    raw_offsets_unknown_after_normalization:"Một số vị trí văn bản sau làm sạch cần đối chiếu nguồn.",
    formula_unverified:"Công thức cần đối chiếu với PDF gốc.", formula_extraction_warning:"Có cảnh báo khi trích xuất công thức."};
  return labels[code] ?? (/formula/.test(code) ? "Có cảnh báo công thức cần đối chiếu PDF." : "Backend ghi nhận cảnh báo cần kiểm tra trên nguồn.");
}

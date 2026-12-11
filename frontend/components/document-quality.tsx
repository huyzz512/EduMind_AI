"use client";

import { useMemo } from "react";
import Link from "next/link";
import { reasonsForUser, formatDateTime } from "@/lib/vi-labels";
import type { DocumentChunk, DocumentItem, DocumentPage, LearningArtifact } from "@/lib/types";
import type { DocumentQualityReport } from "@/lib/types";
import { PageQualityHeatmap } from "@/components/page-quality-heatmap";
import { DataPreparationMetrics, PipelineStepper } from "@/components/pipeline-stepper";

type Props = {
  documentId: string;
  document: DocumentItem | null;
  pages: DocumentPage[];
  chunks: DocumentChunk[];
  artifacts: LearningArtifact[];
  loading: boolean;
  error?: string | null;
  refresh: () => void;
  report?: DocumentQualityReport | null;
};

const kinds: Record<string, string> = {
  summary: "Tóm tắt", flashcard: "Thẻ ghi nhớ", mindmap: "Sơ đồ tư duy", mcq: "Câu hỏi trắc nghiệm",
};

function isMeasured(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function metric(label: string, value: string, detail: string) {
  return <div key={label} className="rounded-xl border border-line bg-surface p-3 dark:border-slate-700 dark:bg-slate-900">
    <p className="text-xs font-medium text-muted dark:text-slate-400">{label}</p>
    <p className="mt-1 text-2xl font-bold text-fg dark:text-white">{value}</p>
    <p className="mt-1 text-xs text-muted dark:text-slate-300">{detail}</p>
  </div>;
}

/** Read-only Data-Centric dashboard. No invented benchmark, quality or approval data. */
export function DocumentQuality({ documentId, document, pages, chunks, artifacts, loading, error, refresh, report }: Props) {
  const stats = useMemo(() => {
    const accepted = artifacts.filter(item => item.status === "accepted").length;
    const review = artifacts.filter(item => item.status === "needs_review").length;
    const rejected = artifacts.filter(item => item.status === "rejected").length;
    const needsOcr = pages.filter(p => p.needs_ocr).map(p => p.page_number);
    const measured = artifacts.filter(item => isMeasured(item.dqs));
    const dqs = measured.length ? measured.reduce((sum, item) => sum + (item.dqs ?? 0), 0) / measured.length : null;
    const headings = [...new Set(chunks.map(chunk => (chunk.heading || "").trim()).filter(Boolean))].slice(0, 20);
    const pageCoverage = new Set(chunks.flatMap(chunk => Array.from({ length: Math.max(0, Math.min(500, chunk.page_to - chunk.page_from + 1)) }, (_, offset) => chunk.page_from + offset))).size;
    return { accepted, review, rejected, needsOcr, dqs, headings, pageCoverage };
  }, [artifacts, chunks, pages]);
  const base = `/documents/${encodeURIComponent(documentId)}`;
  const ratio = artifacts.length ? `${Math.round(stats.accepted * 100 / artifacts.length)}%` : "—";
  return <section className="panel space-y-4" aria-label="Chất lượng dữ liệu tài liệu">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <p className="section-eyebrow">Data-Centric AI</p>
        <h2 className="section-title mt-1">Chất lượng dữ liệu & học liệu</h2>
        <p className="mt-2 text-sm text-muted dark:text-slate-300">Các chỉ số thực tế từ PDF và kết quả Quality Gate đã lưu. Không coi kết quả đang chờ kiểm tra là được duyệt.</p>
      </div>
      <button type="button" onClick={refresh} className="btn-secondary text-sm" disabled={loading}>Làm mới dữ liệu</button>
    </div>
    {error && <p role="alert" className="rounded-xl bg-danger-soft p-3 text-sm text-danger dark:bg-rose-950/40 dark:text-rose-200">{error}</p>}
    {loading && <p role="status" className="text-sm text-muted">Đang đọc báo cáo từ Backend...</p>}
    {report && <><PipelineStepper report={report}/><DataPreparationMetrics report={report}/><PageQualityHeatmap documentId={documentId} report={report}/></>}
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {metric("Đoạn PDF được trích", String(chunks.length), `${stats.pageCoverage} trang có chunk; PDF ${document?.page_count ?? "chưa rõ"} trang`)}
      {metric("Học liệu qua kiểm định", `${stats.accepted}/${artifacts.length}`, `${ratio} trong số các lượt tạo học liệu đã lưu`)}
      {metric("Đang cần xem xét", String(stats.review), `${stats.rejected} học liệu bị từ chối`)}
      {metric("Trang cần OCR", String(stats.needsOcr.length), stats.needsOcr.length ? `Trang ${stats.needsOcr.slice(0, 9).join(", ")}` : "Chưa ghi nhận trang cần OCR")}
    </div>
    <div className="grid gap-3 lg:grid-cols-2">
      <div className="rounded-xl border border-line bg-surface p-3.5 sm:p-4 dark:border-slate-700 dark:bg-slate-900">
        <h3 className="font-bold text-fg dark:text-white">Tổng quan đánh giá chất lượng</h3>
        <p className="mt-2 text-sm text-fg dark:text-slate-200">DQS trung bình của {artifacts.filter(item => isMeasured(item.dqs)).length} kết quả có điểm: <strong>{stats.dqs === null ? "Chưa tính được" : stats.dqs.toFixed(3)}</strong></p>
        <p className="mt-2 text-xs leading-6 text-muted dark:text-slate-400">DQS không được tự tính từ tỷ lệ chấp nhận. Nếu Quality Gate chưa đánh giá đủ Grounding/Consistency thì DQS phải để trống.</p>
        <p className="mt-3 text-sm text-fg dark:text-slate-300">Benchmark, Noise Rate và tỷ lệ trùng lặp dữ liệu: <strong>chưa có báo cáo chính thức từ Backend</strong>.</p>
      </div>
      <div className="rounded-xl border border-line bg-surface p-3.5 sm:p-4 dark:border-slate-700 dark:bg-slate-900">
        <h3 className="font-bold text-fg dark:text-white">Đề mục PDF đã trích xuất</h3>
        {stats.headings.length ? <ul className="mt-3 space-y-2 text-sm text-fg dark:text-slate-200">{stats.headings.map((name, i) => <li key={`${name}-${i}`} className="rounded-lg bg-surface-2 px-3 py-2 dark:bg-slate-800">{name}</li>)}</ul> : <p className="mt-2 text-sm text-muted">PDF chưa có đề mục được trích xuất rõ ràng.</p>}
        <Link href={`${base}/sources`} className="mt-3 inline-block text-sm font-semibold text-primary hover:underline dark:text-violet-300">Xem từng trang và đoạn nguồn</Link>
      </div>
    </div>
    <div className="space-y-3">
      <h3 className="font-bold text-fg dark:text-white">Lịch sử kiểm định học liệu</h3>
      {artifacts.length === 0 ? <p className="rounded-xl bg-surface-2 p-4 text-sm text-muted dark:bg-slate-800 dark:text-slate-300">Chưa có học liệu được tạo từ tài liệu này.</p> :
      <div className="space-y-3">{artifacts.slice(0, 40).map(item => {
        const issues = reasonsForUser([...item.rejection_reasons, ...item.warnings]);
        const href = item.artifact_type === "flashcard" ? `${base}/flashcards` : item.artifact_type === "summary" ? `${base}/summary` : item.artifact_type === "mindmap" ? `${base}/mindmap` : `${base}/quiz`;
        return <article key={item.id} className="rounded-xl border border-line bg-surface p-3 dark:border-slate-700 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="font-semibold text-fg dark:text-slate-50">{kinds[item.artifact_type] ?? item.artifact_type} · {item.topic}</h4>
            <span className={`rounded-lg px-2 py-1 text-xs font-bold ${item.status === "accepted" ? "bg-success-soft text-success dark:bg-emerald-900/30 dark:text-emerald-300" : "bg-warning-soft text-warning dark:bg-amber-900/30 dark:text-amber-300"}`}>{item.status === "accepted" ? "Đạt kiểm định" : item.status === "rejected" ? "Không đạt" : "Cần kiểm tra"}</span>
          </div>
          <p className="mt-1 text-xs text-muted dark:text-slate-400">{formatDateTime(item.created_at)} · DQS: {isMeasured(item.dqs) ? item.dqs.toFixed(3) : "Chưa đánh giá đủ"}</p>
          {issues.length > 0 && <ul className="mt-2 list-disc pl-5 text-xs leading-6 text-muted dark:text-slate-300">{issues.slice(0, 5).map((reason, i) => <li key={i}>{reason}</li>)}</ul>}
          <Link href={href} className="mt-2 inline-block text-sm font-semibold text-primary hover:underline dark:text-violet-300">Mở chức năng</Link>
        </article>;
      })}</div>}
    </div>
    <p className="rounded-xl border border-warning/40 bg-warning-soft p-3 text-xs leading-6 text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">Có thể gửi góp ý trên Quiz hoặc thẻ ghi nhớ. Ghi chú chỉ được gắn nhãn kiểm chứng sau khi một người duyệt khác đối chiếu dẫn chứng và lưu quyết định; thao tác này không tự thay điểm Quality Gate hay tiến độ BKT.</p>
  </section>;
}

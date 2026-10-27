"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AuthGuard } from "@/components/auth-guard";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";
import { DocumentReader } from "@/components/document-reader";
import { DocumentLearning } from "@/components/document-learning";
import { DocumentQuiz } from "@/components/document-quiz";
import { DocumentQuality } from "@/components/document-quality";
import { StatusBadge } from "@/components/status-badge";
import { UiIcon } from "@/components/ui-icon";
import { ApiError, api } from "@/lib/api";
import type { DocumentChunk, DocumentItem, DocumentPage, ProcessingJob, LearningArtifact } from "@/lib/types";

type Tab = "pages" | "chunks";
export type WorkspaceSection = "reader" | "summary" | "flashcards" | "mindmap" | "quiz" | "sources" | "quality";

const sections = [
  { id:"reader", label:"Đọc PDF & hỏi đáp", icon:"book", summary:"Đọc tài liệu và tìm đoạn nguồn liên quan" },
  { id:"summary", label:"Tóm tắt", icon:"file", summary:"Các nội dung chính của tài liệu" },
  { id:"flashcards", label:"Thẻ ghi nhớ", icon:"bookmark", summary:"Ôn tập bằng thẻ hỏi và đáp" },
  { id:"mindmap", label:"Sơ đồ tư duy", icon:"layers", summary:"Xem cấu trúc kiến thức có nguồn" },
  { id:"quiz", label:"Trắc nghiệm", icon:"graduation", summary:"Làm bài và theo dõi tiến độ" },
  { id:"sources", label:"Nội dung gốc", icon:"list", summary:"Xem các trang và đoạn trích xuất" },
  { id:"quality", label:"Chất lượng dữ liệu", icon:"shield", summary:"Theo dõi OCR, chunk và Quality Gate" },
] as const;
function sectionLink(documentId:string, section:WorkspaceSection) {
  const base = `/documents/${encodeURIComponent(documentId)}`;
  return section === "reader" ? base : `${base}/${section}`;
}

function DetailContent({ documentId, jobId, section }: { documentId: string; jobId: string | null; section: WorkspaceSection }) {
  const { token, signOut } = useAuth();
  const [document, setDocument] = useState<DocumentItem | null>(null);
  const [job, setJob] = useState<ProcessingJob | null>(null);
  const [pages, setPages] = useState<DocumentPage[]>([]);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [qualityArtifacts, setQualityArtifacts] = useState<LearningArtifact[]>([]);
  const [qualityLoading, setQualityLoading] = useState(false);
  const [qualityError, setQualityError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>("pages");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      const info = await api.getDocument(token, documentId);
      setDocument(info);
      const [pageItems, chunkItems] = await Promise.all([
        api.getPages(token, documentId),
        api.getChunks(token, documentId),
      ]);
      setPages(pageItems);
      setChunks(chunkItems);
      if (jobId) setJob(await api.getJob(token, documentId, jobId));
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { signOut(); return; }
      setError(err instanceof Error ? err.message : "Không tải được chi tiết tài liệu.");
    } finally { setLoading(false); }
  }, [token, documentId, jobId, signOut]);

  useEffect(() => { void refresh(); }, [refresh]);

  const refreshQuality = useCallback(async () => {
    if (!token) return;
    setQualityLoading(true);
    try {
      setQualityArtifacts(await api.listLearning(token, documentId));
      setQualityError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) signOut();
      else setQualityError(err instanceof Error ? err.message : "Không tải được báo cáo Quality Gate.");
    } finally { setQualityLoading(false); }
  }, [token, documentId, signOut]);
  useEffect(() => { if (section === "quality") void refreshQuality(); }, [section, refreshQuality]);


  const shouldPoll = jobId !== null && (job === null || ["queued", "running"].includes(job.status));
  useEffect(() => {
    if (!shouldPoll || !token || !jobId) return;
    // Poll 3s/lần chỉ khi job chưa xong; dừng sau completed/failed/needs_ocr.
    const timer = window.setInterval(() => { void refresh(); }, 3000);
    return () => window.clearInterval(timer);
  }, [shouldPoll, token, jobId, refresh]);

  return (
    <div className="space-y-7">
      <Link href="/documents" className="inline-flex items-center gap-2 text-sm font-bold text-violet-700 hover:text-violet-900"><UiIcon name="arrow-left" size={17}/> Trở về thư viện</Link>
      <div className="panel space-y-5">
        {loading && !document ? <p role="status" className="text-sm text-slate-500">Đang tải chi tiết tài liệu...</p> : (
          <>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0"><p className="section-eyebrow mb-2">Đang xem tài liệu</p>
                <h1 className="break-all text-2xl font-bold text-navy sm:text-3xl">{document?.original_filename ?? "Tài liệu"}</h1>
                <p className="mt-2 text-sm text-slate-500">{document?.page_count ?? "Chưa rõ"} trang · {pages.length} trang đã lưu · {chunks.length} đoạn nội dung</p>
              </div>
              <StatusBadge status={job?.status ?? document?.status ?? "unknown"}/>
            </div>
            {job && (
              <div className="rounded-2xl border border-sky-100 bg-sky-50/70 p-4 text-sm text-slate-700">
                <p className="flex items-center gap-2 font-semibold text-sky-800"><UiIcon name="clock" size={17}/> Tiến trình xử lý tài liệu</p>
                <details className="mt-2 text-xs text-slate-500"><summary className="cursor-pointer">Thông tin yêu cầu</summary><span className="break-all font-mono">{job.id}</span></details>
                <p className="mt-2"><strong>Giai đoạn:</strong> {job.stage || "Chưa xác định"}</p>
                {job.error_code && <p className="mt-2 text-rose-700"><strong>Mã lỗi:</strong> {job.error_code}</p>}
                {job.error_message && <p className="mt-1 text-rose-700">{job.error_message}</p>}
                {["queued", "running"].includes(job.status) && <p className="mt-2 text-sky-700">Hệ thống tự kiểm tra trạng thái mỗi 3 giây...</p>}
              </div>
            )}
            {!jobId && ["queued", "uploaded", "running"].includes(document?.status ?? "") && (
              <p className="soft-note">Tài liệu vẫn đang xử lý. Nhấn Làm mới để kiểm tra trạng thái.</p>
            )}
            {job?.status === "needs_ocr" && <p className="soft-note">Một số trang là ảnh và chưa có văn bản để đọc. Những trang đã nhận được văn bản vẫn có thể xem.</p>}
            <button type="button" className="btn-secondary text-sm" onClick={() => { setLoading(true); void refresh(); }}><UiIcon name="refresh" size={16}/> Làm mới</button>
          </>
        )}
      </div>

      <ErrorMessage message={error}/>

      <nav aria-label="Các trang chức năng của tài liệu" className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {sections.map(item => <Link key={item.id} href={sectionLink(documentId,item.id)} aria-current={section===item.id?"page":undefined}
          className={`flex items-center gap-3 rounded-2xl border px-4 py-4 shadow-sm transition hover:border-violet-400 ${section===item.id ? "border-violet-500 bg-violet-50 text-violet-900 ring-2 ring-violet-300/40 dark:border-violet-400 dark:bg-violet-500/20 dark:text-white" : "border-slate-200 bg-white text-slate-700 hover:bg-violet-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800"}`}>
          <span className="icon-tile !h-10 !w-10"><UiIcon name={item.icon} size={19}/></span><span className="min-w-0"><span className="block text-sm font-bold">{item.label}</span><span className={`mt-0.5 block text-xs leading-5 ${section===item.id?"text-violet-700 dark:text-violet-200":"text-slate-500 dark:text-slate-300"}`}>{item.summary}</span></span>
        </Link>)}
      </nav>

      {section === "reader" && <DocumentReader documentId={documentId} pages={pages} pageCount={document?.page_count ?? null}/>}
      {section === "summary" && <DocumentLearning documentId={documentId} hasChunks={chunks.length > 0} fixedKind="summary"/>}
      {section === "flashcards" && <DocumentLearning documentId={documentId} hasChunks={chunks.length > 0} fixedKind="flashcard"/>}
      {section === "mindmap" && <DocumentLearning documentId={documentId} hasChunks={chunks.length > 0} fixedKind="mindmap"/>}
      {section === "quiz" && <DocumentQuiz documentId={documentId} hasChunks={chunks.length > 0}/>}
      {section === "quality" && <DocumentQuality documentId={documentId} document={document} pages={pages} chunks={chunks} artifacts={qualityArtifacts} loading={qualityLoading || loading} error={qualityError || error} refresh={() => { void refresh(); void refreshQuality(); }} />}

      {section === "sources" && (

      <details className="panel group">
        <summary className="cursor-pointer text-base font-semibold text-slate-800 dark:text-white">Xem nội dung đã trích xuất (trang / đoạn)</summary>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-5">
          <div><h2 className="text-xl font-bold text-navy">Nội dung tài liệu</h2><p className="text-sm text-slate-500">Đọc văn bản theo trang hoặc xem những đoạn nội dung đã tách.</p></div>
          <div className="inline-flex rounded-xl bg-slate-100 p-1" role="tablist" aria-label="Kiểu nội dung">
            <button role="tab" aria-selected={activeTab === "pages"} onClick={() => setActiveTab("pages")} className={`rounded-lg px-4 py-2 text-sm font-semibold ${activeTab === "pages" ? "bg-white text-navy shadow-sm" : "text-slate-600"}`}>Trang ({pages.length})</button>
            <button role="tab" aria-selected={activeTab === "chunks"} onClick={() => setActiveTab("chunks")} className={`rounded-lg px-4 py-2 text-sm font-semibold ${activeTab === "chunks" ? "bg-white text-navy shadow-sm" : "text-slate-600"}`}>Đoạn nội dung ({chunks.length})</button>
          </div>
        </div>
        {activeTab === "pages" ? (
          <div className="mt-5 space-y-4" role="tabpanel">
            {pages.length === 0 ? <p className="py-10 text-center text-sm text-slate-500">Chưa có văn bản trang. Nếu job đang xử lý, hãy đợi thêm.</p> : pages.map((page) => (
              <article key={page.page_number} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 sm:p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h3 className="font-bold text-navy">Trang {page.page_number}</h3>{page.needs_ocr && <StatusBadge status="needs_ocr"/>}</div>
                <p className="whitespace-pre-wrap break-words text-sm leading-7 text-slate-800">{page.cleaned_text || page.raw_text || "Trang chưa có văn bản trích xuất."}</p>
                {page.cleaned_text !== null && page.cleaned_text !== page.raw_text && (
                  <details className="mt-4 border-t border-slate-200 pt-3"><summary className="cursor-pointer text-sm font-semibold text-violet-700">Xem nội dung gốc</summary>
                    <p className="mt-3 whitespace-pre-wrap break-words text-xs leading-6 text-slate-600">{page.raw_text}</p></details>
                )}
              </article>
            ))}
          </div>
        ) : (
          <div className="mt-5 space-y-4" role="tabpanel">
            {chunks.length === 0 ? <p className="py-10 text-center text-sm text-slate-500">Chưa có đoạn nội dung. Hãy đợi xử lý xong tài liệu PDF.</p> : chunks.map((chunk) => (
              <article key={chunk.id} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 sm:p-5">
                <div className="mb-3 flex flex-wrap justify-between gap-2"><h3 className="font-bold text-navy">Đoạn {chunk.chunk_index + 1}{chunk.heading ? ` · ${chunk.heading}` : ""}</h3>
                  <span className="rounded-lg bg-violet-50 px-3 py-1 text-xs font-semibold text-violet-800">Trang {chunk.page_from}–{chunk.page_to}</span></div>
                <p className="whitespace-pre-wrap break-words text-sm leading-7 text-slate-800">{chunk.text}</p>
                <details className="mt-4 border-t border-slate-200 pt-3 text-sm"><summary className="cursor-pointer font-semibold text-violet-700">Chi tiết nguồn</summary>
                  <div className="mt-3 space-y-2 text-xs text-slate-600"><p className="break-all"><strong>Chunk ID:</strong> {chunk.id}</p>
                    <p><strong>Số đoạn nguồn:</strong> {chunk.source_block_ids.length}</p>
                    <pre className="overflow-x-auto rounded-xl bg-white p-3 text-xs">{JSON.stringify(chunk.source_spans, null, 2)}</pre>
                  </div>
                </details>
              </article>
            ))}
          </div>
        )}
      </details>
      )}
    </div>
  );
}

export default function DocumentDetail(props: { documentId: string; jobId: string | null; section?: WorkspaceSection }) {
  return <AuthGuard><DetailContent documentId={props.documentId} jobId={props.jobId} section={props.section ?? "reader"}/></AuthGuard>;
}

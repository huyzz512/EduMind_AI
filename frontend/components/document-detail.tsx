"use client";
import { MotionNav } from "@/components/motion-nav";
import { CommunityPublish } from "@/components/community-publish";
import { sourceDisplayText } from "@/lib/text";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AuthGuard } from "@/components/auth-guard";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";
import { DocumentReader } from "@/components/document-reader";
import { DocumentMindmap } from "@/components/document-mindmap-overview";
import { DocumentLearning } from "@/components/document-learning";
import { DocumentFlashcardDeck } from "@/components/document-flashcard-deck";
import { DocumentQuiz } from "@/components/document-quiz";
import { DocumentQuality } from "@/components/document-quality";
import { DocumentV2Lab } from "@/components/document-v2-lab";
import { StatusBadge } from "@/components/status-badge";
import { UiIcon } from "@/components/ui-icon";
import { ApiError, api } from "@/lib/api";
import { aiServiceErrorMessage } from "@/lib/ai-errors";
import { startVisiblePolling } from "@/lib/polling";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { isQualityReport } from "@/lib/data-quality";
import { useStudy } from "@/components/study-provider";
import type { DocumentChunk, DocumentItem, DocumentPage, ProcessingJob, LearningArtifact, DocumentQualityReport } from "@/lib/types";

type Tab = "pages" | "chunks";
export type WorkspaceSection = "reader" | "summary" | "flashcards" | "mindmap" | "quiz" | "sources" | "quality" | "ai-v2";

const sections = [
  { id:"reader", label:"Đọc PDF & hỏi đáp", icon:"book", summary:"Đọc tài liệu và tìm đoạn nguồn liên quan" },
  { id:"summary", label:"Tóm tắt", icon:"file", summary:"Các nội dung chính của tài liệu" },
  { id:"flashcards", label:"Thẻ ghi nhớ", icon:"bookmark", summary:"Ôn tập bằng thẻ hỏi và đáp" },
  { id:"mindmap", label:"Sơ đồ tư duy", icon:"layers", summary:"Xem cấu trúc kiến thức có nguồn" },
  { id:"quiz", label:"Trắc nghiệm", icon:"graduation", summary:"Làm bài và theo dõi tiến độ" },
  { id:"sources", label:"Nội dung gốc", icon:"list", summary:"Xem các trang và đoạn trích xuất" },
  { id:"quality", label:"Chất lượng dữ liệu", icon:"shield", summary:"Theo dõi OCR, chunk và Quality Gate" },
  { id:"ai-v2", label:"AI Pipeline v2", icon:"sparkles", summary:"Xử lý tri thức nâng cao và học liệu kiểm định Quality Gate" },
] as const;
function sectionLink(documentId:string, section:WorkspaceSection) {
  const base = `/documents/${encodeURIComponent(documentId)}`;
  return section === "reader" ? base : `${base}/${section}`;
}

function DetailContent({ documentId, jobId, section }: { documentId: string; jobId: string | null; section: WorkspaceSection }) {
  const { token, signOut } = useAuth();
  const { focusMode, setFocusMode } = useStudy();
  const [document, setDocument] = useState<DocumentItem | null>(null);
  const [job, setJob] = useState<ProcessingJob | null>(null);
  const [pages, setPages] = useState<DocumentPage[]>([]);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [qualityArtifacts, setQualityArtifacts] = useState<LearningArtifact[]>([]);
  const [qualityReport,setQualityReport] = useState<DocumentQualityReport|null>(null);
  const qualityController = useRef<AbortController|null>(null);
  const [qualityLoading, setQualityLoading] = useState(false);
  const [qualityError, setQualityError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>("pages");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const refreshController = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    if (!token) return;
    refreshController.current?.abort();
    const controller = new AbortController();
    refreshController.current = controller;
    try {
      const info = await api.getDocument(token, documentId, controller.signal);
      const [pageItems, chunkItems] = await Promise.all([
        api.getPages(token, documentId, controller.signal),
        api.getChunks(token, documentId, controller.signal),
      ]);
      const latestJob = jobId ? await api.getJob(token, documentId, jobId, controller.signal) : null;
      if (controller.signal.aborted) return;
      setDocument(info);
      setPages(pageItems);
      setChunks(chunkItems);
      setJob(latestJob);
      setError(null);
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && err.status === 401) { signOut(); return; }
      setError(err instanceof Error ? err.message : "Không tải được chi tiết tài liệu.");
    } finally { if (!controller.signal.aborted) setLoading(false); }
  }, [token, documentId, jobId, signOut]);

  useEffect(() => { void refresh(); return () => refreshController.current?.abort(); }, [refresh]);

  const refreshQuality = useCallback(async () => {
    if (!token) return;
    qualityController.current?.abort();
    const controller=new AbortController();qualityController.current=controller;
    setQualityLoading(true);
    try {
      const [artifacts,report]=await Promise.all([api.listLearning(token,documentId,controller.signal),api.documentQuality(token,documentId,controller.signal)]);
      if(controller.signal.aborted)return;
      if(!isQualityReport(report)||report.document_id!==documentId)throw new Error("Báo cáo chất lượng chưa sẵn sàng.");
      setQualityArtifacts(artifacts);setQualityReport(report);
      setQualityError(null);
    } catch (err) {
      if(controller.signal.aborted)return;
      if (err instanceof ApiError && err.status === 401) signOut();
      else setQualityError(err instanceof Error ? err.message : "Không tải được báo cáo Quality Gate.");
    } finally { if(!controller.signal.aborted)setQualityLoading(false); }
  }, [token, documentId, signOut]);
  useEffect(() => { setQualityReport(null); if (section === "quality") void refreshQuality(); return()=>qualityController.current?.abort(); }, [section, refreshQuality]);


  const shouldPoll = jobId !== null && (job === null || ["queued", "running"].includes(job.status))
    || ["uploaded", "queued", "running", "processing"].includes(document?.status ?? "");
  useEffect(() => {
    if (!shouldPoll || !token) return;
    // Poll 3s/lần chỉ khi job chưa xong; dừng sau completed/failed/needs_ocr.
    return startVisiblePolling(refresh, 3000);
  }, [shouldPoll, token, refresh]);

  return (
    <div className="edm-compact-workspace space-y-3">
      <div className="edm-workspace-heading" data-focus={focusMode}>
        <div className="edm-compact-document-bar">
          <Link href="/documents" aria-label="Trở về thư viện" className="edm-workspace-return btn-quiet shrink-0 !px-2 text-xs"><UiIcon name="arrow-left" size={15}/><span className="hidden sm:inline">Thư viện</span></Link>
          <div className="edm-document-overview min-w-0 flex-1"><h1 className="truncate text-sm font-bold" title={document?.original_filename}>{document?.original_filename ?? "Tài liệu"}</h1><p className="text-xs text-muted">{document?.page_count ?? "—"} trang • {chunks.length} đoạn</p></div>
          <div className="edm-document-status"><StatusBadge status={job?.status ?? document?.status ?? "unknown"}/></div>
          <button type="button" className="btn-secondary edm-compact-button edm-document-refresh" disabled={loading} onClick={() => { setLoading(true); void refresh(); }} aria-label="Làm mới tài liệu"><UiIcon name="refresh" size={15}/><span className="hidden sm:inline">Làm mới</span></button>
          <div className="edm-document-actions"><CommunityPublish documentId={documentId}/></div>
          <button type="button" className="btn-secondary edm-compact-button edm-document-focus" aria-pressed={focusMode} onClick={() => setFocusMode(!focusMode)} aria-label="Chế độ tập trung (Focus Mode)" title="Chế độ tập trung"><UiIcon name="focus" size={16}/><span className="sr-only sm:not-sr-only">Chế độ tập trung</span></button>
        </div>
      <MotionNav pillId="doc-tab-pill" aria-label="Các trang chức năng của tài liệu" className="edm-doc-tabs" role="navigation">
        {sections.map(item => <Link key={item.id} href={sectionLink(documentId,item.id)} aria-current={section===item.id?"page":undefined}
          title={item.summary} className={`edm-doc-tab ${section===item.id ? "edm-doc-tab-active" : ""}`}>
          <UiIcon name={item.icon} size={18}/><span className="whitespace-nowrap">{item.label}</span>
        </Link>)}
      </MotionNav>
      </div>
      {loading && !document && <LoadingSkeleton label="Đang tải chi tiết tài liệu..."/>}
            {job && (
              <div className="rounded-xl border border-info/20 bg-info-soft/70 p-4 text-sm text-fg">
                <p className="flex items-center gap-2 font-semibold text-info"><UiIcon name="clock" size={17}/> Tiến trình xử lý tài liệu</p>
                <details className="mt-2 text-xs text-muted"><summary className="cursor-pointer">Thông tin yêu cầu</summary><span className="break-all font-mono">{job.id}</span></details>
                <p className="mt-2"><strong>Giai đoạn:</strong> {job.stage || "Chưa xác định"}</p>
                {job.error_code && <p className="mt-2 text-danger"><strong>Mã lỗi:</strong> {job.error_code}</p>}
                {job.error_message && <p role="alert" className="mt-1 text-danger">{aiServiceErrorMessage(job.error_code ?? job.error_message) ?? "Không thể xử lý PDF. Hãy kiểm tra tệp nguồn và tải lại tài liệu."}</p>}
                {["queued", "running"].includes(job.status) && <p className="mt-2 text-info">Hệ thống tự kiểm tra trạng thái mỗi 3 giây...</p>}
              </div>
            )}
            {!jobId && ["queued", "uploaded", "running"].includes(document?.status ?? "") && (
              <p className="soft-note">Tài liệu vẫn đang xử lý. Nhấn Làm mới để kiểm tra trạng thái.</p>
            )}
            {job?.status === "needs_ocr" && <p className="soft-note">Một số trang là ảnh và chưa có văn bản để đọc. Những trang đã nhận được văn bản vẫn có thể xem.</p>}

      <ErrorMessage message={error}/>

      {section === "reader" && <DocumentReader documentId={documentId} pages={pages} chunks={chunks} pageCount={document?.page_count ?? null}/>}
      {section === "summary" && <DocumentLearning documentId={documentId} hasChunks={chunks.length > 0} fixedKind="summary"/>}
      {section === "flashcards" && <DocumentFlashcardDeck documentId={documentId} hasChunks={chunks.length > 0}/> }
      {section === "mindmap" && <DocumentMindmap documentId={documentId} hasChunks={chunks.length > 0}/>}
      {section === "quiz" && <DocumentQuiz documentId={documentId} hasChunks={chunks.length > 0}/>}
      {section === "ai-v2" && <DocumentV2Lab documentId={documentId}/>}
      {section === "quality" && <DocumentQuality report={qualityReport?.document_id===documentId ? qualityReport : null} documentId={documentId} document={document} pages={pages} chunks={chunks} artifacts={qualityArtifacts} loading={qualityLoading || loading} error={qualityError || error} refresh={() => { void refresh(); void refreshQuality(); }} />}

      {section === "sources" && (

      <details className="panel group">
        <summary className="cursor-pointer text-base font-semibold text-fg dark:text-white">Xem nội dung đã trích xuất (trang / đoạn)</summary>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-5">
          <div><h2 className="text-xl font-bold text-fg">Nội dung tài liệu</h2><p className="text-sm text-muted">Đọc văn bản theo trang hoặc xem những đoạn nội dung đã tách.</p></div>
          <div className="inline-flex rounded-xl bg-surface-2 p-1" role="tablist" aria-label="Kiểu nội dung">
            <button role="tab" aria-selected={activeTab === "pages"} onClick={() => setActiveTab("pages")} className={`rounded-lg px-4 py-2 text-sm font-semibold ${activeTab === "pages" ? "bg-surface text-fg shadow-sm" : "text-muted"}`}>Trang ({pages.length})</button>
            <button role="tab" aria-selected={activeTab === "chunks"} onClick={() => setActiveTab("chunks")} className={`rounded-lg px-4 py-2 text-sm font-semibold ${activeTab === "chunks" ? "bg-surface text-fg shadow-sm" : "text-muted"}`}>Đoạn nội dung ({chunks.length})</button>
          </div>
        </div>
        {activeTab === "pages" ? (
          <div className="mt-5 space-y-4" role="tabpanel">
            {pages.length === 0 ? <p className="py-10 text-center text-sm text-muted">Chưa có văn bản trang. Nếu job đang xử lý, hãy đợi thêm.</p> : pages.map((page) => (
              <article key={page.page_number} className="rounded-xl border border-line bg-surface-2/70 p-4 sm:p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h3 className="font-bold text-fg">Trang {page.page_number}</h3>{page.needs_ocr && <StatusBadge status="needs_ocr"/>}</div>
                <p className="edm-book-text whitespace-pre-wrap break-words text-fg">{page.display_text || sourceDisplayText(page.cleaned_text || page.raw_text || "Trang chưa có văn bản trích xuất.")}</p>
                {page.cleaned_text !== null && page.cleaned_text !== page.raw_text && (
                  <details className="mt-4 border-t border-line pt-3"><summary className="cursor-pointer text-sm font-semibold text-primary">Xem nội dung gốc</summary>
                    <p className="mt-3 whitespace-pre-wrap break-words text-xs leading-6 text-muted">{page.raw_text}</p></details>
                )}
              </article>
            ))}
          </div>
        ) : (
          <div className="mt-5 space-y-4" role="tabpanel">
            {chunks.length === 0 ? <p className="py-10 text-center text-sm text-muted">Chưa có đoạn nội dung. Hãy đợi xử lý xong tài liệu PDF.</p> : chunks.map((chunk) => (
              <article key={chunk.id} className="rounded-xl border border-line bg-surface-2/70 p-4 sm:p-4">
                <div className="mb-3 flex flex-wrap justify-between gap-2"><h3 className="font-bold text-fg">Đoạn {chunk.chunk_index + 1}{chunk.heading ? ` · ${chunk.heading}` : ""}</h3>
                  <span className="rounded-lg bg-primary-soft px-3 py-1 text-xs font-semibold text-primary">Trang {chunk.page_from}–{chunk.page_to}</span></div>
                <p className="edm-book-text whitespace-pre-wrap break-words text-fg">{chunk.display_text || sourceDisplayText(chunk.text)}</p>
                <details className="mt-4 border-t border-line pt-3 text-sm"><summary className="cursor-pointer font-semibold text-primary">Chi tiết nguồn</summary>
                  <div className="mt-3 space-y-2 text-xs text-muted"><p className="break-all"><strong>Chunk ID:</strong> {chunk.id}</p>
                    <p><strong>Số đoạn nguồn:</strong> {chunk.source_block_ids.length}</p>
                    <pre className="overflow-x-auto rounded-xl bg-surface p-3 text-xs">{JSON.stringify(chunk.source_spans, null, 2)}</pre>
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

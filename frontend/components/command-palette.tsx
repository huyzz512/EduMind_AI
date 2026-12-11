"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { useStudy } from "@/components/study-provider";
import { UiIcon } from "@/components/ui-icon";
import { StudyDialog } from "@/components/study-dialog";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { api, ApiError } from "@/lib/api";
import type { DocumentItem, RetrievalSearchResponse } from "@/lib/types";
import { nodeMatchesSearch } from "@/lib/mindmap-display";

export function CommandPalette({ documents, initialMode = "commands" }: { documents: DocumentItem[]; initialMode?: "commands" | "documents" | "qa" }) {
  const { token, signOut } = useAuth();
  const { documentId, setPaletteOpen, openEvidence, focusMode, setFocusMode, preferences } = useStudy();
  const router = useRouter();
  const searchFormId = useId();
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"commands" | "documents" | "qa">(initialMode);
  const [answer, setAnswer] = useState("");
  const [useAI, setUseAI] = useState(false);
  const [result, setResult] = useState<RetrievalSearchResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const close = () => setPaletteOpen(false);
  const navigate = (suffix: string) => { close(); if (documentId) router.push(`/documents/${encodeURIComponent(documentId)}${suffix}`); };
  const commands = [
    { label: "Tạo bài trắc nghiệm", run: () => navigate("/quiz"), needsDocument: true },
    { label: "Mở thẻ ghi nhớ", run: () => navigate("/flashcards"), needsDocument: true },
    { label: "Xem chất lượng dữ liệu", run: () => navigate("/quality"), needsDocument: true },
    { label: focusMode ? "Thoát chế độ tập trung" : "Bật chế độ tập trung", run: () => { close(); setFocusMode(!focusMode); }, needsDocument: true },
    { label: "Đổi giao diện Sáng/Tối", run: () => { close(); window.dispatchEvent(new Event("edumind:toggle-theme")); }, needsDocument: false },
    { label: "Mở thư viện cộng đồng", run: () => { close(); router.push("/documents?library=community"); }, needsDocument: false },
  ].filter(command => nodeMatchesSearch(command.label, query));
  const search = async () => {
    if (!documentId || !token || query.trim().length < 2 || busy) return;
    controller.current?.abort();
    const request = new AbortController(); controller.current = request;
    setBusy(true); setError(""); setResult(null); setAnswer("");
    try {
      if (useAI) {
        const response = await api.answerQuestion(token, documentId, query.trim(), request.signal);
        if (request.signal.aborted) return;
        setAnswer(response.answer);
        setResult({ context: response.context, embedding_mode: response.embedding_mode, generated_answer: null });
      } else {
        const response = await api.searchChunks(token, documentId, query.trim(), request.signal);
        if (!request.signal.aborted) setResult(response);
      }
    } catch (error) {
      if (request.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) signOut();
      else setError(error instanceof Error ? error.message : "Không tìm được nguồn liên quan.");
    } finally { if (!request.signal.aborted) setBusy(false); }
  };
  return <StudyDialog title="Tìm nhanh" variant="palette" onClose={close}>{dismiss => <>
    <form id={searchFormId} className="edm-palette-search edm-field-shell" onSubmit={event => { event.preventDefault(); if (mode === "qa") void search(); else if (mode === "commands") { const command = commands.find(item => !item.needsDocument || documentId); command?.run(); } }}>
      <UiIcon name="search" size={18} className="shrink-0 text-muted"/>
      <label htmlFor="command-query" className="sr-only">Câu hỏi hoặc tên tài liệu</label>
      <input autoFocus id="command-query" className="min-h-10 min-w-0 flex-1 border-0 bg-transparent py-2 text-sm text-fg placeholder:text-muted focus:ring-0" placeholder={mode === "commands" ? "Gõ lệnh: Quiz, thẻ, tập trung…" : mode === "qa" ? "Hỏi về tài liệu hiện tại..." : "Tìm tài liệu để mở..."}
        value={query} maxLength={1000} onChange={event => { controller.current?.abort(); setBusy(false); setError(""); setQuery(event.target.value); setResult(null); setAnswer(""); }}/>
      <button type="button" className="edm-palette-escape" onClick={dismiss} aria-label="Đóng tìm kiếm nhanh">ESC</button>
    </form>
    <div className="flex flex-wrap gap-1 border-b border-line px-3 py-2" role="group" aria-label="Chọn phạm vi tìm nhanh">
      {([{ key: "commands", label: "Lệnh nhanh" }, { key: "documents", label: "Tài liệu" }, { key: "qa", label: "Hỏi tài liệu này" }] as const).map(option => <button key={option.key} type="button"
        className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-50 ${mode === option.key ? "bg-primary-soft text-primary" : "bg-surface-2 text-muted hover:text-fg"}`}
        aria-pressed={mode === option.key} disabled={option.key === "qa" && !documentId}
        onClick={() => { controller.current?.abort(); setBusy(false); setMode(option.key); setQuery(""); setResult(null); setAnswer(""); setError(""); }}>{option.label}</button>)}
    </div>
    <div className="edm-palette-results space-y-2">
      <p className="px-3 py-1 text-xs text-muted">{documentId ? `Trong tài liệu: ${documents.find(doc => doc.id === documentId)?.original_filename ?? "Tài liệu đang học"}` : "Mở một tài liệu để tra cứu kiến thức và hỏi đáp có nguồn."}</p>
      {mode === "commands" && <ul aria-label="Các lệnh nhanh">{commands.map(command => <li key={command.label}>
        <button type="button" className="edm-command-row flex w-full items-center justify-between gap-2 text-left" disabled={command.needsDocument && !documentId} onClick={command.run}>
          <span>{command.label}{command.needsDocument && !documentId ? " · Mở tài liệu trước" : ""}</span><UiIcon name="chevron-right" size={15} className="shrink-0 text-muted"/>
        </button>
      </li>)}{!commands.length && <li className="px-3 py-2 text-sm text-muted">Không tìm thấy lệnh.</li>}</ul>}
      {mode === "qa" ? <div className="flex items-start gap-3 px-3 py-2">
        <label className="flex min-w-0 flex-1 items-start gap-2 text-xs leading-5 text-muted"><input type="checkbox" checked={useAI} disabled={busy} onChange={event => setUseAI(event.target.checked)} className="mt-1"/>
          Tôi đồng ý gửi đoạn nguồn tới AI bên ngoài để tạo câu trả lời (có thể phát sinh phí). Bỏ chọn để chỉ tra cứu đoạn nguồn.
        </label>
        <button type="submit" form={searchFormId} className="btn-primary min-h-10 shrink-0 !px-3 text-xs" disabled={busy || query.trim().length < 2}>Tra cứu</button>
      </div> : mode === "documents" ? <ul>{documents.filter(doc => nodeMatchesSearch(doc.original_filename, query)).slice(0, preferences.lowBandwidth ? 4 : 8).map(doc => <li key={doc.id}>
        <button type="button" className="edm-command-row block w-full truncate text-left" title={doc.original_filename} onClick={() => { close(); router.push(`/documents/${encodeURIComponent(doc.id)}`); }}>{doc.original_filename}</button>
      </li>)}{documents.length === 0 && <li className="px-3 py-2 text-sm text-muted">Chưa có tài liệu. Mở thư viện để tải PDF đầu tiên.</li>}</ul> : null}
      {busy && <LoadingSkeleton label="Đang tra cứu ngữ cảnh tài liệu..."/>}
      {error && <div role="alert" className="rounded-xl bg-danger-soft p-3 text-xs text-danger"><p>{error}</p><button type="button" className="btn-secondary mt-2 text-xs" onClick={() => void search()} disabled={busy}>Thử tra cứu lại</button></div>}
      {answer && <p className="px-3 py-2 text-sm leading-7 whitespace-pre-wrap">{answer}</p>}
      {result && <div className="space-y-2" aria-label="Các đoạn trích dẫn tìm được">
        <p role="status" className="px-3 text-xs text-muted">{result.context.passages.length ? `Tìm thấy ${result.context.passages.length} đoạn nguồn. Bấm để đối chiếu PDF.` : "Chưa có đủ ngữ cảnh. Hãy hỏi cụ thể hơn."}</p>
        {result.embedding_mode === "fixture_test" && <p className="px-3 text-xs text-warning">Kết quả tìm kiếm thử nghiệm; hãy đối chiếu PDF gốc.</p>}
        {result.context.passages.map(hit => <button type="button" key={hit.chunk.chunk_id} className="edm-command-row block w-full space-y-1 text-left"
          onClick={() => { if (documentId) openEvidence({ documentId, source: { page: hit.chunk.page_from, quote: hit.chunk.text, chunkId: hit.chunk.chunk_id } }); }}>
          <span className="block text-xs font-semibold text-primary">Trang {hit.chunk.page_from}{hit.chunk.page_to !== hit.chunk.page_from ? `–${hit.chunk.page_to}` : ""}</span>
          <span className="line-clamp-3 block whitespace-pre-wrap break-words text-sm leading-6">{hit.chunk.text}</span>
        </button>)}
      </div>}
    </div>
  </>}</StudyDialog>;
}

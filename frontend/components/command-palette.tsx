"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { useStudy } from "@/components/study-provider";
import { StudyDialog } from "@/components/study-dialog";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { api, ApiError } from "@/lib/api";
import type { DocumentItem, RetrievalSearchResponse } from "@/lib/types";
import { nodeMatchesSearch } from "@/lib/mindmap-display";

export function CommandPalette({ documents, initialMode = "commands" }: { documents: DocumentItem[]; initialMode?: "commands" | "documents" | "qa" }) {
  const { token, signOut } = useAuth();
  const { documentId, setPaletteOpen, openEvidence, focusMode, setFocusMode, preferences } = useStudy();
  const router = useRouter();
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
  return <StudyDialog title="Tìm nhanh · Ctrl / ⌘ K" onClose={close}>
    <p className="text-sm text-muted">{documentId ? `Trong tài liệu: ${documents.find(doc => doc.id === documentId)?.original_filename ?? "Tài liệu đang học"}` : "Mở một tài liệu để tra cứu kiến thức và hỏi đáp có nguồn."}</p>
    <div className="flex flex-wrap gap-2" role="group" aria-label="Chọn phạm vi tìm nhanh">{([{ key: "commands", label: "Lệnh nhanh" }, { key: "documents", label: "Tài liệu" }, { key: "qa", label: "Hỏi tài liệu này" }] as const).map(option => <button key={option.key} type="button" className="btn-secondary text-xs" aria-pressed={mode === option.key} disabled={option.key === "qa" && !documentId} onClick={() => { controller.current?.abort(); setBusy(false); setMode(option.key); setQuery(""); setResult(null); setAnswer(""); setError(""); }}>{option.label}</button>)}</div>
    <form className="flex gap-2" onSubmit={event => { event.preventDefault(); if (mode === "qa") void search(); else if (mode === "commands") { const command = commands.find(item => !item.needsDocument || documentId); command?.run(); } }}>
      <label htmlFor="command-query" className="sr-only">Câu hỏi hoặc tên tài liệu</label>
      <input autoFocus id="command-query" className="input-field min-w-0 flex-1" placeholder={mode === "commands" ? "Gõ lệnh: Quiz, thẻ, tập trung…" : mode === "qa" ? "Hỏi về tài liệu hiện tại..." : "Tìm tài liệu để mở..."}
        value={query} maxLength={1000} onChange={event => { controller.current?.abort(); setBusy(false); setError(""); setQuery(event.target.value); setResult(null); setAnswer(""); }}/>
      {mode === "qa" && <button type="submit" className="btn-primary" disabled={busy || query.trim().length < 2}>Tra cứu</button>}
    </form>
    {mode === "commands" && <ul className="space-y-2" aria-label="Các lệnh nhanh">{commands.map(command => <li key={command.label}><button type="button" className="subtle-card w-full text-left text-sm" disabled={command.needsDocument && !documentId} onClick={command.run}>{command.label}{command.needsDocument && !documentId ? " · Mở tài liệu trước" : ""}</button></li>)}{!commands.length && <li className="soft-note">Không tìm thấy lệnh.</li>}</ul>}
    {mode === "qa" ? <label className="flex items-start gap-2 text-xs leading-6 text-muted"><input type="checkbox" checked={useAI} disabled={busy} onChange={event => setUseAI(event.target.checked)} className="mt-1.5"/>
      Tôi đồng ý gửi đoạn nguồn tới AI bên ngoài để tạo câu trả lời (có thể phát sinh phí). Bỏ chọn để chỉ tra cứu đoạn nguồn.
    </label> : mode === "documents" ? <ul className="space-y-2">{documents.filter(doc => nodeMatchesSearch(doc.original_filename, query)).slice(0, preferences.lowBandwidth ? 4 : 8).map(doc => <li key={doc.id}>
      <button type="button" className="subtle-card w-full break-words text-left text-sm" onClick={() => { close(); router.push(`/documents/${encodeURIComponent(doc.id)}`); }}>{doc.original_filename}</button>
    </li>)}{documents.length === 0 && <li className="soft-note">Chưa có tài liệu. Mở thư viện để tải PDF đầu tiên.</li>}</ul> : null}
    {busy && <LoadingSkeleton label="Đang tra cứu ngữ cảnh tài liệu..."/>}
    {error && <div role="alert" className="soft-note"><p>{error}</p><button type="button" className="btn-secondary mt-2" onClick={() => void search()} disabled={busy}>Thử tra cứu lại</button></div>}
    {answer && <p className="rounded-xl border border-line bg-surface-2 p-4 text-sm leading-7 whitespace-pre-wrap">{answer}</p>}
    {result && <div className="space-y-3" aria-label="Các đoạn trích dẫn tìm được">
      <p role="status" className="text-xs text-muted">{result.context.passages.length ? `Tìm thấy ${result.context.passages.length} đoạn nguồn. Bấm để đối chiếu PDF.` : "Chưa có đủ ngữ cảnh. Hãy hỏi cụ thể hơn."}</p>
      {result.embedding_mode === "fixture_test" && <p className="text-xs text-warning">Kết quả tìm kiếm thử nghiệm; hãy đối chiếu PDF gốc.</p>}
      {result.context.passages.map(hit => <button type="button" key={hit.chunk.chunk_id} className="subtle-card block w-full space-y-2 text-left"
        onClick={() => { if (documentId) openEvidence({ documentId, source: { page: hit.chunk.page_from, quote: hit.chunk.text, chunkId: hit.chunk.chunk_id } }); }}>
        <span className="block text-xs font-semibold text-primary">Trang {hit.chunk.page_from}{hit.chunk.page_to !== hit.chunk.page_from ? `–${hit.chunk.page_to}` : ""}</span>
        <span className="line-clamp-5 block whitespace-pre-wrap break-words text-sm leading-7">{hit.chunk.text}</span>
      </button>)}
    </div>}
  </StudyDialog>;
}

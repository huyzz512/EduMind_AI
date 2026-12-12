"use client";
import { sourceDisplayText, sourceSegmentDisplayText } from "@/lib/text";

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { LoadingSkeleton, useReducedMotion } from "@/components/motion-primitives";
import { api, ApiError } from "@/lib/api";
import { saveReadingProgress, saveRecentQuestion } from "@/lib/learning-local";
import { readerQuoteRange, readerPageFromSearch, readerPageBlocks, findReaderAnchor, type ReaderTarget } from "@/lib/reader-navigation";
import { useStudy } from "@/components/study-provider";
import { QuickNoteDialog } from "@/components/quick-note-dialog";
import { PersonalNotes } from "@/components/personal-notes";
import { createPortal } from "react-dom";
import { TypingText } from "@/components/typing-text";
import { learningErrorMessage } from "@/lib/topic-suggestions";
import { isTypingTarget } from "@/lib/study-shortcuts";
import type { DocumentChunk, DocumentPage, RetrievalSearchResponse } from "@/lib/types";

type Message = { id: number; role: "user" | "assistant"; text: string; passages?: RetrievalSearchResponse["context"]["passages"]; trial?: boolean };
const suggestions = ["Tóm tắt các ý quan trọng", "Khái niệm chính là gì?", "Cho tôi ví dụ liên quan"];
const minZoom = 70;
const maxZoom = 160;
function highlighted(source: string, query: string) {
  const needle = query.trim().slice(0, 120);
  if (!needle) return source;
  const start = source.toLocaleLowerCase("vi").indexOf(needle.toLocaleLowerCase("vi"));
  if (start < 0) return source;
  return <>{source.slice(0, start)}<mark className="rounded bg-warning-soft px-0.5 text-fg ring-1 ring-warning/50">{source.slice(start, start + needle.length)}</mark>{source.slice(start + needle.length)}</>;
}

export function DocumentReader({ documentId, pages, chunks = [], pageCount, target, compact = false, persistProgress = true }: {
  documentId: string; pages: DocumentPage[]; chunks?: DocumentChunk[]; pageCount: number | null; target?: ReaderTarget; compact?: boolean; persistProgress?: boolean;
}) {
  const { token, user, signOut } = useAuth();
  const { openEvidence, focusMode, setFocusMode, preferences } = useStudy();
  const [responseStyle, setResponseStyle] = useState<"answer" | "explain" | "example" | "socratic">("answer");
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  // Native PDF viewers generally honor FitH (fit page width), but this remains browser-dependent.
  const [fitWidth, setFitWidth] = useState(true);
  const [zoom, setZoom] = useState(100);
  const [showText, setShowText] = useState(Boolean(target?.quote || target?.chunkId));
  const [keyword, setKeyword] = useState("");
  const [question, setQuestion] = useState("");
  const [useRealAi, setUseRealAi] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [failedQuestion, setFailedQuestion] = useState("");
  const [pdfAttempt, setPdfAttempt] = useState(0);
  const reduced = useReducedMotion();
  const [collapsed, setCollapsed] = useState(compact);
  const [selection, setSelection] = useState<{ text: string; page: number; top: number; left: number; above: boolean } | null>(null);
  const [noteDraft, setNoteDraft] = useState<{ text: string; page: number } | null>(null);
  const [noteNotice, setNoteNotice] = useState("");
  const textArticle = useRef<HTMLElement>(null);
  const assistantRequest = useRef<AbortController | null>(null);
  const [split, setSplit] = useState(66);
  const wrapRef = useRef<HTMLDivElement>(null);
  const conversationEnd = useRef<HTMLDivElement>(null);
  const nextId = useRef(0);
  const pageTotal = Math.max(1, pageCount ?? pages.length);
  const active = pages.find(p => p.page_number === page);
  const rawText = active?.raw_text || "";
  const cleanedText = active?.cleaned_text || rawText;
  // Citation coordinates always belong to immutable raw text, never the display-cleaned copy.
  const sourceText = target?.quote ? rawText : cleanedText;
  const needsPdf = !preferences.lowBandwidth || !showText;
  useEffect(() => { if (preferences.lowBandwidth) setShowText(true); }, [preferences.lowBandwidth]);
  const blocks = useMemo(() => active ? readerPageBlocks(active, chunks) : [], [active, chunks]);
  const hasMappedBlocks = blocks.some(block => block.chunkIds.length > 0);
  const citation = target?.page === page && target.quote ? readerQuoteRange(sourceText, target) : null;

  useEffect(() => {
    if (!target) return;
    setPage(Math.max(1, Math.min(pageTotal, Math.round(target.page))));
    if (target.quote || target.chunkId) { setShowText(true); setKeyword(""); }
  }, [target?.page, target?.quote, target?.chunkId, target?.nonce, pageTotal]);
  useEffect(() => {
    if (!target || !showText) return;
    const frame = requestAnimationFrame(() => {
      const element = textArticle.current ? findReaderAnchor(textArticle.current, target) ?? textArticle.current : null;
      element?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
    });
    return () => cancelAnimationFrame(frame);
  }, [target?.quote, target?.chunkId, target?.nonce, target?.page, page, showText, reduced, sourceText, blocks]);
  useEffect(() => {
    setMessages([]); setBusy(false); setError("");
    return () => assistantRequest.current?.abort();
  }, [documentId, token]);
  useEffect(() => {
    if (!showText || compact) { setSelection(null); return; }
    const update = () => {
      const selected = window.getSelection();
      if (!selected || selected.isCollapsed || !selected.rangeCount || !textArticle.current?.contains(selected.anchorNode)
        || !textArticle.current.contains(selected.focusNode) || selected.toString().trim().length <= 15) { setSelection(null); return; }
      const bounds = selected.getRangeAt(0).getBoundingClientRect();
      if (bounds.bottom < 0 || bounds.top > innerHeight) { setSelection(null); return; }
      const above = bounds.top >= 216;
      setSelection({ text: selected.toString().trim().slice(0, 1000), page, above,
        top: above ? bounds.top - 8 : Math.max(8, Math.min(innerHeight - 208, bounds.bottom + 8)), left: Math.max(8, Math.min(innerWidth - 352, bounds.left)) });
    };
    document.addEventListener("selectionchange", update); window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => { document.removeEventListener("selectionchange", update); window.removeEventListener("resize", update); window.removeEventListener("scroll", update, true); };
  }, [showText, compact, page]);

  useEffect(() => {
    if (!token || !needsPdf) return;
    const controller = new AbortController();
    let temporaryUrl: string | null = null;
    setPdfError(null);
    setPdfUrl(null);
    void api.getPdfBlob(token, documentId, controller.signal).then(blob => {
      if (controller.signal.aborted) return;
      temporaryUrl = URL.createObjectURL(blob);
      setPdfUrl(temporaryUrl);
    }).catch(e => { if (!controller.signal.aborted) setPdfError(e instanceof Error ? e.message : "Không mở được PDF gốc."); });
    return () => { controller.abort(); if (temporaryUrl) URL.revokeObjectURL(temporaryUrl); };
  }, [token, documentId, pdfAttempt, needsPdf]);

  useEffect(() => {
    // Restore reading progress from this device, not a fabricated backend percentage.
    if (!user || target || !persistProgress) return;
    try {
      const requested = readerPageFromSearch(window.location.search, pageTotal);
      if (requested !== null) { setPage(requested); return; }
      const rows = JSON.parse(localStorage.getItem(`edumind:reading:v2:${user.id}`) ?? "[]") as {documentId: string; page: number}[];
      const saved = rows.find(row => row.documentId === documentId);
      if (saved?.page && saved.page > 0) setPage(Math.min(pageTotal, saved.page));
    } catch { /* storage may be blocked */ }
  }, [documentId, user, pageTotal, target, persistProgress]);

  useEffect(() => {
    if (persistProgress && user?.id && (pageCount || pages.length) && page <= pageTotal) saveReadingProgress(user.id, documentId, page, pageTotal);
  }, [page, pageTotal, pageCount, pages.length, user?.id, documentId, persistProgress]);
  useEffect(() => { conversationEnd.current?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "nearest" }); }, [messages, busy, reduced]);

  const navigatePage = useCallback((value: number) => { setPage(Math.max(1, Math.min(pageTotal, Math.round(value)))); }, [pageTotal]);
  useEffect(() => {
    if (!focusMode || compact) return;
    const keydown = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || isTypingTarget(event.target)) return;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") { event.preventDefault(); navigatePage(page + (event.key === "ArrowLeft" ? -1 : 1)); }
    };
    window.addEventListener("keydown", keydown); return () => window.removeEventListener("keydown", keydown);
  }, [focusMode, compact, navigatePage, page]);
  function startResize(e: ReactPointerEvent<HTMLDivElement>) {
    if (collapsed || !wrapRef.current || e.pointerType === "touch") return;
    e.preventDefault();
    const el = wrapRef.current;
    const move = (event: PointerEvent) => {
      const box = el.getBoundingClientRect();
      setSplit(Math.max(45, Math.min(78, (event.clientX - box.left) / box.width * 100)));
    };
    const stop = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", stop); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop, { once: true });
  }
  async function ask(event?: FormEvent<HTMLFormElement>, suggestion?: string, sourceOnly = false, style = responseStyle) {
    event?.preventDefault();
    const q = (suggestion ?? question).trim();
    if (!token || !q || busy || pages.length === 0) return;
    assistantRequest.current?.abort();
    const controller = new AbortController(); assistantRequest.current = controller;
    setMessages(old => [...old, { id: ++nextId.current, role: "user", text: q }]);
    setQuestion(""); setBusy(true); setError(""); setFailedQuestion("");
    try {
      if (useRealAi && !sourceOnly) {
        // The backend refuses fixture models and validates all cited chunk IDs.
        const result = await api.answerQuestion(token, documentId, q, controller.signal, style);
        if (controller.signal.aborted) return;
        setMessages(old => [...old, { id: ++nextId.current, role: "assistant",
          text: result.answer, passages: result.context.passages, trial: false }]);
      } else {
        const result = await api.searchChunks(token, documentId, q, controller.signal);
        if (controller.signal.aborted) return;
        const passages = result.context.passages;
        setMessages(old => [...old, { id: ++nextId.current, role: "assistant",
          text: passages.length ? `Tìm thấy ${passages.length} đoạn tài liệu liên quan. Chọn nguồn để đọc ở khung bên trái.` : "Chưa tìm thấy đoạn tài liệu phù hợp. Thử hỏi cụ thể hơn.",
          passages, trial: result.embedding_mode === "fixture_test" }]);
      }
      if (user && !sourceOnly) saveRecentQuestion(user.id, documentId, q);
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && err.status === 401) { signOut(); return; }
      setFailedQuestion(q);
      setError(learningErrorMessage(err, "Không thể tìm kiếm nội dung PDF."));
    } finally { if (!controller.signal.aborted) setBusy(false); }
  }

  return <><section id={compact ? undefined : "pdf-workspace"} className={`edm-reader ${compact ? "edm-reader-compact" : ""} overflow-hidden rounded-[26px] border border-line/80 bg-surface shadow-sm dark:border-slate-800 dark:bg-slate-900`}>
        <div className="edm-reader-toolbar">
          <button title="Trang trước" className="reader-control" disabled={page<=1} onClick={()=>navigatePage(page-1)}><UiIcon name="arrow-left" size={16}/></button>
          <label className="flex items-center gap-2 text-xs text-muted dark:text-slate-300">Trang
            <input aria-label="Số trang" type="number" min={1} max={pageTotal} value={page} onChange={e=>navigatePage(Number(e.target.value))} className="w-14 rounded-lg border border-line bg-surface px-2 py-1.5 text-center text-sm font-semibold dark:border-slate-700 dark:bg-slate-800"/> / {pageTotal}
          </label>
          <button title="Trang sau" className="reader-control" disabled={page>=pageTotal} onClick={()=>navigatePage(page+1)}><UiIcon name="arrow-right" size={16}/></button>
          <span className="mx-1 h-6 w-px bg-line"/>
          <button type="button" className="reader-control" title="Thu nhỏ" aria-label="Thu nhỏ PDF" onClick={()=>{setFitWidth(false);setZoom(v=>Math.max(minZoom,v-10));}} disabled={!fitWidth && zoom===minZoom}>−</button>
          <span className="w-12 text-center text-xs font-semibold tabular-nums">{fitWidth ? "Vừa" : `${zoom}%`}</span>
          <button type="button" className="reader-control" title="Phóng to" aria-label="Phóng to PDF" onClick={()=>{setFitWidth(false);setZoom(v=>Math.min(maxZoom,v+10));}} disabled={!fitWidth && zoom===maxZoom}>+</button>
          <button type="button" className={`min-h-10 rounded-xl border px-3 text-xs font-semibold transition-colors ${fitWidth ? "border-primary/40 bg-primary-soft text-primary" : "border-line bg-surface text-fg hover:border-primary"}`} aria-pressed={fitWidth} title="Tự động căn PDF vừa chiều ngang" onClick={()=>setFitWidth(true)}>Vừa khung</button>
          <button type="button" className="ml-auto rounded-xl border border-primary/30 bg-primary-soft px-3 py-2 text-xs font-semibold text-primary dark:border-violet-500/30 dark:bg-violet-500/10 dark:text-violet-300" onClick={()=>setShowText(v=>!v)}>{showText ? "PDF gốc" : "Đọc văn bản"}</button>
        <div className="edm-reader-search">
          <UiIcon name="search" size={16} className="shrink-0 text-muted"/>
          <input aria-label="Tìm và tô sáng từ khóa trong văn bản trang" className="min-w-0 flex-1 bg-transparent py-1 text-xs outline-none placeholder:text-slate-400" value={keyword} onChange={e=>{setKeyword(e.target.value);if(e.target.value) setShowText(true);}} placeholder="Tìm từ khóa, tô sáng nội dung..."/>
          {keyword && <button className="text-xs text-violet-600 hover:underline" onClick={()=>setKeyword("")}>Xóa</button>}
        </div>
          {!compact && <><button type="button" className="btn-quiet edm-compact-button" aria-pressed={focusMode} onClick={() => setFocusMode(!focusMode)} title="Chế độ tập trung">Focus</button><button type="button" className="btn-secondary edm-compact-button" onClick={() => setCollapsed(v => !v)} aria-expanded={!collapsed}><UiIcon name="layers" size={14}/>{collapsed ? "Mở trợ lý" : "Thu gọn trợ lý"}</button></>}
        </div>
    <div ref={wrapRef} className="reader-workspace flex flex-col lg:flex-row" style={{ "--reader-width": collapsed ? "100%" : `${split}%` } as CSSProperties}>
      <div className="reader-pane min-w-0 bg-surface-2/70 dark:bg-slate-950">
          {!showText&&<p className="rounded-lg bg-surface-2 px-3 py-2 text-xs leading-6 text-muted">Để bôi đen hỏi AI hoặc tô sáng trích dẫn chính xác, chọn <button type="button" className="font-semibold text-primary underline" onClick={()=>setShowText(true)}>Đọc văn bản</button>. PDF gốc được trình duyệt hiển thị.</p>}
        <div className="reader-paper flex min-h-[480px] w-full min-w-0 items-stretch justify-center overflow-auto p-2 sm:p-3 lg:h-[min(82dvh,940px)]">
          {!showText && pdfUrl ? <iframe key={`${page}-${fitWidth ? "fit" : zoom}-${pdfUrl}`} src={`${pdfUrl}#page=${page}&${fitWidth ? "view=FitH" : `zoom=${zoom}`}&toolbar=0`} title="Trình đọc tài liệu PDF" className="edm-pdf-frame block h-[min(78dvh,900px)] min-h-[560px] w-full min-w-0 rounded-xl border border-line bg-white lg:h-full"/> :
            !showText && !pdfError ? <LoadingSkeleton label="Đang tải bản PDF..." className="min-h-60 w-full self-center"/> :
            !showText && pdfError ? <div className="self-center space-y-3 text-center"><p role="alert" className="text-sm text-warning">{pdfError}</p><div className="flex flex-wrap justify-center gap-2"><button type="button" className="btn-secondary text-xs" onClick={()=>setPdfAttempt(v => v + 1)}>Thử tải lại PDF</button><button type="button" className="btn-secondary text-xs" onClick={()=>setShowText(true)}>Đọc văn bản đã trích xuất</button></div></div> :
            <article ref={textArticle} className="mx-auto h-fit w-full max-w-[72ch] rounded-xl border border-line bg-surface p-4 text-fg shadow-sm sm:p-5" style={{fontSize:`${zoom}%`}}>
              <p className="mb-4 border-b border-line pb-3 text-xs font-semibold uppercase tracking-widest text-violet-600 dark:border-slate-700">Trang {page}</p>
              <div className="edm-book-text whitespace-pre-wrap break-words" style={{ fontSize: "inherit" }}>
                {active && (hasMappedBlocks || citation) ? blocks.map(block => {
                  const range = citation && sourceText === rawText ? { start: Math.max(block.start, citation.start), end: Math.min(block.end, citation.end) } : null;
                  const text = range && range.end > range.start ? <>{block.text.slice(0, range.start - block.start)}<mark data-evidence-highlight className="edm-evidence-highlight">{rawText.slice(range.start, range.end)}</mark>{block.text.slice(range.end - block.start)}</> : highlighted(sourceSegmentDisplayText(block.text), keyword);
                  return <span key={`${page}:${target?.nonce ?? 0}:${block.start}`}>{block.chunkIds.reduce<React.ReactNode>((child, id) => <span key={id} data-chunk-id={id} className={!citation && target?.page === page && target.chunkId === id ? "edm-evidence-highlight" : undefined}>{child}</span>, text)}</span>;
                }) : active ? highlighted(active.display_text || sourceDisplayText(active.cleaned_text || active.raw_text || "Trang này chưa có văn bản."), keyword) : "Trang này chưa có văn bản đã trích xuất."}
              </div>
              {target?.quote && !citation && target.page === page && <p className="mt-4 text-xs text-muted">Chưa xác định được vị trí duy nhất của trích dẫn trên bản văn bản trang này. Đối chiếu đoạn nguồn phía trên hoặc PDF gốc.</p>}
              {target?.chunkId && !target.quote && target.page === page && !blocks.some(block => block.chunkIds.includes(target.chunkId!)) && <p className="mt-4 text-xs text-muted">Đoạn nguồn chưa có tọa độ văn bản chính xác trên trang này. Hãy đối chiếu PDF gốc.</p>}
              {keyword && <p className="mt-5 text-xs text-muted">Tô sáng hoạt động trên bản văn bản trích xuất; trình xem PDF gốc do trình duyệt điều khiển.</p>}
            </article>}
        </div>
      </div>
      {!collapsed && <>
        <div role="separator" aria-label="Thay đổi độ rộng hai khung" aria-orientation="vertical" tabIndex={0}
          onPointerDown={startResize} onKeyDown={e=>{if(e.key==="ArrowLeft"){e.preventDefault();setSplit(v=>Math.max(45,v-3));} if(e.key==="ArrowRight"){e.preventDefault();setSplit(v=>Math.min(78,v+3));}}}
          className="reader-separator hidden w-1.5 shrink-0 cursor-col-resize bg-slate-200/75 outline-none transition-colors hover:bg-violet-400 focus-visible:bg-violet-500 lg:block dark:bg-slate-700"/>
        <aside className="assistant-pane flex min-w-0 flex-1 flex-col bg-surface dark:bg-slate-900" aria-label="EduMind Assistant">
          <div className="flex items-center gap-3 border-b border-line px-5 py-4 dark:border-slate-800"><span className="grid h-10 w-10 place-items-center rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-700 text-white"><UiIcon name="sparkles" size={21}/></span><div><p className="text-sm font-bold text-fg dark:text-white">EduMind Assistant</p><p className="flex items-center gap-1.5 text-xs text-muted dark:text-slate-400"><span className={`h-1.5 w-1.5 rounded-full ${busy ? "animate-pulse bg-amber-400" : "bg-emerald-500"}`}/>{busy ? "Đang phân tích tài liệu..." : "Tìm kiến thức kèm nguồn"}</p></div></div>
          <div className="flex-1 space-y-5 overflow-y-auto px-4 py-5 lg:max-h-[550px]">
            {messages.length===0 && <div className="rounded-2xl border border-primary/20 bg-primary-soft/70 p-4 text-sm leading-7 text-fg dark:border-violet-500/20 dark:bg-violet-500/10 dark:text-slate-200"><p className="font-bold text-primary dark:text-violet-300">Bạn muốn tìm hiểu điều gì?</p>Hỏi một câu về tài liệu. Mình sẽ tìm những đoạn liên quan và cho biết chúng nằm ở trang nào.</div>}
            {messages.map(message => <div key={message.id} className={`edm-enter flex ${message.role==="user"?"justify-end":"justify-start"}`}>
              <div className={`max-w-[95%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${message.role==="user"?"rounded-tr-sm bg-violet-600 text-white":"rounded-tl-sm bg-surface-2 text-fg dark:bg-slate-800 dark:text-slate-100"}`}>
                <p className="whitespace-pre-wrap">{message.role === "assistant" ? <TypingText text={message.text}/> : message.text}</p>
                {message.passages?.map(p => <div key={p.chunk.chunk_id} className="mt-3 rounded-xl border border-white/60 bg-surface p-3 text-fg dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
                  <button type="button" onClick={()=>{navigatePage(p.chunk.page_from); openEvidence({documentId, source:{page:p.chunk.page_from,quote:p.chunk.text,chunkId:p.chunk.chunk_id}});}} className="mb-2 inline-flex items-center gap-1.5 rounded-lg bg-primary-soft px-2.5 py-1 text-xs font-semibold text-primary hover:bg-violet-100 dark:bg-violet-500/15 dark:text-violet-300"><UiIcon name="bookmark" size={13}/> Trích từ trang {p.chunk.page_from}{p.chunk.page_to!==p.chunk.page_from?`–${p.chunk.page_to}`:""}</button>
                  <p className="line-clamp-6 whitespace-pre-wrap text-xs leading-6">{p.chunk.text}</p>
                </div>)}
                {message.trial && <p className="mt-3 text-xs opacity-75">Kết quả tìm kiếm thử nghiệm; hãy đối chiếu tài liệu gốc.</p>}
              </div>
            </div>)}
            {busy && <LoadingSkeleton label="Đang tìm các nguồn phù hợp…"/>}
            {error && <div role="alert" className="rounded-xl bg-danger-soft p-3 text-xs text-danger dark:bg-rose-500/10 dark:text-rose-300"><p>{error}</p>{failedQuestion && <button type="button" className="btn-secondary mt-3 text-xs" disabled={busy} onClick={() => setQuestion(failedQuestion)}>Nhập lại câu hỏi để thử lại</button>}</div>}
            <div ref={conversationEnd}/>
          </div>
          <div className="sticky bottom-0 border-t border-line bg-surface/95 p-4 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
            {responseStyle !== "answer" && <p className="mb-2 text-xs text-primary">Cách trả lời: {{ explain: "Giải thích dễ hiểu", example: "Ví dụ trong tài liệu", socratic: "Hỏi gợi mở" }[responseStyle]}. <button type="button" className="underline" onClick={() => setResponseStyle("answer")}>Trở lại hỏi đáp</button></p>}
            <label className="mb-3 flex cursor-pointer items-start gap-2 text-xs leading-5 text-muted dark:text-slate-300">
              <input type="checkbox" checked={useRealAi} onChange={e=>setUseRealAi(e.target.checked)} className="mt-1 accent-violet-600"/>
              <span>Hỏi OpenAI bằng nguồn từ PDF (gửi đoạn trích tới dịch vụ AI bên ngoài; có thể phát sinh chi phí). Chỉ hoạt động khi đã cấu hình model thật.</span>
            </label>
            <div className="mb-3 flex flex-wrap gap-2">{suggestions.map(s=><button key={s} type="button" disabled={busy || !pages.length} onClick={()=>void ask(undefined,s)} className="rounded-full border border-line bg-surface-2 px-3 py-1.5 text-[11px] font-medium text-muted transition hover:border-violet-300 hover:text-violet-700 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">{s}</button>)}</div>
            <form className="edm-field-shell flex items-end gap-2 p-2" onSubmit={e=>void ask(e)}>
              <label htmlFor="assistant-question" className="sr-only">Đặt câu hỏi về tài liệu</label>
              <textarea id="assistant-question" rows={2} maxLength={1000} placeholder="Hỏi về nội dung PDF..." value={question} onChange={e=>setQuestion(e.target.value)} className="min-w-0 flex-1 resize-none bg-transparent px-2 py-1 text-sm text-fg outline-none placeholder:text-slate-400 dark:text-white" onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();void ask();}}}/>
              <button type="submit" className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-violet-600 text-white transition hover:bg-violet-700 disabled:opacity-40" disabled={busy||!question.trim()||!pages.length} aria-label="Gửi câu hỏi"><UiIcon name="arrow-right" size={18}/></button>
            </form>
            <p className="mt-2 text-center text-[11px] leading-5 text-muted">{useRealAi ? "Trả lời bởi OpenAI, luôn kiểm tra lại trích dẫn trong PDF." : "Chế độ tìm nguồn từ PDF; bật OpenAI ở trên để tạo câu trả lời tổng hợp."}</p>
          </div>
        </aside>
      </>}
    </div>
  </section>
    {selection && !noteDraft && createPortal(<div className="edm-floating-actions" style={{ top: selection.top, left: selection.left, translate: selection.above ? "0 -100%" : undefined }} role="toolbar" aria-label="Thao tác với văn bản đã chọn" onPointerDown={event => event.preventDefault()}>
      {([{ style: "explain", label: "Giải thích dễ hiểu" }, { style: "example", label: "Cho ví dụ thực tế" }, { style: "socratic", label: "Hỏi gợi mở (Socratic)" }] as const).map(action => <button key={action.style} type="button" disabled={busy} onClick={() => {
        const text = selection.text; window.getSelection()?.removeAllRanges(); setCollapsed(false); setSelection(null); setResponseStyle(action.style);
        if (useRealAi) void ask(undefined, text, false, action.style);
        else { setQuestion(text); setNoteNotice("Đã đưa đoạn chọn sang trợ lý. Bật đồng ý gửi nguồn tới OpenAI rồi nhấn Gửi để nhận phản hồi AI."); }
      }}>{action.label}</button>)}
      <button type="button" onClick={() => { setNoteDraft({ text: selection.text, page: selection.page }); window.getSelection()?.removeAllRanges(); setSelection(null); }}>Tạo thẻ ghi nhớ</button>
    </div>, document.body)}
    {noteDraft && <QuickNoteDialog documentId={documentId} page={noteDraft.page} text={noteDraft.text} initialKind="flashcard" onClose={() => setNoteDraft(null)} onSaved={() => setNoteNotice("Đã lưu ghi chú / thẻ tự tạo trên thiết bị này.")}/>}
    {noteNotice && <p role="status" className="soft-note mt-3">{noteNotice}</p>}
    {!compact && <div className="mt-4"><PersonalNotes documentId={documentId}/></div>}
  </>;
}

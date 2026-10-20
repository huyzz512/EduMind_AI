"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { api } from "@/lib/api";
import { saveReadingProgress, saveRecentQuestion } from "@/lib/learning-local";
import type { DocumentPage, RetrievalSearchResponse } from "@/lib/types";

type Message = { id: number; role: "user" | "assistant"; text: string; passages?: RetrievalSearchResponse["context"]["passages"]; trial?: boolean };
const suggestions = ["Tóm tắt các ý quan trọng", "Khái niệm chính là gì?", "Cho tôi ví dụ liên quan"];
const minZoom = 70;
const maxZoom = 160;
function highlighted(source: string, query: string) {
  const needle = query.trim().slice(0, 120);
  if (!needle) return source;
  const start = source.toLocaleLowerCase("vi").indexOf(needle.toLocaleLowerCase("vi"));
  if (start < 0) return source;
  return <>{source.slice(0, start)}<mark className="rounded bg-violet-200 px-0.5 text-slate-950 dark:bg-violet-500/50 dark:text-white">{source.slice(start, start + needle.length)}</mark>{source.slice(start + needle.length)}</>;
}

export function DocumentReader({ documentId, pages, pageCount }: { documentId: string; pages: DocumentPage[]; pageCount: number | null }) {
  const { token, user } = useAuth();
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [showText, setShowText] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [question, setQuestion] = useState("");
  const [useRealAi, setUseRealAi] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [collapsed, setCollapsed] = useState(false);
  const [split, setSplit] = useState(60);
  const wrapRef = useRef<HTMLDivElement>(null);
  const conversationEnd = useRef<HTMLDivElement>(null);
  const nextId = useRef(0);
  const pageTotal = Math.max(1, pageCount ?? pages.length);
  const active = pages.find(p => p.page_number === page);

  useEffect(() => {
    if (!token) return;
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
  }, [token, documentId]);

  useEffect(() => {
    // Restore reading progress from this device, not a fabricated backend percentage.
    if (!user) return;
    try {
      const rows = JSON.parse(localStorage.getItem(`edumind:reading:v2:${user.id}`) ?? "[]") as {documentId: string; page: number}[];
      const saved = rows.find(row => row.documentId === documentId);
      if (saved?.page && saved.page > 0) setPage(saved.page);
    } catch { /* storage may be blocked */ }
  }, [documentId, user]);

  useEffect(() => {
    if (user?.id && (pageCount || pages.length) && page <= pageTotal) saveReadingProgress(user.id, documentId, page, pageTotal);
  }, [page, pageTotal, pageCount, pages.length, user?.id, documentId]);
  useEffect(() => { conversationEnd.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [messages, busy]);

  const navigatePage = useCallback((value: number) => { setPage(Math.max(1, Math.min(pageTotal, Math.round(value)))); }, [pageTotal]);
  function startResize(e: ReactPointerEvent<HTMLDivElement>) {
    if (collapsed || !wrapRef.current || e.pointerType === "touch") return;
    e.preventDefault();
    const el = wrapRef.current;
    const move = (event: PointerEvent) => {
      const box = el.getBoundingClientRect();
      setSplit(Math.max(40, Math.min(72, (event.clientX - box.left) / box.width * 100)));
    };
    const stop = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", stop); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop, { once: true });
  }
  async function ask(event?: FormEvent<HTMLFormElement>, suggestion?: string) {
    event?.preventDefault();
    const q = (suggestion ?? question).trim();
    if (!token || !q || busy || pages.length === 0) return;
    setMessages(old => [...old, { id: ++nextId.current, role: "user", text: q }]);
    setQuestion(""); setBusy(true); setError("");
    try {
      // Index on demand; indexDocument handles an existing index without duplicating.
      await api.indexDocument(token, documentId);
      if (useRealAi) {
        // The backend refuses fixture models and validates all cited chunk IDs.
        const result = await api.answerQuestion(token, documentId, q);
        setMessages(old => [...old, { id: ++nextId.current, role: "assistant",
          text: result.answer, passages: result.context.passages, trial: false }]);
      } else {
        const result = await api.searchChunks(token, documentId, q);
        const passages = result.context.passages;
        setMessages(old => [...old, { id: ++nextId.current, role: "assistant",
          text: passages.length ? `Tìm thấy ${passages.length} đoạn tài liệu liên quan. Chọn nguồn để đọc ở khung bên trái.` : "Chưa tìm thấy đoạn tài liệu phù hợp. Thử hỏi cụ thể hơn.",
          passages, trial: result.embedding_mode === "fixture_test" }]);
      }
      if (user) saveRecentQuestion(user.id, documentId, q);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tìm kiếm nội dung PDF.");
    } finally { setBusy(false); }
  }

  return <section id="pdf-workspace" className="overflow-hidden rounded-[26px] border border-slate-200/80 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/70 px-5 py-4 dark:border-slate-800">
      <div><p className="section-eyebrow">Không gian học tập</p><h2 className="mt-1 text-lg font-bold tracking-tight text-slate-900 dark:text-white">Đọc tài liệu & hỏi đáp</h2></div>
      <button type="button" className="btn-secondary text-xs" onClick={() => setCollapsed(v => !v)} aria-expanded={!collapsed}>
        <UiIcon name="layers" size={16}/>{collapsed ? "Mở trợ lý" : "Thu gọn trợ lý"}
      </button>
    </div>
    <div ref={wrapRef} className="reader-workspace flex flex-col lg:flex-row" style={{ "--reader-width": collapsed ? "100%" : `${split}%` } as CSSProperties}>
      <div className="reader-pane min-w-0 bg-slate-50/70 dark:bg-slate-950">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200/70 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900">
          <button title="Trang trước" className="reader-control" disabled={page<=1} onClick={()=>navigatePage(page-1)}><UiIcon name="arrow-left" size={16}/></button>
          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">Trang
            <input aria-label="Số trang" type="number" min={1} max={pageTotal} value={page} onChange={e=>navigatePage(Number(e.target.value))} className="w-14 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-center text-sm font-semibold dark:border-slate-700 dark:bg-slate-800"/> / {pageTotal}
          </label>
          <button title="Trang sau" className="reader-control" disabled={page>=pageTotal} onClick={()=>navigatePage(page+1)}><UiIcon name="arrow-right" size={16}/></button>
          <span className="mx-1 h-6 w-px bg-slate-200 dark:bg-slate-700"/>
          <button className="reader-control" title="Thu nhỏ" onClick={()=>setZoom(v=>Math.max(minZoom,v-10))} disabled={zoom===minZoom}>−</button>
          <span className="w-12 text-center text-xs font-semibold tabular-nums">{zoom}%</span>
          <button className="reader-control" title="Phóng to" onClick={()=>setZoom(v=>Math.min(maxZoom,v+10))} disabled={zoom===maxZoom}>+</button>
          <button type="button" className="ml-auto rounded-xl border border-violet-200 bg-violet-50 px-3 py-2 text-xs font-semibold text-violet-700 dark:border-violet-500/30 dark:bg-violet-500/10 dark:text-violet-300" onClick={()=>setShowText(v=>!v)}>{showText ? "PDF gốc" : "Đọc văn bản"}</button>
        </div>
        <div className="flex items-center gap-2 border-b border-slate-200/70 bg-white px-4 py-2 dark:border-slate-800 dark:bg-slate-900">
          <UiIcon name="search" size={16} className="shrink-0 text-slate-400"/>
          <input aria-label="Tìm và tô sáng từ khóa trong văn bản trang" className="min-w-0 flex-1 bg-transparent py-1 text-xs outline-none placeholder:text-slate-400" value={keyword} onChange={e=>{setKeyword(e.target.value);if(e.target.value) setShowText(true);}} placeholder="Tìm từ khóa, tô sáng nội dung..."/>
          {keyword && <button className="text-xs text-violet-600 hover:underline" onClick={()=>setKeyword("")}>Xóa</button>}
        </div>
        <div className="reader-paper flex min-h-[480px] items-start justify-center overflow-auto p-3 sm:p-5 lg:h-[670px]">
          {!showText && pdfUrl ? <iframe key={`${page}-${zoom}-${pdfUrl}`} src={`${pdfUrl}#page=${page}&zoom=${zoom}&toolbar=0`} title="Trình đọc tài liệu PDF" className="h-[520px] w-full rounded-xl border border-slate-200 bg-white shadow-sm lg:h-[620px]"/> :
            !showText && !pdfError ? <div className="self-center text-sm text-slate-500" role="status">Đang tải bản PDF...</div> :
            !showText && pdfError ? <div className="self-center space-y-3 text-center"><p className="text-sm text-amber-700">{pdfError}</p><button className="btn-secondary text-xs" onClick={()=>setShowText(true)}>Đọc văn bản đã trích xuất</button></div> :
            <article className="w-full max-w-3xl rounded-xl border border-slate-200 bg-white p-6 text-slate-800 shadow-sm dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 sm:p-9" style={{fontSize:`${zoom}%`}}>
              <p className="mb-4 border-b border-slate-200 pb-3 text-xs font-semibold uppercase tracking-widest text-violet-600 dark:border-slate-700">Trang {page}</p>
              <p className="whitespace-pre-wrap break-words leading-relaxed">{active ? highlighted(active.cleaned_text || active.raw_text || "Trang này chưa có văn bản.",keyword) : "Trang này chưa có văn bản đã trích xuất."}</p>
              {keyword && <p className="mt-5 text-xs text-slate-500">Tô sáng hoạt động trên bản văn bản trích xuất; trình xem PDF gốc do trình duyệt điều khiển.</p>}
            </article>}
        </div>
      </div>
      {!collapsed && <>
        <div role="separator" aria-label="Thay đổi độ rộng hai khung" aria-orientation="vertical" tabIndex={0}
          onPointerDown={startResize} onKeyDown={e=>{if(e.key==="ArrowLeft"){e.preventDefault();setSplit(v=>Math.max(40,v-3));} if(e.key==="ArrowRight"){e.preventDefault();setSplit(v=>Math.min(72,v+3));}}}
          className="reader-separator hidden w-1.5 shrink-0 cursor-col-resize bg-slate-200/75 outline-none transition-colors hover:bg-violet-400 focus-visible:bg-violet-500 lg:block dark:bg-slate-700"/>
        <aside className="assistant-pane flex min-w-0 flex-1 flex-col bg-white dark:bg-slate-900" aria-label="EduMind Assistant">
          <div className="flex items-center gap-3 border-b border-slate-100 px-5 py-4 dark:border-slate-800"><span className="grid h-10 w-10 place-items-center rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-700 text-white"><UiIcon name="sparkles" size={21}/></span><div><p className="text-sm font-bold text-slate-900 dark:text-white">EduMind Assistant</p><p className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400"><span className={`h-1.5 w-1.5 rounded-full ${busy ? "animate-pulse bg-amber-400" : "bg-emerald-500"}`}/>{busy ? "Đang phân tích tài liệu..." : "Tìm kiến thức kèm nguồn"}</p></div></div>
          <div className="flex-1 space-y-5 overflow-y-auto px-4 py-5 lg:max-h-[550px]">
            {messages.length===0 && <div className="rounded-2xl border border-violet-100 bg-violet-50/70 p-4 text-sm leading-7 text-slate-700 dark:border-violet-500/20 dark:bg-violet-500/10 dark:text-slate-200"><p className="font-bold text-violet-700 dark:text-violet-300">Bạn muốn tìm hiểu điều gì?</p>Hỏi một câu về tài liệu. Mình sẽ tìm những đoạn liên quan và cho biết chúng nằm ở trang nào.</div>}
            {messages.map(message => <div key={message.id} className={`flex ${message.role==="user"?"justify-end":"justify-start"}`}>
              <div className={`max-w-[95%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${message.role==="user"?"rounded-tr-sm bg-violet-600 text-white":"rounded-tl-sm bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100"}`}>
                <p className="whitespace-pre-wrap">{message.text}</p>
                {message.passages?.map(p => <div key={p.chunk.chunk_id} className="mt-3 rounded-xl border border-white/60 bg-white p-3 text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
                  <button type="button" onClick={()=>navigatePage(p.chunk.page_from)} className="mb-2 inline-flex items-center gap-1.5 rounded-lg bg-violet-50 px-2.5 py-1 text-xs font-semibold text-violet-700 hover:bg-violet-100 dark:bg-violet-500/15 dark:text-violet-300"><UiIcon name="bookmark" size={13}/> Trích từ trang {p.chunk.page_from}{p.chunk.page_to!==p.chunk.page_from?`–${p.chunk.page_to}`:""}</button>
                  <p className="line-clamp-6 whitespace-pre-wrap text-xs leading-6">{p.chunk.text}</p>
                </div>)}
                {message.trial && <p className="mt-3 text-xs opacity-75">Kết quả tìm kiếm thử nghiệm; hãy đối chiếu tài liệu gốc.</p>}
              </div>
            </div>)}
            {busy && <div className="flex items-center gap-2 text-xs text-slate-500" role="status"><span className="h-2 w-2 animate-pulse rounded-full bg-violet-500"/> Đang tìm các nguồn phù hợp…</div>}
            {error && <p role="alert" className="rounded-xl bg-rose-50 p-3 text-xs text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{error}</p>}
            <div ref={conversationEnd}/>
          </div>
          <div className="sticky bottom-0 border-t border-slate-100 bg-white/95 p-4 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
            <label className="mb-3 flex cursor-pointer items-start gap-2 text-xs leading-5 text-slate-600 dark:text-slate-300">
              <input type="checkbox" checked={useRealAi} onChange={e=>setUseRealAi(e.target.checked)} className="mt-1 accent-violet-600"/>
              <span>Hỏi Gemini bằng nguồn từ PDF (gửi đoạn trích tới dịch vụ AI bên ngoài; có thể phát sinh chi phí). Chỉ hoạt động khi đã cấu hình model thật.</span>
            </label>
            <div className="mb-3 flex flex-wrap gap-2">{suggestions.map(s=><button key={s} type="button" disabled={busy || !pages.length} onClick={()=>void ask(undefined,s)} className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] font-medium text-slate-600 transition hover:border-violet-300 hover:text-violet-700 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">{s}</button>)}</div>
            <form className="flex items-end gap-2 rounded-2xl border border-slate-200 bg-slate-50 p-2 focus-within:border-violet-400 focus-within:ring-2 focus-within:ring-violet-500/10 dark:border-slate-700 dark:bg-slate-800" onSubmit={e=>void ask(e)}>
              <label htmlFor="assistant-question" className="sr-only">Đặt câu hỏi về tài liệu</label>
              <textarea id="assistant-question" rows={2} maxLength={1000} placeholder="Hỏi về nội dung PDF..." value={question} onChange={e=>setQuestion(e.target.value)} className="min-w-0 flex-1 resize-none bg-transparent px-2 py-1 text-sm text-slate-800 outline-none placeholder:text-slate-400 dark:text-white" onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();void ask();}}}/>
              <button type="submit" className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-violet-600 text-white transition hover:bg-violet-700 disabled:opacity-40" disabled={busy||!question.trim()||!pages.length} aria-label="Gửi câu hỏi"><UiIcon name="arrow-right" size={18}/></button>
            </form>
            <p className="mt-2 text-center text-[11px] leading-5 text-slate-400">{useRealAi ? "Trả lời bởi Gemini thật, luôn kiểm tra lại trích dẫn trong PDF." : "Chế độ tìm nguồn từ PDF; bật Gemini ở trên để tạo câu trả lời tổng hợp."}</p>
          </div>
        </aside>
      </>}
    </div>
  </section>;
}

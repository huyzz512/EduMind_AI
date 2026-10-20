"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { LearningMindmap } from "@/components/learning-mindmap";
import { UiIcon } from "@/components/ui-icon";
import { reasonsForUser } from "@/lib/vi-labels";
import { readableSentence, summaryBlocks, readableParagraphs, displayKeyPoints, displaySummaryTitle } from "@/lib/text";
import type { ArtifactType, LearningArtifact, SummaryPayload } from "@/lib/types";

const labels: Record<ArtifactType, string> = {
  summary: "Tóm tắt", flashcard: "Thẻ ghi nhớ", mindmap: "Sơ đồ tư duy", mcq: "Trắc nghiệm",
};

/** Source-preserving typography: joins soft PDF lines without rewriting information. */
function SummaryContent({ data }: { data: SummaryPayload }) {
  const blocks = summaryBlocks(data.summary_text);
  const points = displayKeyPoints(data.key_points);
  return <div className="space-y-5">
    <h4 className="text-xl font-bold leading-snug tracking-tight text-slate-900 dark:text-white">{displaySummaryTitle(data.title)}</h4>
    <div className="edm-summary-body space-y-4 text-[15px] leading-8 text-slate-700 dark:text-slate-200">
      {blocks.map((block, index) => {
        if (block.kind === "heading") return <h5 key={index} className="pt-3 text-base font-bold leading-7 text-slate-900 dark:text-slate-100">{block.text}</h5>;
        if (block.kind === "bullet") return <div key={index} className="flex items-start gap-3 pl-1"><span aria-hidden="true" className="mt-3 h-1.5 w-1.5 shrink-0 rounded-full bg-violet-500"/><p>{block.text}</p></div>;
        return <p key={index} className="break-words text-left [text-wrap:pretty]">{block.text}</p>;
      })}
    </div>
    {points.length > 0 ? <section className="edm-keypoints rounded-2xl border border-violet-100 bg-violet-50/70 p-4 sm:p-5 dark:border-violet-500/30 dark:bg-violet-500/10" aria-label="Các ý chính cần ghi nhớ">
      <h5 className="mb-4 text-base font-bold leading-7 text-violet-900 dark:text-violet-100">Các ý chính cần ghi nhớ</h5>
      <ol className="space-y-3">{points.map((point, i) => <li key={i} className="edm-keypoint flex min-w-0 items-start gap-3 rounded-xl border border-violet-100/80 bg-white/90 p-3.5 sm:p-4 dark:border-violet-500/20 dark:bg-slate-900/80">
        <span aria-hidden="true" className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-violet-100 text-xs font-bold text-violet-800 dark:bg-violet-500/20 dark:text-violet-100">{i + 1}</span>
        <div className="edm-keypoint-text min-w-0 flex-1 space-y-2 text-sm leading-7 text-slate-800 dark:text-slate-100">{readableParagraphs(point, 260).map((part, j) => <p key={j} className="m-0">{part}</p>)}</div>
      </li>)}</ol>
    </section> : <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-sm leading-7 text-slate-600 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-300">Tài liệu chưa có ý chính đủ rõ ràng để hiển thị. Hãy đối chiếu phần tóm tắt và PDF gốc hoặc tạo lại bằng mô hình AI đã cấu hình.</p>}
  </div>;
}

function LearningCard({ item }: { item: LearningArtifact }) {
  const [flipped, setFlipped] = useState(false);
  const content = item.payload;
  const warnings = reasonsForUser([...item.rejection_reasons, ...item.warnings]);
  return <article className="edm-learning-card overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm dark:border-slate-700 dark:bg-slate-900">
    <header className="edm-learning-card-header flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/70 px-5 py-4 dark:border-slate-700 dark:bg-slate-800/60">
      <div className="flex items-center gap-3"><span className="icon-tile h-10 w-10 rounded-xl"><UiIcon name={item.artifact_type === "flashcard" ? "bookmark" : item.artifact_type === "mindmap" ? "layers" : "file"} size={20}/></span><div><h3 className="text-base font-bold text-slate-900 dark:text-slate-50">{labels[item.artifact_type] || "Học liệu"}</h3><p className="edm-learning-card-topic mt-0.5 text-xs text-slate-600 dark:text-slate-300">{item.topic}</p></div></div>
      <span className={`rounded-full px-3 py-1.5 text-xs font-bold ${item.status === "accepted" ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200" : "bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-100"}`}>{item.status === "accepted" ? "Đã qua kiểm tra" : "Cần kiểm tra thêm"}</span>
    </header>
    <div className="space-y-5 p-5 sm:p-6">
      {item.status !== "accepted" ? <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm leading-7 text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100" role="status">
        <p className="font-semibold">Nội dung chưa sẵn sàng để sử dụng.</p>
        <p>Hệ thống cần kiểm tra lại độ phù hợp và bằng chứng từ PDF.</p>
        {warnings.length > 0 && <ul className="mt-2 list-disc pl-5">{warnings.map((reason, i) => <li key={i}>{reason}</li>)}</ul>}
      </div> : <>
        {content?.kind === "summary" && <SummaryContent data={content}/>}
        {content?.kind === "flashcard" && <div className="space-y-4">
          <div className="flex min-h-[210px] flex-col items-center justify-center rounded-2xl border border-violet-200 bg-gradient-to-br from-violet-50 to-white px-6 py-10 text-center dark:border-violet-500/30 dark:from-violet-950/50 dark:to-slate-900">
            <span className="mb-4 rounded-full bg-violet-100 px-3 py-1 text-xs font-bold text-violet-800 dark:bg-violet-500/20 dark:text-violet-200">{flipped ? "Câu trả lời" : "Câu hỏi"}</span>
            <p className="max-w-xl text-base font-semibold leading-8 text-slate-900 dark:text-slate-100">{readableSentence(flipped ? content.back : content.front)}</p>
          </div>
          <button type="button" className="btn-secondary mx-auto flex" onClick={() => setFlipped(!flipped)}><UiIcon name="refresh" size={17}/> Lật thẻ</button>
        </div>}
        {content?.kind === "mindmap" && <LearningMindmap content={content}/>}
        {item.mode === "fixture_test" && <p className="flex items-start gap-2 rounded-xl bg-slate-100 px-3 py-2.5 text-xs leading-6 text-slate-700 dark:bg-slate-800 dark:text-slate-200"><UiIcon name="info" size={16} className="mt-0.5 shrink-0"/>Nội dung thử nghiệm. Hãy kiểm tra với PDF gốc trước khi sử dụng để học.</p>}
        {item.evidence_ids.length > 0 && <p className="text-xs text-slate-500 dark:text-slate-400">Đã đối chiếu {item.evidence_ids.length} tham chiếu nguồn từ tài liệu.</p>}
      </>}
    </div>
  </article>;
}

export function DocumentLearning({ documentId, hasChunks, fixedKind }: { documentId: string; hasChunks: boolean; fixedKind?: "summary" | "flashcard" | "mindmap" }) {
  const { token, signOut } = useAuth();
  const [kind, setKind] = useState<ArtifactType>(fixedKind ?? "summary");
  const activeKind = fixedKind ?? kind;
  const [page, setPage] = useState(1);
  const pageSize = activeKind === "flashcard" ? 6 : activeKind === "mindmap" ? 2 : 4;
  const [query, setQuery] = useState("Nội dung trọng tâm của tài liệu");
  const [topic, setTopic] = useState("Kiến thức trong PDF");
  const [items, setItems] = useState<LearningArtifact[]>([]);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string|null>(null);
  const load = useCallback(async () => {
    if (!token) return;
    try { setItems(await api.listLearning(token, documentId)); }
    catch (e) { if (e instanceof ApiError && e.status === 401) signOut(); else setError(e instanceof Error ? e.message : "Không tải được học liệu."); }
  }, [token, documentId, signOut]);
  useEffect(() => { void load(); }, [load]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!token) return;
    setBusy(true); setError(null);
    try { await api.generateLearning(token, documentId, activeKind, query.trim(), topic.trim(), consent); setPage(1); await load(); }
    catch (e) { if (e instanceof ApiError && e.status === 401) signOut(); else setError(e instanceof Error ? e.message : "Không tạo được học liệu."); }
    finally { setBusy(false); }
  }
  const filteredItems = items.filter(item => item.artifact_type === activeKind);
  const totalPages = Math.max(1, Math.ceil(filteredItems.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const visibleItems = filteredItems.slice((safePage - 1) * pageSize, safePage * pageSize);
  return <section className="panel space-y-6" id="learning-document">
    <div className="flex items-start gap-3"><span className="icon-tile"><UiIcon name="sparkles" size={24}/></span><div><p className="section-eyebrow">Ôn tập dễ dàng hơn</p><h2 className="section-title mt-1">{fixedKind ? labels[fixedKind] : "Học liệu của bạn"}</h2><p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{fixedKind ? `Tạo và xem ${labels[fixedKind].toLowerCase()} cho tài liệu này.` : "Tạo bản tóm tắt, thẻ ghi nhớ hoặc sơ đồ từ tài liệu hiện tại."}</p></div></div>
    <form onSubmit={e => void submit(e)} className="edm-learning-form space-y-5 rounded-2xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-700 dark:bg-slate-800/50 sm:p-5">
      <div className={`grid gap-3 sm:grid-cols-3 ${fixedKind ? "hidden" : ""}`}>{(["summary", "flashcard", "mindmap"] as const).map(value => <button key={value} type="button" onClick={() => setKind(value)} aria-pressed={activeKind === value} data-selected={activeKind === value ? "true" : "false"} className={`edm-learning-tab flex items-center gap-3 rounded-xl border p-4 text-left text-sm font-bold transition ${activeKind === value ? "border-violet-500 bg-white text-violet-800 shadow-md dark:border-violet-400 dark:bg-violet-500/20 dark:text-violet-100" : "border-slate-200 bg-white/70 text-slate-700 hover:border-violet-300 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"}`}><UiIcon name={value === "summary" ? "file" : value === "flashcard" ? "bookmark" : "layers"} size={20}/>{labels[value]}</button>)}</div>
      <div className="grid gap-4 sm:grid-cols-2"><div><label className="input-label" htmlFor="learning-topic">Chủ đề</label><input id="learning-topic" className="input-field" value={topic} onChange={e => setTopic(e.target.value)} required minLength={2} maxLength={200}/></div><div><label className="input-label" htmlFor="learning-query">Bạn muốn tìm hiểu điều gì?</label><input id="learning-query" className="input-field" value={query} onChange={e => setQuery(e.target.value)} required minLength={2} maxLength={500}/></div></div>
      <label className="edm-learning-consent flex cursor-pointer items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 text-xs leading-6 text-slate-700 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} className="mt-1 accent-violet-700"/><span>Tôi có quyền sử dụng tài liệu và đồng ý chia sẻ các đoạn trích cần thiết với dịch vụ AI bên ngoài <strong>nếu</strong> chức năng này được bật. Việc sử dụng có thể phát sinh chi phí.</span></label>
      <div className="flex flex-wrap gap-3"><button type="submit" className="btn-primary" disabled={!hasChunks || !token || busy}><UiIcon name="sparkles" size={18}/>{busy ? "Đang tạo học liệu..." : `Tạo ${labels[activeKind].toLowerCase()}`}</button><button type="button" className="btn-secondary" onClick={() => void load()} disabled={busy}><UiIcon name="refresh" size={17}/> Làm mới</button></div>
    </form>
    {!hasChunks && <p className="text-sm text-amber-700 dark:text-amber-300">Tài liệu cần xử lý xong trước khi tạo học liệu.</p>}
    {error && <p role="alert" className="rounded-xl bg-rose-50 p-4 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">{error}</p>}
    <div className="space-y-4"><div className="flex flex-wrap items-center justify-between"><h3 className="font-bold text-slate-900 dark:text-white">Học liệu đã tạo</h3><span className="text-sm text-slate-500 dark:text-slate-400">{filteredItems.length} nội dung</span></div>
      {filteredItems.length === 0 ? <div className="empty-state"><UiIcon name="book" size={32} className="mx-auto text-violet-500"/><p className="mt-3 font-bold text-slate-700 dark:text-slate-100">Chưa có học liệu</p><p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Chọn loại học liệu phía trên để bắt đầu.</p></div> : <div className="grid gap-4">{visibleItems.map(item => <LearningCard key={item.id} item={item}/>)}</div>}
      {totalPages > 1 && <nav className="mt-5 flex items-center justify-center gap-3" aria-label="Chuyển trang học liệu"><button className="btn-secondary" type="button" disabled={safePage <= 1} onClick={()=>setPage(p=>Math.max(1,p-1))}>Trang trước</button><span className="text-sm font-semibold text-slate-700 dark:text-slate-200">Trang {safePage}/{totalPages}</span><button className="btn-secondary" type="button" disabled={safePage >= totalPages} onClick={()=>setPage(p=>Math.min(totalPages,p+1))}>Trang sau</button></nav>}
    </div>
  </section>;
}

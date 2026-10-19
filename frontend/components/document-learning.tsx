"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { LearningMindmap } from "@/components/learning-mindmap";
import { UiIcon } from "@/components/ui-icon";
import type { ArtifactType, LearningArtifact } from "@/lib/types";

const labels: Record<ArtifactType, string> = { summary: "Tóm tắt", flashcard: "Thẻ ghi nhớ", mindmap: "Sơ đồ tư duy", mcq: "Trắc nghiệm" };
function LearningCard({ item }: { item: LearningArtifact }) {
  const [flipped, setFlipped] = useState(false);
  const content = item.payload;
  return <article className="overflow-hidden rounded-[24px] border border-slate-200 bg-white shadow-sm">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/50 px-5 py-4"><div className="flex items-center gap-3"><span className="icon-tile h-10 w-10 rounded-xl"><UiIcon name={item.artifact_type === "flashcard" ? "bookmark" : item.artifact_type === "mindmap" ? "layers" : "file"} size={20}/></span><div><h3 className="font-bold text-navy">{labels[item.artifact_type] || item.artifact_type}</h3><p className="text-xs text-slate-500">{item.topic}</p></div></div><span className={`rounded-full px-3 py-1.5 text-xs font-bold ${item.status === "accepted" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-800"}`}>{item.status === "accepted" ? "Đã kiểm tra tự động" : "Cần xem lại"}</span></div>
    <div className="space-y-4 p-5">
      {item.status !== "accepted" && <p className="rounded-xl border border-amber-100 bg-amber-50 p-4 text-sm text-amber-900">Nội dung cần được kiểm tra thêm trước khi sử dụng. {item.rejection_reasons.join(", ") || item.warnings.join(", ")}</p>}
      {content?.kind === "summary" && <div className="space-y-4"><h4 className="text-lg font-bold text-navy">{content.title}</h4><p className="whitespace-pre-wrap text-sm leading-8 text-slate-700">{content.summary_text}</p>{content.key_points.length>0 && <div className="rounded-2xl bg-violet-50/70 p-4"><p className="mb-3 text-xs font-bold uppercase tracking-wider text-violet-800">Ý chính cần ghi nhớ</p><ul className="space-y-2">{content.key_points.map((p,i)=><li key={i} className="flex items-start gap-2 text-sm leading-7 text-slate-700"><UiIcon name="check" className="mt-1 shrink-0 text-violet-700" size={16}/>{p}</li>)}</ul></div>}</div>}
      {content?.kind === "flashcard" && <div className="space-y-4"><div className="relative flex min-h-[210px] flex-col items-center justify-center rounded-[22px] border border-violet-100 bg-gradient-to-br from-violet-50 via-white to-sky-50 px-6 py-10 text-center"><span className="mb-4 rounded-full bg-violet-100 px-3 py-1 text-[11px] font-bold uppercase tracking-widest text-violet-800">{flipped ? "Câu trả lời" : "Câu hỏi"}</span><p className="max-w-xl whitespace-pre-wrap text-base font-semibold leading-8 text-navy">{flipped ? content.back : content.front}</p></div><button type="button" className="btn-secondary mx-auto flex" onClick={()=>setFlipped(!flipped)}><UiIcon name="refresh" size={17}/> Lật thẻ</button></div>}
      {content?.kind === "mindmap" && <LearningMindmap content={content}/>}
      {item.mode === "fixture_test" && <p className="flex items-start gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-500"><UiIcon name="info" size={16} className="mt-0.5 shrink-0"/> Nội dung thử nghiệm; hãy đối chiếu với tài liệu gốc trước khi học.</p>}
      {item.evidence_ids.length>0 && <details className="rounded-xl border border-slate-100 p-3 text-xs text-slate-500"><summary className="cursor-pointer font-semibold text-violet-700">Tham chiếu nguồn ({item.evidence_ids.length})</summary><p className="mt-2 break-all leading-6">{item.evidence_ids.join(", ")}</p></details>}
    </div>
  </article>;
}

export function DocumentLearning({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const { token, signOut } = useAuth();
  const [kind, setKind] = useState<ArtifactType>("summary");
  const [query, setQuery] = useState("Nội dung trọng tâm của tài liệu");
  const [topic, setTopic] = useState("Kiến thức trong PDF");
  const [items, setItems] = useState<LearningArtifact[]>([]);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string|null>(null);
  const load = useCallback(async()=>{ if (!token) return; try { setItems(await api.listLearning(token,documentId)); } catch(e){ if (e instanceof ApiError && e.status===401) signOut(); else setError(e instanceof Error?e.message:"Không tải được học liệu."); } },[token,documentId,signOut]);
  useEffect(()=>{ void load(); },[load]);
  async function submit(event:FormEvent<HTMLFormElement>){ event.preventDefault(); if(!token) return; setBusy(true);setError(null);try{await api.generateLearning(token,documentId,kind,query.trim(),topic.trim(),consent);await load();}catch(e){ if(e instanceof ApiError && e.status===401) signOut(); else setError(e instanceof Error?e.message:"Không tạo được học liệu.");}finally{setBusy(false);} }

  return <section className="panel space-y-6" id="learning-document">
    <div className="flex items-start gap-3"><span className="icon-tile"><UiIcon name="sparkles" size={24}/></span><div><p className="section-eyebrow">Ôn tập dễ dàng hơn</p><h2 className="section-title mt-1">Học liệu của bạn</h2><p className="mt-1 text-sm text-slate-500">Tạo bản tóm tắt, thẻ ghi nhớ hoặc sơ đồ từ tài liệu hiện tại.</p></div></div>
    <form onSubmit={e=>void submit(e)} className="space-y-5 rounded-[22px] border border-slate-100 bg-slate-50/70 p-4 sm:p-5">
      <div className="grid gap-3 sm:grid-cols-3">{(["summary","flashcard","mindmap"] as const).map(value=><button key={value} type="button" onClick={()=>setKind(value)} aria-pressed={kind===value} className={`flex items-center gap-3 rounded-2xl border p-4 text-left text-sm font-bold transition ${kind===value ? "border-violet-500 bg-white text-violet-800 shadow-md shadow-violet-900/5" : "border-slate-200 bg-white/70 text-slate-600 hover:border-violet-200"}`}><UiIcon name={value==="summary"?"file":value==="flashcard"?"bookmark":"layers"} size={21}/>{labels[value]}</button>)}</div>
      <div className="grid gap-4 sm:grid-cols-2"><div><label className="input-label" htmlFor="learning-topic">Chủ đề</label><input id="learning-topic" className="input-field" value={topic} onChange={e=>setTopic(e.target.value)} required minLength={2} maxLength={200}/></div><div><label className="input-label" htmlFor="learning-query">Bạn muốn tìm hiểu điều gì?</label><input id="learning-query" className="input-field" value={query} onChange={e=>setQuery(e.target.value)} required minLength={2} maxLength={500}/></div></div>
      <label className="flex cursor-pointer items-start gap-3 rounded-2xl border border-slate-200 bg-white p-3.5 text-xs leading-5 text-slate-600"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)} className="mt-1 accent-violet-700"/><span>Tôi có quyền sử dụng tài liệu và đồng ý chia sẻ những đoạn trích cần thiết với dịch vụ AI bên ngoài <strong>nếu</strong> tính năng này được bật. Việc sử dụng có thể phát sinh phí.</span></label>
      <div className="flex flex-wrap gap-3"><button type="submit" className="btn-primary" disabled={!hasChunks || !token || busy}><UiIcon name="sparkles" size={18}/>{busy ? "Đang tạo học liệu..." : `Tạo ${labels[kind].toLowerCase()}`}</button><button type="button" className="btn-secondary" onClick={()=>void load()} disabled={busy}><UiIcon name="refresh" size={17}/> Làm mới</button></div>
    </form>
    {!hasChunks && <p className="text-sm text-amber-700">Tài liệu cần xử lý xong trước khi tạo học liệu.</p>}
    {error && <p role="alert" className="rounded-xl bg-rose-50 p-4 text-sm text-rose-800">{error}</p>}
    <div className="space-y-4"><div className="flex flex-wrap items-center justify-between"><h3 className="font-bold text-navy">Học liệu đã tạo</h3><span className="text-sm text-slate-400">{items.length} nội dung</span></div>
      {items.length===0 ? <div className="empty-state"><UiIcon name="book" size={32} className="mx-auto text-slate-400"/><p className="mt-3 font-bold text-slate-700">Chưa có học liệu</p><p className="mt-1 text-sm text-slate-500">Chọn loại học liệu phía trên để bắt đầu.</p></div> : <div className="grid gap-4">{items.map(item=><LearningCard key={item.id} item={item}/>)}</div>}
    </div>
  </section>;
}

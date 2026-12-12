"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import type { AdminReviewContext, ContentReviewRecord } from "@/lib/types";
const reasonLabels={knowledge_error:"Sai kiến thức",text_formula_error:"Lỗi công thức/ký tự",ambiguous_answer:"Đáp án chưa rõ"};

export function AdminContentReviews() {
  const {token}=useAuth();const [rows,setRows]=useState<ContentReviewRecord[]>([]);const [selected,setSelected]=useState("");
  const [context,setContext]=useState<AdminReviewContext|null>(null);const [note,setNote]=useState("");
  const [loading,setLoading]=useState(false),[saving,setSaving]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [contextAttempt,setContextAttempt]=useState(0);
  const write=useRef<AbortController|null>(null);
  const reloadRequest=useRef<AbortController|null>(null);
  const refresh=useCallback(async(signal?:AbortSignal)=>{
    if(!token)return;setLoading(true);setError("");
    try{const result=await api.adminReviews(token,signal);if(!signal?.aborted){setRows(result);setSelected(id=>result.some(row=>row.id===id)?id:result[0]?.id??"");}}
    catch(error){if(!signal?.aborted)setError(error instanceof Error?error.message:"Không đọc được góp ý.");}
    finally{if(!signal?.aborted)setLoading(false);}
  },[token]);
  useEffect(()=>{const controller=new AbortController();void refresh(controller.signal);return()=>{controller.abort();write.current?.abort();reloadRequest.current?.abort();};},[refresh]);
  useEffect(()=>{
    setContext(null);setNote("");if(!token||!selected)return;const controller=new AbortController();
    void api.adminReviewContext(token,selected,controller.signal).then(value=>{if(!controller.signal.aborted)setContext(value);}).catch(error=>{if(!controller.signal.aborted)setError(error instanceof Error?error.message:"Chưa đọc được nguồn góp ý.");});
    return()=>controller.abort();
  },[token,selected,contextAttempt]);
  async function decide(decision:"verified"|"dismissed") {
    if(!token||!context||saving||note.trim().length<5)return;
    const controller=new AbortController();write.current?.abort();write.current=controller;setSaving(true);setError("");
    try{
      const result=await api.adminReviewDecision(token,selected,{decision,note:note.trim(),expected_revision:context.target_revision},controller.signal);
      if(controller.signal.aborted)return;
      setNotice(decision==="verified"?`Đã kiểm chứng ghi chú v1.${result.published_version}. Nội dung AI và điểm BKT được giữ nguyên.`:"Đã đóng góp ý và giữ lịch sử quyết định.");
      await refresh(controller.signal);
    }catch(error){if(!controller.signal.aborted)setError(error instanceof Error?error.message:"Chưa lưu được quyết định.");}
    finally{if(!controller.signal.aborted)setSaving(false);}
  }
  return <section className="space-y-4 border-t border-line pt-4" aria-label="Hàng đợi duyệt góp ý">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-bold">Duyệt góp ý học liệu</h2><p className="mt-1 text-sm leading-6 text-muted">Đối chiếu PDF trước khi kiểm chứng. Người duyệt phải khác người gửi.</p></div><button type="button" className="btn-secondary" disabled={loading||saving} onClick={()=>{reloadRequest.current?.abort();const controller=new AbortController();reloadRequest.current=controller;setContextAttempt(value=>value+1);void refresh(controller.signal);}}>Tải lại góp ý</button></div>
    {error&&<p role="alert" className="soft-note text-danger">{error}</p>}{notice&&<p role="status" className="soft-note text-success">{notice}</p>}
    {!loading&&!rows.length&&<p className="soft-note">Không có góp ý đang chờ duyệt.</p>}
    <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(180px,1fr)_minmax(0,2fr)]">
      <div className="space-y-2">{rows.map(row=><button type="button" key={row.id} aria-pressed={selected===row.id} disabled={saving} onClick={()=>{setSelected(row.id);setError("");}} className={`w-full rounded-xl border p-3 text-left text-sm leading-6 ${selected===row.id?"border-primary bg-primary-soft":"border-line bg-surface"}`}><strong className="block">{reasonLabels[row.reason]}</strong><span className="block break-words text-muted">{row.suggestion.slice(0,160)}{row.suggestion.length>160?"…":""}</span></button>)}</div>
      {selected&&!context?<p role="status" className="text-sm text-muted">Đang đọc nguồn học liệu...</p>:context&&<div className="min-w-0 space-y-3 rounded-xl border border-line p-3">
        <h3 className="font-semibold">Nội dung cần đối chiếu</h3><p className="break-words text-sm leading-7">{context.review.suggestion}</p>
        <details><summary className="cursor-pointer text-sm font-semibold text-primary">Xem học liệu gốc</summary><pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-surface-2 p-3 text-xs leading-6">{JSON.stringify(context.payload,null,2)}</pre></details>
        <h4 className="text-sm font-semibold">Dẫn chứng PDF đã xác minh</h4>
        {context.sources.length?context.sources.map((source,index)=><blockquote key={`${source.evidence_id}-${index}`} className="rounded-xl border-l-2 border-primary bg-surface-2 p-3 text-sm leading-7"><p className="whitespace-pre-wrap break-words">{source.quote}</p><span className="text-xs text-muted">Trang {source.page_from}{source.page_to!==source.page_from?`–${source.page_to}`:""}</span></blockquote>):<p className="soft-note">Chưa có dẫn chứng hợp lệ. Có thể đóng góp ý; chưa thể kiểm chứng.</p>}
        {!context.can_moderate&&<p role="status" className="soft-note">Bạn là người gửi góp ý này. Cần một quản trị viên khác duyệt.</p>}
        {!context.review.is_current&&<p className="soft-note text-warning">Nguồn đã thay đổi; cần đối chiếu phiên bản mới trước khi quyết định.</p>}
        <label className="input-label" htmlFor="moderation-note">Ghi chú quyết định</label><textarea id="moderation-note" className="input-field min-h-24" value={note} maxLength={4000} onChange={event=>setNote(event.target.value)} disabled={saving} placeholder="Ghi rõ điều đã kiểm tra trong nguồn PDF..."/>
        <div className="flex flex-wrap gap-2"><button type="button" className="btn-primary" disabled={saving||!context.can_moderate||!context.review.is_current||!context.sources.length||note.trim().length<5} onClick={()=>void decide("verified")}>Kiểm chứng ghi chú</button><button type="button" className="btn-secondary" disabled={saving||!context.can_moderate||!context.review.is_current||note.trim().length<5} onClick={()=>void decide("dismissed")}>Đóng góp ý</button></div>
        <Link className="inline-block text-xs font-semibold text-primary underline" href={`/documents/${context.document_id}`}>Mở tài liệu nếu bạn có quyền sở hữu</Link>
      </div>}
    </div>
  </section>;
}

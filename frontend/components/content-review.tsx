"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { StudyDialog } from "@/components/study-dialog";
import { api, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/vi-labels";
import type { ContentReviewHistory, ContentReviewReason, ContentReviewTarget } from "@/lib/types";

const reasons: Record<ContentReviewReason,string> = {knowledge_error:"Sai kiến thức",text_formula_error:"Lỗi công thức/ký tự",ambiguous_answer:"Đáp án mơ hồ"};
const statuses = {pending:"Chờ người duyệt",verified:"Ghi chú đã được kiểm chứng",dismissed:"Không chấp thuận"};

export function ContentReview({documentId,target}: {documentId:string;target:ContentReviewTarget}) {
  const {token,signOut} = useAuth();
  const [info,setInfo] = useState<ContentReviewHistory|null>(null);
  const [open,setOpen] = useState(false);
  const [reason,setReason] = useState<ContentReviewReason>("knowledge_error");
  const [suggestion,setSuggestion] = useState("");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");
  const read = useRef<AbortController|null>(null), write = useRef<AbortController|null>(null);
  const attempt = useRef<{fingerprint:string;key:string}|null>(null);
  const scope = `${documentId}:${target.type}:${target.id}:${token}`;
  const current = useRef(scope); current.current = scope;
  const load = useCallback(async () => {
    if (!token) return;
    const expected=current.current;
    read.current?.abort(); const controller = new AbortController(); read.current=controller;
    try {
      const value=await api.contentReviews(token,documentId,{type:target.type,id:target.id},controller.signal);
      if (!value || typeof value.target_revision!=="string" || !Array.isArray(value.history)) throw new Error("Thông tin phiên bản chưa sẵn sàng. Hãy thử cập nhật lịch sử.");
      if (!controller.signal.aborted&&expected===current.current) {setInfo(value);setError("");}
    } catch(error) {
      if (controller.signal.aborted||expected!==current.current) return;
      if (error instanceof ApiError && error.status===401) signOut();
      else setError(error instanceof Error ? error.message : "Không đọc được lịch sử góp ý.");
    }
  },[token,documentId,target.type,target.id,signOut]);
  useEffect(() => {
    setInfo(null);setOpen(false);setSuggestion("");setError("");setNotice("");setBusy(false);attempt.current=null;
    void load();
    return () => {read.current?.abort();write.current?.abort();};
  },[load]);

  async function submit(event:React.FormEvent) {
    event.preventDefault(); if (!token || !info || busy) return;
    read.current?.abort();
    const expected=current.current;
    const fingerprint=JSON.stringify([scope,info.target_revision,reason,suggestion.trim()]);
    if (attempt.current?.fingerprint!==fingerprint) attempt.current={fingerprint,key:crypto.randomUUID()};
    const controller=new AbortController();write.current=controller;setBusy(true);setError("");
    try {
      const response=await api.reportContent(token,documentId,{target_type:target.type,target_id:target.id,
        expected_revision:info.target_revision,client_request_id:attempt.current.key,reason,suggestion:suggestion.trim()},controller.signal);
      if (current.current!==expected || controller.signal.aborted) return;
      setInfo(response);setOpen(false);setSuggestion("");attempt.current=null;
      setNotice("Đã lưu góp ý, đang chờ người duyệt. Phiên bản kiểm chứng chưa thay đổi.");
    } catch(error) {
      if (current.current!==expected || controller.signal.aborted) return;
      if (error instanceof ApiError && error.status===401) signOut();
      else setError(error instanceof Error ? error.message : "Chưa gửi được góp ý. Vui lòng thử lại.");
    } finally {if(current.current===expected&&!controller.signal.aborted)setBusy(false);}
  }
  function close() {write.current?.abort();setOpen(false);setBusy(false);}
  return <section className="edm-content-review space-y-2 text-xs" aria-label="Góp ý và phiên bản học liệu">
    <div className="flex flex-wrap items-center gap-2">
      {info ? <span className="edm-version-badge rounded-full border border-line bg-surface-2 px-3 py-1.5 font-semibold">
        v{info.version} · {info.verification==="verified_note" ? "Ghi chú đã kiểm chứng" : info.mode==="fixture_test" ? "Dữ liệu kiểm thử" : "AI tạo"}
      </span> : <span className="text-muted">{error ? "Chưa đọc được phiên bản" : "Đang đọc phiên bản…"}</span>}
      <button type="button" className="btn-secondary text-xs" disabled={!info} onClick={() => {setOpen(true);setError("");}}>Báo sai / Đề xuất sửa</button>
      <button type="button" className="btn-quiet text-xs" disabled={busy} onClick={() => void load()}>Cập nhật lịch sử</button>
    </div>
    {notice && <p role="status" className="text-success">{notice}</p>}
    {error && !open && <p role="alert" className="text-danger">{error}</p>}
    {info?.history.filter(row => row.status==="verified"&&row.is_current).slice(0,3).map(row => <aside key={row.id} className="rounded-xl border border-info/30 bg-info-soft p-3 text-fg">
      <strong>Ghi chú kiểm chứng · v1.{row.published_version}</strong><p className="mt-1 whitespace-pre-wrap break-words">{row.verified_note}</p>
      <p className="mt-1 text-muted">Ghi chú bổ sung; không tự thay đáp án chấm điểm của phiên đã bắt đầu.</p>
    </aside>)}
    {!!info?.history.length && <details><summary className="cursor-pointer font-semibold text-primary">Lịch sử góp ý ({info.history.length})</summary>
      <ol className="mt-2 space-y-2">{info.history.map(row => <li key={row.id} className="rounded-xl border border-line bg-surface p-3">
        <p className="font-semibold">{row.published_version ? `v1.${row.published_version} · ` : ""}{statuses[row.status]}{!row.is_current ? " · Nguồn cũ" : ""}</p>
        <p className="mt-1 text-muted">{reasons[row.reason]} · {formatDateTime(row.created_at)}</p>
        <p className="mt-1 whitespace-pre-wrap break-words">{row.suggestion}</p>
        {row.reviewed_at && <p className="mt-1 text-muted">Người duyệt ghi nhận lúc {formatDateTime(row.reviewed_at)}</p>}
        {row.verified_note && <p className="mt-1 whitespace-pre-wrap break-words">{row.verified_note}</p>}
      </li>)}</ol>
    </details>}
    {open && <StudyDialog title="Báo sai / Đề xuất sửa" onClose={close}>
      <form onSubmit={event => void submit(event)} className="space-y-4">
        <p className="text-sm text-muted">Góp ý được lưu riêng để người duyệt đối chiếu với PDF. Gửi góp ý chưa đồng nghĩa nội dung đã được kiểm chứng.</p>
        <label className="block text-sm font-semibold">Lý do<select autoFocus className="input-field mt-2" value={reason} disabled={busy}
          onChange={event=>setReason(event.target.value as ContentReviewReason)}>{Object.entries(reasons).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
        <label className="block text-sm font-semibold">Đề xuất chỉnh sửa<textarea className="input-field mt-2 min-h-32" rows={5} minLength={5} maxLength={4000} required
          value={suggestion} disabled={busy} onChange={event=>setSuggestion(event.target.value)} placeholder="Mô tả điểm sai và nội dung bạn đề xuất; có thể kèm số trang PDF."/></label>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2"><button type="button" className="btn-secondary" onClick={close}>Đóng</button>
          <button type="submit" className="btn-primary" disabled={busy||suggestion.trim().length<5}>{busy ? "Đang lưu góp ý…" : "Gửi góp ý"}</button></div>
      </form>
    </StudyDialog>}
  </section>;
}

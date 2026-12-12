"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { UiIcon } from "@/components/ui-icon";
import { useAuth } from "@/components/auth-provider";
import { StudyDialog } from "@/components/study-dialog";
import { api, ApiError } from "@/lib/api";
import type { CommunityOptions } from "@/lib/types";

export function CommunityPublish({ documentId }: { documentId: string }) {
  const [open, setOpen] = useState(false);
  return <><button type="button" className="btn-secondary text-xs" onClick={() => setOpen(true)} aria-label="Chia sẻ học liệu" title="Chia sẻ học liệu"><UiIcon name="share" size={16}/><span className="sr-only sm:not-sr-only">Chia sẻ học liệu</span></button>{open && <PublishForm documentId={documentId} close={() => setOpen(false)}/>}</>;
}

function PublishForm({ documentId, close }: { documentId: string; close: () => void }) {
  const { token, signOut } = useAuth();
  const [data, setData] = useState<CommunityOptions | null>(null);
  const [title, setTitle] = useState(""); const [rights, setRights] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  const load = useCallback(async () => {
    if (!token) return;
    controller.current?.abort(); const request = new AbortController(); controller.current = request;
    setBusy(true); setError("");
    try { const result = await api.communityOptions(token, documentId, request.signal); if (!request.signal.aborted) setData(result); }
    catch (error) { if (request.signal.aborted) return; if (error instanceof ApiError && error.status === 401) signOut(); else setError(error instanceof Error ? error.message : "Chưa tải được quyền chia sẻ."); }
    finally { if (!request.signal.aborted) setBusy(false); }
  }, [token, documentId, signOut]);
  useEffect(() => { void load(); return () => controller.current?.abort(); }, [load]);
  async function save(withdraw = false) {
    if (!token || busy || (!withdraw && (!rights || !selected.size))) return;
    const request = new AbortController(); controller.current = request; setBusy(true); setError("");
    try {
      if (withdraw && data?.publication) await api.communityWithdraw(token, data.publication.id, request.signal);
      else await api.communityPublish(token, documentId, title, [...selected], request.signal);
      if (!request.signal.aborted) await load();
    } catch (error) { if (request.signal.aborted) return; if (error instanceof ApiError && error.status === 401) signOut(); else setError(error instanceof Error ? error.message : "Chưa lưu được bản chia sẻ."); }
    finally { if (!request.signal.aborted) setBusy(false); }
  }
  return <StudyDialog title="Chia sẻ học liệu với cộng đồng" onClose={close}>
    <p className="text-sm leading-7 text-muted">Tên bộ học và nội dung các thẻ/câu hỏi được chọn sẽ hiển thị với thành viên khác. PDF gốc, ghi chú cá nhân và tài khoản của bạn vẫn riêng tư. Có thể thu hồi bất cứ lúc nào.</p>
    {error && <p role="alert" className="soft-note">{error} <button type="button" className="underline" disabled={busy} onClick={() => void load()}>Thử tải lại</button></p>}
    {data?.publication ? <div className="space-y-3"><p className="font-semibold">Đã công bố: {data.publication.title}</p><p className="text-xs text-muted">{data.stale ? "Nguồn đã thay đổi: bộ này đang được ẩn khỏi thư viện." : "Bản chia sẻ hiện đang hoạt động."}</p><button type="button" className="btn-secondary" disabled={busy} onClick={() => void save(true)}>Thu hồi bản chia sẻ</button></div> : <form className="space-y-4" onSubmit={event => { event.preventDefault(); void save(); }}>
      <label className="block text-sm font-semibold">Tên bộ học liệu<input className="input-field mt-2" required minLength={2} maxLength={160} value={title} onChange={event => setTitle(event.target.value)}/></label>
      <fieldset className="max-h-64 space-y-2 overflow-y-auto rounded-xl border border-line p-3" disabled={busy}><legend className="px-2 text-sm font-semibold">Chọn tối đa 40 học liệu</legend>{data?.eligible.map(item => <label key={item.id} className="flex min-h-11 items-start gap-2 text-sm"><input type="checkbox" checked={selected.has(item.id)} disabled={!selected.has(item.id) && selected.size >= 40} onChange={event => setSelected(previous => { const next = new Set(previous); if (event.target.checked) next.add(item.id); else next.delete(item.id); return next; })}/>{item.artifact_type === "mcq" ? "Quiz" : "Flashcard"} · {item.topic}</label>)}{data && !data.eligible.length && <p className="text-xs leading-6 text-muted">Chưa có Quiz/Flashcard AI thật đã đạt kiểm định và có dẫn chứng hợp lệ. Học liệu thử nghiệm không được chia sẻ.</p>}</fieldset>
      <label className="flex items-start gap-2 text-sm leading-6"><input type="checkbox" checked={rights} onChange={event => setRights(event.target.checked)}/>Tôi có quyền chia sẻ nội dung đã chọn và đồng ý công bố cho cộng đồng.</label>
      <button type="submit" className="btn-primary" disabled={busy || !data || !rights || !selected.size || title.trim().length < 2}>{busy ? "Đang lưu…" : "Công bố bản chỉ đọc"}</button>
    </form>}
  </StudyDialog>;
}

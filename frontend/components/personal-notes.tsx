"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { listQuickNotes, removeQuickNote, type QuickNote } from "@/lib/learning-local";
import { EvidenceButton } from "@/components/evidence-button";

export function PersonalNotes({ documentId }: { documentId: string }) {
  const { user } = useAuth();
  const [notes, setNotes] = useState<QuickNote[]>([]);
  const [flipped, setFlipped] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");
  useEffect(() => {
    const update = () => setNotes(user ? listQuickNotes(user.id, documentId) : []);
    update();
    window.addEventListener("storage", update); window.addEventListener("edumind:study-local-changed", update);
    return () => { window.removeEventListener("storage", update); window.removeEventListener("edumind:study-local-changed", update); };
  }, [user, documentId]);
  if (!notes.length) return null;
  return <details className="panel">
    <summary className="cursor-pointer font-semibold">Ghi chú & thẻ tự tạo trên thiết bị ({notes.length})</summary>
    <p className="mt-3 text-xs text-muted">Bạn tự lưu từ phần văn bản. Nội dung chưa qua kiểm định AI và không cập nhật BKT.</p>
    <div className="mt-4 grid gap-3 sm:grid-cols-2">{notes.map(note => <article key={note.id} className="subtle-card space-y-3">
      <p className="text-xs text-primary">{note.kind === "flashcard" ? "Thẻ tự tạo" : "Ghi chú"} · Trang {note.page}</p>
      {note.kind === "flashcard" ? <button type="button" className="w-full rounded-xl border border-line bg-surface p-4 text-left" aria-label={`Lật thẻ tự tạo: ${flipped[note.id] ? note.back : note.front}`} onClick={() => setFlipped(previous => ({ ...previous, [note.id]: !previous[note.id] }))}>
        <span className="mb-2 block text-xs text-muted">{flipped[note.id] ? "Mặt sau" : "Mặt trước"} · Nhấn để lật</span><span className="whitespace-pre-wrap break-words text-sm">{flipped[note.id] ? note.back : note.front}</span>
      </button> : <><h3 className="font-semibold">{note.front || "Ghi chú của bạn"}</h3><p className="whitespace-pre-wrap break-words text-sm">{note.back}</p></>}
      <div className="flex flex-wrap gap-2"><EvidenceButton target={{ documentId, source: { page: note.page }, title: "Đối chiếu ghi chú với PDF" }}/>
        <button type="button" className="btn-quiet text-xs" onClick={() => { if (user && !removeQuickNote(user.id, note.id)) setError("Không xóa được ghi chú. Hãy kiểm tra quyền lưu trữ của trình duyệt."); }}>Xóa ghi chú</button></div>
    </article>)}</div>
    {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
  </details>;
}

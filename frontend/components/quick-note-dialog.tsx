"use client";

import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { StudyDialog } from "@/components/study-dialog";
import { saveQuickNote } from "@/lib/learning-local";

export function QuickNoteDialog({ documentId, page, text, onClose, onSaved, initialKind = "note" }: {
  documentId: string; page: number; text: string; onClose: () => void; onSaved: () => void; initialKind?: "note" | "flashcard";
}) {
  const { user } = useAuth();
  const [kind, setKind] = useState<"note" | "flashcard">(initialKind);
  const [front, setFront] = useState("");
  const [back, setBack] = useState(text.slice(0, 2000));
  const [error, setError] = useState("");
  return <StudyDialog title="Ghi chú / thẻ ôn nhanh" onClose={onClose}>
    <p className="soft-note">Chỉ lưu trên thiết bị này theo tài khoản hiện tại. Nội dung do bạn tự tạo, chưa qua kiểm định AI và không cập nhật BKT.</p>
    <form className="space-y-4" onSubmit={event => {
      event.preventDefault();
      if (!user || !saveQuickNote(user.id, { documentId, page, kind, front: front.trim(), back: back.trim() })) {
        setError("Chưa lưu được. Hãy kiểm tra nội dung và quyền lưu trữ của trình duyệt."); return;
      }
      onSaved(); onClose();
    }}>
      <label className="input-label">Loại ghi nhớ<select className="input-field mt-2" value={kind} onChange={event => setKind(event.target.value as "note" | "flashcard")}>
        <option value="note">Ghi chú cá nhân</option><option value="flashcard">Thẻ ôn tập tự tạo</option>
      </select></label>
      <label className="input-label">{kind === "flashcard" ? "Câu hỏi mặt trước" : "Tiêu đề (không bắt buộc)"}
        <input autoFocus className="input-field mt-2" value={front} onChange={event => setFront(event.target.value)} maxLength={500} required={kind === "flashcard"}/>
      </label>
      <label className="input-label">{kind === "flashcard" ? "Câu trả lời mặt sau" : "Nội dung ghi chú"}
        <textarea rows={5} className="input-field mt-2" value={back} onChange={event => setBack(event.target.value)} maxLength={2000} required/>
      </label>
      <p className="text-xs text-muted">Nguồn bạn chọn: trang {page}.</p>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <button type="submit" className="btn-primary">Lưu trên thiết bị</button>
    </form>
  </StudyDialog>;
}

"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/components/auth-provider";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { buildPriorityReviewQueue, listDeckMarks, listReviewSchedule, isReviewDue, type PriorityReview as PriorityItem } from "@/lib/learning-local";
import { useStudy } from "@/components/study-provider";
import { studyLink } from "@/lib/reader-navigation";
import { api, ApiError } from "@/lib/api";
import type { DocumentItem, LearningArtifact } from "@/lib/types";

export function PriorityReview({ documents }: { documents: DocumentItem[] }) {
  const { token, user, signOut } = useAuth();
  const { preferences } = useStudy();
  const [queue, setQueue] = useState<PriorityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!token || !user) return;
    const controller = new AbortController();
    setLoading(true); setError(""); setQueue([]);
    const marks = Object.fromEntries(documents.map(doc => [doc.id, listDeckMarks(user.id, doc.id)]));
    const schedules = Object.fromEntries(documents.map(doc => [doc.id, listReviewSchedule(user.id, doc.id)]));
    const dueCards = new Set<string>();
    for (const doc of documents) for (const [cardId, schedule] of Object.entries(schedules[doc.id])) if (isReviewDue(schedule)) {
      dueCards.add(`${doc.id}:${cardId}`); marks[doc.id][cardId] = "review"; // Queue-only projection; never rewrites recall storage.
    }
    const markedDocs = documents.filter(doc => Object.values(marks[doc.id]).includes("review"));
    const loadCards = async () => {
      const cards: LearningArtifact[] = [];
      let incomplete = false;
      const batch = preferences.lowBandwidth ? 2 : 4;
      for (let offset = 0; offset < markedDocs.length && !controller.signal.aborted; offset += batch) {
        const results = await Promise.allSettled(markedDocs.slice(offset, offset + batch).map(doc => api.listLearning(token, doc.id, controller.signal)));
        for (const result of results) {
          if (result.status === "fulfilled") cards.push(...result.value);
          else if (result.reason instanceof ApiError && result.reason.status === 401) throw result.reason;
          else incomplete = true;
        }
      }
      return { cards, incomplete };
    };
    void Promise.allSettled([api.reviewTargets(token, controller.signal), loadCards()]).then(([targets, cards]) => {
      if (controller.signal.aborted) return;
      for (const result of [targets, cards]) if (result.status === "rejected" && result.reason instanceof ApiError && result.reason.status === 401) { signOut(); return; }
      const allowed = new Set(documents.map(doc => doc.id));
      setQueue(buildPriorityReviewQueue(targets.status === "fulfilled" ? targets.value.filter(target => allowed.has(target.document_id)) : [],
        cards.status === "fulfilled" ? cards.value.cards.filter(card => allowed.has(card.document_id)) : [], marks)
        .map(item => ({ ...item, dueReview: Boolean(item.cardId && dueCards.has(`${item.documentId}:${item.cardId}`)) })));
      if (targets.status === "rejected" || cards.status === "rejected" || cards.value.incomplete) setError("Một phần gợi ý chưa tải được. Bạn vẫn có thể ôn các mục đã tải; thử lại để cập nhật đầy đủ.");
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [documents, token, user, signOut, attempt, preferences.lowBandwidth]);
  useEffect(() => {
    const update = () => setAttempt(value => value + 1);
    window.addEventListener("storage", update); window.addEventListener("edumind:study-local-changed", update);
    return () => { window.removeEventListener("storage", update); window.removeEventListener("edumind:study-local-changed", update); };
  }, []);
  const href = (item: PriorityItem) => studyLink(item.documentId, item.cardId ? "flashcards" : "quiz", {
    conceptId: item.conceptId, topic: item.topic, cardId: item.cardId, review: Boolean(item.cardId) && !item.dueReview, due: item.dueReview, start: !item.cardId,
  });
  return <section className="saas-card space-y-4 p-3.5 sm:p-4" aria-label="Gợi ý ôn tập ưu tiên">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="section-eyebrow">Ôn tập thông minh</p><h2 className="mt-1 text-lg font-bold">Gợi ý ôn tập ưu tiên</h2></div>
      {queue[0] && <Link className="btn-primary text-sm" href={href(queue[0])}>Bắt đầu ôn ngay</Link>}
    </div>
    <p className="text-xs leading-6 text-muted">Ưu tiên thẻ “Chưa nhớ” hoặc đến lịch SM-2, sau đó theo BKT thấp nhất có câu hỏi phù hợp. Lịch thẻ lưu trên thiết bị; BKT lấy từ Quiz trên máy chủ.</p>
    {loading ? <LoadingSkeleton label="Đang tổng hợp hàng đợi ôn tập..."/> : <>
      {error && <div role="alert" className="soft-note"><p>{error}</p><button type="button" className="btn-secondary mt-2 text-xs" onClick={() => setAttempt(value => value + 1)}>Thử tải lại gợi ý</button></div>}
      {!queue.length && <p className="empty-state text-sm text-muted">Chưa có mục ôn tập phù hợp. Hoàn thành Quiz hoặc đánh dấu thẻ cần ôn để tạo hàng đợi.</p>}
      <ol className="edm-stagger grid gap-3 sm:grid-cols-2">{queue.slice(0, 8).map(item => <li key={`${item.documentId}:${item.cardId ?? item.conceptId}`}>
        <Link href={href(item)} className="subtle-card block h-full space-y-2"><span className="block break-words text-sm font-semibold">{item.topic}</span>
          <span className="block truncate text-xs text-muted">{documents.find(doc => doc.id === item.documentId)?.original_filename ?? "Tài liệu"}</span>
          <span className="block text-xs text-primary">{item.dueReview ? "Thẻ đến lịch SM-2" : item.needsRecall ? "Thẻ cần ôn" : "Luyện Quiz theo concept"}{item.mastery === null ? " · Chưa có BKT" : ` · BKT ${Math.round(item.mastery * 100)}%`}</span>
        </Link>
      </li>)}</ol>
    </>}
  </section>;
}

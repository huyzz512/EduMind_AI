/** Reading metadata and explicitly saved personal notes. Never store JWT or retrieval responses. */
import type { LearningArtifact, ReviewTarget } from "@/lib/types";
export type ReadingProgress = { documentId: string; page: number; totalPages: number; updatedAt: string };
export type RecentQuestion = { documentId: string; question: string; at: string };

const progressKey = (userId: string) => `edumind:reading:v2:${userId}`;
const questionsKey = (userId: string) => `edumind:questions:v2:${userId}`;
function parseList<T>(key: string): T[] {
  if (typeof window === "undefined") return [];
  try { const found: unknown = JSON.parse(localStorage.getItem(key) ?? "[]"); return Array.isArray(found) ? found as T[] : []; }
  catch { return []; }
}
export function listReadingProgress(userId: string): ReadingProgress[] { return parseList<ReadingProgress>(progressKey(userId)); }
export function saveReadingProgress(userId: string, documentId: string, page: number, totalPages: number) {
  if (!userId || !documentId || totalPages < 1 || page < 1 || typeof window === "undefined") return;
  const rows = listReadingProgress(userId).filter(item => item.documentId !== documentId);
  rows.unshift({ documentId, page: Math.min(page, totalPages), totalPages, updatedAt: new Date().toISOString() });
  try { localStorage.setItem(progressKey(userId), JSON.stringify(rows.slice(0, 100))); } catch { /* private browsing */ }
}
export function listRecentQuestions(userId: string): RecentQuestion[] { return parseList<RecentQuestion>(questionsKey(userId)); }
export function saveRecentQuestion(userId: string, documentId: string, question: string) {
  const trimmed = question.trim().slice(0, 300);
  if (!trimmed || !userId || typeof window === "undefined") return;
  const rows = listRecentQuestions(userId).filter(item => !(item.documentId === documentId && item.question === trimmed));
  rows.unshift({ documentId, question: trimmed, at: new Date().toISOString() });
  try { localStorage.setItem(questionsKey(userId), JSON.stringify(rows.slice(0, 20))); } catch { /* private browsing */ }
}

export type RecallMark = "review" | "remembered";
export const deckMarksKey = (userId: string, documentId: string) => `edumind:flashcard-deck:${userId}:${documentId}:v1`;
export function listDeckMarks(userId: string, documentId: string): Record<string, RecallMark> {
  if (typeof window === "undefined") return {};
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(deckMarksKey(userId, documentId)) ?? "{}");
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
    return Object.fromEntries(Object.entries(raw).filter((entry): entry is [string, RecallMark] => entry[1] === "review" || entry[1] === "remembered"));
  } catch { return {}; }
}
export function saveDeckMarks(userId: string, documentId: string, marks: Record<string, RecallMark>): boolean {
  try { localStorage.setItem(deckMarksKey(userId, documentId), JSON.stringify(marks)); window.dispatchEvent(new Event("edumind:study-local-changed")); return true; }
  catch { return false; }
}

export type QuickNote = { id: string; documentId: string; page: number; kind: "note" | "flashcard"; front: string; back: string; createdAt: string };
const notesKey = (userId: string) => `edumind:personal-notes:${userId}:v1`;
export function listQuickNotes(userId: string, documentId?: string): QuickNote[] {
  return parseList<QuickNote>(notesKey(userId)).filter(note => note && typeof note.id === "string"
    && typeof note.documentId === "string" && (!documentId || note.documentId === documentId)
    && Number.isSafeInteger(note.page) && note.page > 0 && ["note", "flashcard"].includes(note.kind)
    && typeof note.front === "string" && note.front.length <= 500
    && typeof note.back === "string" && note.back.length <= 2000 && typeof note.createdAt === "string").slice(0, 100);
}
export function saveQuickNote(userId: string, input: Omit<QuickNote, "id" | "createdAt">): boolean {
  if (!userId || !input.documentId || !Number.isSafeInteger(input.page) || input.page < 1 || !input.back.trim()
    || !["note", "flashcard"].includes(input.kind) || input.back.length > 2000 || input.front.length > 500 || input.kind === "flashcard" && !input.front.trim()) return false;
  try {
    const note = { ...input, id: crypto.randomUUID(), createdAt: new Date().toISOString() };
    localStorage.setItem(notesKey(userId), JSON.stringify([note, ...listQuickNotes(userId)].slice(0, 100)));
    window.dispatchEvent(new Event("edumind:study-local-changed"));
    return true;
  } catch { return false; }
}
export function removeQuickNote(userId: string, id: string): boolean {
  try {
    localStorage.setItem(notesKey(userId), JSON.stringify(listQuickNotes(userId).filter(note => note.id !== id)));
    window.dispatchEvent(new Event("edumind:study-local-changed")); return true;
  } catch { return false; }
}

export type PriorityReview = { documentId: string; topic: string; conceptId: string; cardId?: string; mastery: number | null; needsRecall: boolean; dueReview?: boolean };
/** Product queue order only: explicit recall marks first, then server mastery ascending. */
export function buildPriorityReviewQueue(targets: ReviewTarget[], artifacts: LearningArtifact[], marks: Record<string, Record<string, RecallMark>>): PriorityReview[] {
  const mastery = new Map(targets.map(target => [`${target.document_id}:${target.concept_id}`, target.mastery]));
  const cards: PriorityReview[] = artifacts.flatMap(artifact => artifact.status === "accepted" && artifact.payload?.kind === "flashcard"
    && marks[artifact.document_id]?.[artifact.id] === "review" ? [{ documentId: artifact.document_id, topic: artifact.topic,
      conceptId: artifact.payload.concept_id, cardId: artifact.id, mastery: mastery.get(`${artifact.document_id}:${artifact.payload.concept_id}`) ?? null, needsRecall: true }] : []);
  const covered = new Set(cards.map(card => `${card.documentId}:${card.conceptId}`));
  const concepts: PriorityReview[] = targets.filter(target => !covered.has(`${target.document_id}:${target.concept_id}`)).map(target => ({
    documentId: target.document_id, conceptId: target.concept_id, topic: target.topic, mastery: target.mastery, needsRecall: false,
  }));
  return [...cards, ...concepts].sort((a, b) => Number(b.needsRecall) - Number(a.needsRecall)
    || (a.mastery ?? 2) - (b.mastery ?? 2) || a.documentId.localeCompare(b.documentId) || (a.cardId ?? a.conceptId).localeCompare(b.cardId ?? b.conceptId));
}
/** Device-local SM-2 scheduling. Recall marks never submit a BKT observation. */
export type ReviewSchedule = { nextReviewAt: string; easeFactor: number; interval: number; repetitions: number; reviewedAt: string };
export function sm2Review(previous: ReviewSchedule | undefined, remembered: boolean, now = new Date()): ReviewSchedule {
  // Binary controls map to standard SM-2 grades: 4 (correct) and 2 (incorrect).
  const grade = remembered ? 4 : 2;
  const ease = previous?.easeFactor ?? 2.5;
  const repetitions = remembered ? (previous?.repetitions ?? 0) + 1 : 0;
  const interval = !remembered || repetitions === 1 ? 1 : repetitions === 2 ? 6 : Math.max(1, Math.round((previous?.interval ?? 6) * ease));
  const easeFactor = Math.max(1.3, ease + .1 - (5 - grade) * (.08 + (5 - grade) * .02));
  const due = new Date(now); due.setDate(due.getDate() + interval);
  return { nextReviewAt: due.toISOString(), easeFactor, interval, repetitions, reviewedAt: now.toISOString() };
}
export function isReviewDue(schedule: ReviewSchedule | undefined, now = new Date()): boolean {
  if (!schedule) return true;
  const end = new Date(now); end.setHours(23, 59, 59, 999);
  return Date.parse(schedule.nextReviewAt) <= end.getTime();
}
export function reviewScheduleKey(userId: string, documentId: string) { return `edumind:sm2:${userId}:${documentId}:v1`; }
export function listReviewSchedule(userId: string, documentId: string): Record<string, ReviewSchedule> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(reviewScheduleKey(userId, documentId)) || "{}");
    if (!value || typeof value !== "object" || Array.isArray(value)) return {};
    return Object.fromEntries(Object.entries(value).slice(0, 5000).filter(([, item]) => {
      const row = item as ReviewSchedule;
      return row && typeof row === "object" && typeof row.nextReviewAt === "string" && Number.isFinite(Date.parse(row.nextReviewAt))
        && typeof row.reviewedAt === "string" && Number.isFinite(Date.parse(row.reviewedAt))
        && Number.isFinite(row.easeFactor) && row.easeFactor >= 1.3 && row.easeFactor <= 10
        && Number.isInteger(row.interval) && row.interval >= 1 && row.interval <= 36500
        && Number.isInteger(row.repetitions) && row.repetitions >= 0;
    }));
  } catch { return {}; }
}
export function saveReviewSchedule(userId: string, documentId: string, cards: Record<string, ReviewSchedule>): boolean {
  try { localStorage.setItem(reviewScheduleKey(userId, documentId), JSON.stringify(cards)); window.dispatchEvent(new Event("edumind:study-local-changed")); return true; }
  catch { return false; }
}

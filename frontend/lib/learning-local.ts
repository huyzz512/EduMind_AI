/** Metadata only; never store document text, JWT or full retrieved passages. */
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

/** Page links only select a bounded page of the already authorized document. */
export function readerPageFromSearch(search: string, pageTotal: number): number | null {
  const value = new URLSearchParams(search).get("page");
  if (!value || !/^[1-9][0-9]{0,6}$/.test(value)) return null;
  return Math.min(Math.max(1, pageTotal), Number(value));
}

export type ReaderTarget = { page: number; quote?: string; chunkId?: string; nonce?: number; rawStart?: number; rawEnd?: number };
export type EvidenceTarget = { documentId: string; artifactId?: string; evidenceIds?: string[]; source?: ReaderTarget; title?: string };

export function documentIdFromPath(path: string): string | null {
  const match = /^\/documents\/([^/]+)(?:\/|$)/.exec(path);
  if (!match) return null;
  try { return decodeURIComponent(match[1]); } catch { return null; }
}

/** All query parameters are product filters, never a source authorization decision. */
export function studyLink(documentId: string, section: "quiz" | "flashcards", filter: {
  conceptId?: string; topic?: string; review?: boolean; due?: boolean; cardId?: string; start?: boolean;
} = {}): string {
  const params = new URLSearchParams();
  if (filter.conceptId) params.set("concept", filter.conceptId.slice(0, 128));
  if (filter.topic) params.set("topic", filter.topic.slice(0, 200));
  if (filter.review) params.set("review", "1");
  if (filter.due) params.set("due", "1");
  if (filter.cardId) params.set("card", filter.cardId.slice(0, 128));
  if (filter.start) params.set("start", "1");
  return `/documents/${encodeURIComponent(documentId)}/${section}${params.size ? `?${params}` : ""}`;
}

export type StudyFilter = { conceptId?: string; topic?: string; review: boolean; due?: boolean; cardId?: string };
export function studyFilterFromSearch(search: string): StudyFilter {
  const params = new URLSearchParams(search);
  return { conceptId: params.get("concept")?.slice(0, 128) || undefined,
    topic: params.get("topic")?.slice(0, 200) || undefined,
    review: params.get("review") === "1", due: params.get("due") === "1", cardId: params.get("card")?.slice(0, 128) || undefined };
}

/** Match original page characters, tolerating PDF soft whitespace without inventing a quote. */
export function quoteRange(source: string, quote: string): { start: number; end: number } | null {
  const normalize = (value: string) => {
    let text = ""; const offsets: number[] = [];
    for (let i = 0; i < value.length; i++) {
      const ch = /\s/.test(value[i]) ? " " : value[i];
      if (ch === " " && text.endsWith(" ")) continue;
      text += ch; offsets.push(i);
    }
    return { text, offsets };
  };
  const haystack = normalize(source), needle = normalize(quote.trim()).text;
  if (!needle) return null;
  const start = haystack.text.indexOf(needle);
  if (start < 0 || haystack.text.indexOf(needle, start + 1) >= 0) return null;
  return { start: haystack.offsets[start], end: haystack.offsets[start + needle.length - 1] + 1 };
}

/** API offsets are Python characters; browser string slices use UTF-16 code units. */
export function readerQuoteRange(source: string, target: ReaderTarget): { start: number; end: number } | null {
  if (!target.quote) return null;
  if (target.rawStart === undefined && target.rawEnd === undefined) return quoteRange(source, target.quote);
  const points = Array.from(source), first = target.rawStart, last = target.rawEnd;
  if (!Number.isInteger(first) || !Number.isInteger(last) || first! < 0 || last! <= first! || last! > points.length) return null;
  if (points.slice(first, last).join("") !== target.quote) return null;
  return { start: points.slice(0, first).join("").length, end: points.slice(0, last).join("").length };
}

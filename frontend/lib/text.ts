/** Format PDF-derived text for display, without synthesizing or changing facts. */
export type SummaryBlock = { kind: "heading" | "paragraph" | "bullet"; text: string };

/** Display only: source quotes and their offsets must retain the original bytes. */
export function sanitizeExtractedText(value: string): string {
  return (value || "").normalize("NFC").replace(/\r\n?/g, "\n")
    .replace(/^[\t ]*[\uE000-\uF8FF\uFFFD▯□■]+\s*[TPE]\s*:\s*\??[\t ]*/gim, "")
    .replace(/[\u0000\uE000-\uF8FF\uFFFD▯□■]/g, "")
    .replace(/^[\t ]*[TPE]\s*:[\t ]*\??[\t ]*$/gim, "")
    .replace(/\u00ad/g, "");
}

export function sourceDisplayText(value: string): string {
  return summaryBlocks(value).map(block => block.kind === "bullet" ? `• ${block.text}` : block.text).join("\n\n");
}

/** Preserve separators when adjacent provenance spans are cleaned independently. */
export function sourceSegmentDisplayText(value: string): string {
  const display = sourceDisplayText(value);
  if (!display) return value.trim() ? "" : value;
  return (value.match(/^\s+/)?.[0] ?? "") + display + (value.match(/\s+$/)?.[0] ?? "");
}

export function cleanQuizOption(value: string): string {
  return readableSentence(value).replace(/^(?:opt[_-]?(?:[a-z]|\d+)\s*[.):\-]|[A-D]\s*[.):])\s*/i, "");
}

/** Join PDF soft line wraps and tame odd spaces, preserving the original wording. */
export function readableSentence(value: string): string {
  return sanitizeExtractedText(value)
    .replace(/\r\n?/g, "\n")
    .replace(/\u00ad/g, "")
    .replace(/\u00a0|\u2007|\u202f/g, " ")
    // Some text extractors break a word with a hyphen at line end.
    .replace(/([A-Za-zÀ-ỹĐđ])-\n(?=[a-zà-ỹđ])/gu, "$1")
    .replace(/\s*\n\s*/g, " ")
    .replace(/[\t ]{2,}/g, " ")
    .trim();
}

export const tidyInline = readableSentence;

/** Fixture uses an English title prefix. Localize the prefix, not the quoted PDF. */
export function displaySummaryTitle(title: string): string {
  return readableSentence(title).replace(/^Source summary\s*:\s*/i, "Tóm tắt: ");
}

function isHeading(raw: string): boolean {
  const s = readableSentence(raw);
  if (s.length < 4 || s.length > 100) return false;
  if (/^(?:chương|phần|mục|bài|chủ đề)\s+\d+\b/i.test(s)) return true;
  if (/^\d{1,2}(?:\.\d{1,2})*\.?\s+\S/.test(s) && !/[.!?;:]$/.test(s)) return true;
  const letters = [...s].filter(c => /[a-zA-ZÀ-ỹ]/u.test(c));
  return letters.length > 3 && letters.every(c => c === c.toLocaleUpperCase("vi-VN")) && !/[.!?;:]$/.test(s);
}

function parseListItem(value: string): string | null {
  const match = readableSentence(value).match(/^(?:[•●▪*✓✔]|[-–—]|\d{1,2}[.)])\s+(.+)$/u);
  return match ? readableSentence(match[1]) : null;
}

function isStandalonePdfNoise(value: string): boolean {
  return /^(?:[✓✔•●▪]|trang\s+\d+\s*\/\s*\d+|page\s+\d+\s*(?:of|\/)\s*\d+)$/iu.test(readableSentence(value));
}

/** Group soft lines as normal paragraphs; keep *real* headings, bullets and blank-line breaks. */
export function summaryBlocks(input: string): SummaryBlock[] {
  const lines = sanitizeExtractedText(input).split("\n");
  const blocks: SummaryBlock[] = [];
  let pending: string[] = [];
  const flush = () => {
    if (!pending.length) return;
    const paragraph = readableSentence(pending.join(" "));
    for (const section of readableParagraphs(paragraph, 440)) {
      blocks.push({ kind: "paragraph", text: section });
    }
    pending = [];
  };
  for (const raw of lines) {
    const line = readableSentence(raw);
    if (!line) { flush(); continue; }
    if (isStandalonePdfNoise(line)) continue;
    const bullet = parseListItem(line);
    if (bullet !== null) { flush(); blocks.push({ kind: "bullet", text: bullet }); continue; }
    if (isHeading(line)) { flush(); blocks.push({ kind: "heading", text: line }); continue; }
    pending.push(line);
  }
  flush();
  return blocks.filter(block => block.text.trim().length > 0);
}

/** Split very long text at *sentence boundaries only*, never split a word or invent content. */
export function readableParagraphs(text: string, targetLength = 300): string[] {
  const normal = readableSentence(text);
  if (!normal) return [];
  // Split at full stops/!/? only when followed by a likely next sentence.
  const sentences = normal.split(/(?<=[.!?。])\s+(?=[A-ZÀ-ỸĐ\d])/u);
  const paragraphs: string[] = [];
  let current = "";
  for (const sentence of sentences) {
    if (current && current.length + sentence.length > targetLength && current.length >= 100) {
      paragraphs.push(current);
      current = sentence;
    } else {
      current = current ? `${current} ${sentence}` : sentence;
    }
  }
  if (current) paragraphs.push(current);
  return paragraphs;
}

/** Show only complete, readable statements; never join arbitrary PDF fragments into invented claims.
 * In fixture mode points may actually be PDF lines/headings, not generated summaries.
 * Dropping incomplete items is safer than manufacturing grammar or facts.
 */
export function displayKeyPoints(points: string[]): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const raw of points || []) {
    const clean = readableSentence(raw)
      .replace(/^(?:[•●▪*✓✔]|[-–—]|\d{1,2}[.)])\s+/u, "")
      .replace(/\s+/g, " ")
      .trim();
    if (!clean || isStandalonePdfNoise(clean)) continue;
    const wordCount = clean.split(/\s+/).length;
    // Require a complete statement with enough context, not a chapter name or a fragment.
    if (wordCount < 4 || clean.length < 26 || clean.length > 400) continue;
    if (!/[.!?。]$/.test(clean)) continue;
    if (/^(?:trang\s+\d+|page\s+\d+|phiên bản|ngày cập nhật|mục lục|tài liệu:|pdf\s*\/)/iu.test(clean)) continue;
    const key = clean.toLocaleLowerCase("vi-VN").replace(/[.!?。]$/, "").trim();
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(clean);
  }
  return result;
}

/** Product admission only; does not infer correctness or change source/evidence. */
export function hasDistinctFlashcardAnswer(front: string, back: string): boolean {
  const normalize = (value: string) => value.normalize("NFC").toLowerCase()
    .replace(/[\u200b-\u200d]/gu, "").replace(/\s+/gu, " ").trim().replace(/[.!?;:,]+$/u, "").trim();
  const question = normalize(front), answer = normalize(back);
  const stem = question.replace(/\s+(?:là gì|nghĩa là gì)$/u, "");
  return Boolean(question && answer && answer !== question && answer !== stem);
}

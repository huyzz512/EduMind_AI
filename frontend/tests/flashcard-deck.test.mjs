import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const code = readFileSync(new URL('../components/document-flashcard-deck.tsx', import.meta.url), 'utf8');
const detail = readFileSync(new URL('../components/document-detail.tsx', import.meta.url), 'utf8');

test('Flashcard route renders the dedicated card deck, not manual topic form', () => {
  assert.match(detail, /section === "flashcards" && <DocumentFlashcardDeck/);
  assert.match(detail, /section === "summary" && <DocumentLearning/);
  assert.match(detail, /section === "mindmap" && <DocumentLearning/);
});
test('Only accepted PDF-grounded Flashcards are displayed', () => {
  assert.match(code, /item\.status === "accepted"/);
  assert.match(code, /item\.payload\?\.kind === "flashcard"/);
  assert.match(code, /acceptedCards\(artifacts\)/);
  assert.doesNotMatch(code, /Math\.random\(\).*front|demoCards|mockFlashcards/);
});
test('Front and back toggle on click, show progress and navigation', () => {
  assert.match(code, /setFlipped\(value => !value\)/);
  assert.match(code, /activeCard\.payload\.back : activeCard\.payload\.front/);
  assert.match(code, /aria-label="Thẻ trước"/);
  assert.match(code, /aria-label="Thẻ tiếp theo"/);
  assert.match(code, /role="progressbar"/);
  assert.match(code, /ArrowLeft/);
  assert.match(code, /ArrowRight/);
});
test('Star marks memory per user and document without writing to BKT', () => {
  assert.match(code, /aria-label=\{remembered \? "Bỏ đánh dấu đã nhớ" : "Đánh dấu đã nhớ"\}/);
  assert.match(code, /aria-pressed=\{remembered\}/);
  assert.match(code, /saveDeckMarks\(user.id, documentId, updated\)/);
  const storage = readFileSync(new URL('../lib/learning-local.ts', import.meta.url), 'utf8');
  assert.match(storage, /localStorage.setItem\(deckMarksKey\(userId, documentId\)/);
  assert.match(code, /user\.id/);
  assert.match(code, /documentId/);
  assert.match(code, /chưa đồng bộ với điểm BKT/);
});
test('Generates PDF-sourced AI cards without manual topic selection and without unauthorized consent', () => {
  assert.match(code, /buildTopicSuggestions\(doc\.original_filename, chunks, artifacts\)/);
  assert.match(code, /api\.generateLearning\(token, documentId, "flashcard", query, topic, true/);
  assert.match(code, /if \(!consent\)/);
  assert.match(code, /disabled=\{!consent \|\| busy/);
  assert.doesNotMatch(code, /<TopicPicker|learning-topic|learning-query/);
});
test('Caps each paid batch, permits controlled additions, and never accepts needs_review content', () => {
  assert.match(code, /MAX_ATTEMPTS_PER_BATCH = 12/);
  assert.match(code, /ADDITIONAL_CARDS_PER_BATCH = 5/);
  assert.match(code, /requestedCards = remainingForInitialDeck \|\| ADDITIONAL_CARDS_PER_BATCH/);
  assert.match(code, /attempts < limit && newCards < requestedCards && newCards < batchCards && !stopRef\.current/);
  assert.match(code, /result\.status === "accepted"/);
  assert.match(code, /caught\.status === 409 \|\| caught\.status === 422/);
  assert.match(code, /noGrowth >= 3/);
  assert.match(code, /stopRef\.current = true/);
});

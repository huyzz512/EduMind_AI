import type { QuizSession } from "@/lib/types";
import { cleanQuizOption, readableSentence } from "@/lib/text";

type Question = QuizSession["questions"][number];
export type QuizGroup = { question: Question; members: Question[] };
const normalize = (value: string) => readableSentence(value).toLocaleLowerCase("vi-VN").replace(/\s+/g, " ").trim();

/** Conservative duplicates only: same stem AND equivalent distinct option text.
 * No fuzzy semantics: negation/numbers and different option sets remain separate.
 */
export function groupQuizQuestions(questions: readonly Question[]): QuizGroup[] {
  const groups = new Map<string, QuizGroup>();
  for (const question of questions) {
    const options = question.options.map(option => normalize(cleanQuizOption(option.text)));
    const safe = options.every(Boolean) && new Set(options).size === options.length;
    const key = JSON.stringify([normalize(question.question_text), [...options].sort(), safe ? "" : question.item_id]);
    const group = groups.get(key);
    if (group) group.members.push(question);
    else groups.set(key, { question, members: [question] });
  }
  return [...groups.values()];
}

export function groupedSelection(groups: readonly QuizGroup[], itemId: string, optionId: string): Record<string, string> {
  const group = groups.find(group => group.members.some(question => question.item_id === itemId));
  const original = group?.members.find(question => question.item_id === itemId);
  const selected = original?.options.find(option => option.option_id === optionId);
  if (!group || !selected) return {};
  const text = normalize(cleanQuizOption(selected.text));
  return Object.fromEntries(group.members.map(question => [question.item_id,
    question.options.find(option => normalize(cleanQuizOption(option.text)) === text)!.option_id]));
}

"""Product-level response admission; Core correctness/gate rules stay unchanged."""
import re
import unicodedata

from edumind_ai_core.contracts.errors import fail

FLASHCARD_INSTRUCTION = (
    " Flashcard product requirements: front must ask a clear question and back must "
    "answer it using supplied validated source facts. Never repeat the question or "
    "return only its title/subject. A worksheet instruction, unanswered exercise or "
    "request to invent an example is not an answer; select another supported fact "
    "when the source lacks its solution. Preserve the existing verbatim factual "
    "grounding requirements and evidence IDs; do not fabricate solutions."
)


def has_distinct_flashcard_answer(front: str, back: str) -> bool:
    def normalize(value: str) -> str:
        value = unicodedata.normalize("NFC", value).lower()
        value = re.sub(r"\s+", " ", re.sub(r"[\u200b-\u200d]", "", value)).strip()
        return re.sub(r"[.!?;:,]+$", "", value).strip()
    question, answer = normalize(front), normalize(back)
    stem = re.sub(r"\s+(?:là gì|nghĩa là gì)$", "", question)
    return bool(question and answer and answer != question and answer != stem)


def require_distinct_flashcard_answer(front: str, back: str) -> None:
    if not has_distinct_flashcard_answer(front, back):
        raise fail("flashcard_answer_repeats_question", "Flashcard answer repeats its question", "content_admission")

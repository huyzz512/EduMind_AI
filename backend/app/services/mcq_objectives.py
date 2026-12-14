"""Select one existing validated learning objective; never infer facts or answers."""
from collections import Counter
import re
import unicodedata

from edumind_ai_core.contracts.errors import fail

MCQ_OBJECTIVE_VERSION = "backend-mcq-objective-v1"


def _normal(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split()).rstrip(" .:;!?")


def select_mcq_objective(units, evidence, chunks, prior_candidates, variation_index=0):
    """Prefer unused source units. Obvious headings/unanswered tasks are omitted.

    This is conservative context selection, not a semantic answerability score.
    Original unit IDs, content, evidence and Core validation status are preserved.
    Coverage is explicitly scoped to the selected unit, never the entire PDF.
    """
    headings = {_normal(chunk.heading) for chunk in chunks if getattr(chunk, "heading", None)}
    refs = {ref.evidence_id: ref for ref in evidence}
    eligible = []
    for unit in units:
        text = unit.content.strip()
        imperative = re.match(r"^(?:(?:em|các em|bạn)\s+)?(?:hãy\b|điền\s+(?:số|vào)\b|nối\s+(?:phép|với)\b|tính\s+nhanh\b|tự\s+đặt\b)", text, re.I)
        if (unit.validation_status != "valid" or text.endswith(("?", "？")) or imperative
                or _normal(text) == _normal(unit.concept_name) or _normal(text) in headings):
            continue
        if not set(unit.evidence_ids).issubset(refs):
            continue
        eligible.append(unit)
    if not eligible:
        raise fail("mcq_no_answerable_objective", "No suitable validated objective in retrieved sources", "generation")
    used = Counter(uid for candidate in prior_candidates for uid in candidate.knowledge_unit_ids)
    least = min(used[unit.knowledge_unit_id] for unit in eligible)
    choices = sorted((unit for unit in eligible if used[unit.knowledge_unit_id] == least), key=lambda unit: unit.knowledge_unit_id)
    unit = choices[variation_index % len(choices)]
    selected_refs = tuple(refs[eid] for eid in unit.evidence_ids)
    scope = {"kind": "knowledge_unit", "knowledge_unit_id": unit.knowledge_unit_id, "concept_id": unit.concept_id}
    return (unit,), selected_refs, scope

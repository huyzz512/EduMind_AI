"""Backend source selection only. Immutable AI contracts and gate policy stay intact."""
from hashlib import sha256
import json
import unicodedata

from edumind_ai_core.chunking.tokenizer import count_tokens
from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.contracts.retrieval import RAGContext
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator
from edumind_ai_core.knowledge.extraction import KnowledgeUnitValidator
from edumind_ai_core.v2.contracts import PreparationOutput
from edumind_ai_core.v2.generation import TaskSpecificGenerator

MAX_CONTEXT_TOKENS = 3000
BUDGET_VERSION = "backend-context-v3-distinct-flashcards"


def compact_unit(unit: dict) -> dict:
    fields = ("knowledge_unit_id", "concept_id", "concept_name", "unit_type", "content",
              "topic", "evidence_ids", "relation", "steps")
    return {key: unit[key] for key in fields if unit.get(key) is not None}


def token_upper_bound(value) -> int:
    """UTF-8 bytes bound byte-level model tokens; deliberately conservative.

    This is admission control, not billed token measurement. JSON overhead counts;
    billing still comes exclusively from provider telemetry. Never slice a chunk.
    """
    material = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return len(material.encode("utf-8"))


def text_identity(text: str) -> str:
    return sha256(" ".join(unicodedata.normalize("NFC", text).split()).encode()).hexdigest()


def budget_rag(context: RAGContext, limit: int) -> RAGContext:
    selected, seen, used = [], set(), token_upper_bound({"query": context.query}) + 256
    for hit in context.passages:
        identity = text_identity(hit.chunk.text)
        cost = token_upper_bound({"chunk_id": hit.chunk_id, "document_id": hit.document_id,
                                 "text": hit.chunk.text, "heading": hit.chunk.heading})
        if identity in seen or used + cost > limit:
            continue
        seen.add(identity); used += cost; selected.append(hit)
    ids = {hit.chunk_id for hit in selected}
    data = context.model_dump()
    data.update(passages=tuple(selected), status="ready" if selected else "insufficient_context",
        evidence_references=tuple(ref for ref in context.evidence_references if ref.source_chunk_id in ids),
        token_count=sum(count_tokens(hit.text) for hit in selected))
    return RAGContext.model_validate(data)


def budget_hybrid(context, limit: int, counter):
    if not context.passages:
        return context
    selected, seen, used = [], set(), token_upper_bound({"query": context.query}) + 256
    for passage in context.passages:
        identity = text_identity(passage.hit.text)
        cost = token_upper_bound({"chunk_id": passage.hit.chunk_id, "text": passage.hit.text})
        if identity in seen or used + cost > limit:
            continue
        selected.append(passage.model_copy(update={"rank": len(selected) + 1}))
        seen.add(identity); used += cost
    if len(selected) == len(context.passages):
        return context
    data = context.model_dump()
    data.update(passages=tuple(selected), status="ready" if selected else "insufficient_context",
                token_count=sum(counter.count(p.hit.text) for p in selected))
    return type(context).model_validate(data)


def validated_units(units, evidence, chunks):
    validator = KnowledgeUnitValidator()
    return tuple(unit for unit in units if unit.validation_status == "valid"
                 and validator.validate(unit, evidence, chunks).status == "valid")


def budget_prepared(prepared: PreparationOutput, chunks, request, limit: int):
    # Reuse the Core's scope selection, without changing its recommendation/math.
    scoped = TaskSpecificGenerator._units(prepared, request, chunks)
    refs = {ref.reference.evidence_id: ref for ref in prepared.evidence}
    valid = validated_units(scoped, tuple(ref.reference for ref in prepared.evidence), chunks)
    selected, seen, selected_refs, chunk_identities = [], set(), {}, {}
    chunk_lookup = {chunk.chunk_id: chunk for chunk in chunks}
    for unit in valid:
        identity = text_identity(unit.content)
        if identity in seen:
            continue
        if any(text_identity(chunk_lookup[cid].text) in chunk_identities
               and chunk_identities[text_identity(chunk_lookup[cid].text)] != cid for cid in unit.source_chunk_ids):
            continue
        needed = {eid: refs[eid] for eid in unit.evidence_ids}
        for wrapped in needed.values():
            EvidenceReferenceValidator().validate(wrapped.reference, chunks, document_id=request.document_id)
        trial = {**selected_refs, **needed}
        # Keep raw evidence for the unchanged semantic judge, but do not send the
        # entire containing chunk to generation. Include both in the hard budget.
        material = {"units": [compact_unit(u.model_dump(mode="json")) for u in (*selected, unit)],
                    "evidence": [{"evidence_id": wrapped.reference.evidence_id,
                                  "source_chunk_id": wrapped.reference.source_chunk_id,
                                  "quote": wrapped.reference.quote} for wrapped in trial.values()]}
        if token_upper_bound(material) > limit:
            continue
        selected.append(unit); selected_refs = trial; seen.add(identity)
        chunk_identities.update({text_identity(chunk_lookup[cid].text): cid for cid in unit.source_chunk_ids})
    if not selected or (request.kind == "mcq" and len(selected) < request.count):
        raise fail("context_budget_exceeded", "Validated context does not fit requested quantity", "provider_config")
    # A full-document summary/map cannot silently become a partial-document claim.
    if request.kind in {"summary", "mindmap"} and len(selected) != len(scoped):
        raise fail("context_budget_exceeded", "Narrow scope to fit complete context", "provider_config")
    data = prepared.model_dump()
    wanted = {u.knowledge_unit_id for u in selected}
    data.update(units=tuple(w for w in prepared.units if w.unit.knowledge_unit_id in wanted),
                evidence=tuple(selected_refs.values()))
    bounded = PreparationOutput.model_validate(data)
    ids = {cid for unit in selected for cid in unit.source_chunk_ids}
    return bounded, tuple(chunk for chunk in chunks if chunk.chunk_id in ids)

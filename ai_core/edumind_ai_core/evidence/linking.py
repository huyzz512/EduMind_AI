"""Verify quotes against chunks before evaluating whether they support a claim."""

import unicodedata
from collections.abc import Callable, Sequence
from typing import Literal

from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.contracts.knowledge import EvidenceDraft, EvidenceReference
from edumind_ai_core.contracts.source import SourceChunk, SourceSpan


def claim_key(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


class SourceChunkMatcher:
    def match(self, chunks: Sequence[SourceChunk], chunk_id: str, document_id: str) -> SourceChunk:
        matches = [chunk for chunk in chunks if chunk.chunk_id == chunk_id]
        if len(matches) != 1:
            raise fail("unknown_source_chunk", "Evidence must identify one known chunk", "evidence")
        chunk = matches[0]
        if chunk.document_id != document_id:
            raise fail("evidence_document_mismatch", "Evidence belongs to another document", "evidence")
        return chunk


class SourceSpanValidator:
    def validate(self, reference: EvidenceReference, chunk: SourceChunk) -> None:
        if reference.chunk_end > len(chunk.text) or chunk.text[reference.chunk_start:reference.chunk_end] != reference.quote:
            raise fail("invalid_evidence_quote", "Evidence quote does not match source offsets", "evidence")
        if reference.page_from < chunk.page_from or reference.page_to > chunk.page_to:
            raise fail("invalid_evidence_page", "Evidence page is outside the source chunk", "evidence")
        expected = self.slice_source_spans(chunk, reference.chunk_start, reference.chunk_end)
        if reference.source_spans != expected:
            raise fail("invalid_evidence_source_mapping", "Evidence source mapping does not match chunk provenance", "evidence")
        if expected:
            if reference.page_from != min(span.page_number for span in expected) or reference.page_to != max(span.page_number for span in expected):
                raise fail("invalid_evidence_page", "Evidence pages do not match source spans", "evidence")
        elif reference.page_from != chunk.page_from or reference.page_to != chunk.page_to:
            raise fail("invalid_evidence_page", "Unmapped evidence must retain the chunk's page range", "evidence")

    @staticmethod
    def slice_source_spans(chunk: SourceChunk, start: int, end: int) -> tuple[SourceSpan, ...]:
        result = []
        for span in chunk.source_spans:
            left, right = max(start, span.chunk_start), min(end, span.chunk_end)
            if left >= right:
                continue
            exact = span.mapping_status == "exact" and span.raw_start is not None and span.raw_end - span.raw_start == span.chunk_end - span.chunk_start
            result.append(SourceSpan(
                block_id=span.block_id, page_number=span.page_number,
                chunk_start=left, chunk_end=right,
                raw_start=span.raw_start + left - span.chunk_start if exact else None,
                raw_end=span.raw_start + right - span.chunk_start if exact else None,
                mapping_status="exact" if exact else "unknown",
            ))
        return tuple(result)


class EvidenceReferenceValidator:
    def validate(self, reference: EvidenceReference, chunks: Sequence[SourceChunk], *, document_id: str | None = None) -> SourceChunk:
        if document_id is not None and reference.document_id != document_id:
            raise fail("evidence_document_mismatch", "Evidence and knowledge document differ", "evidence")
        chunk = SourceChunkMatcher().match(chunks, reference.source_chunk_id, reference.document_id)
        if reference.reference_status != "valid_reference":
            raise fail("invalid_evidence_reference", "Evidence reference was marked invalid", "evidence")
        SourceSpanValidator().validate(reference, chunk)
        return chunk


class EvidenceConsistencyChecker:
    def __init__(self, evaluator: Callable[[str, str], Literal["supported", "unsupported", "uncertain"]] | None = None):
        self.evaluator = evaluator

    def assess(self, claim: str, quote: str) -> tuple[str, str, str]:
        if claim_key(claim) == claim_key(quote):
            return "supported_claim", "relevant_evidence", "exact_extractive"
        if self.evaluator:
            status = self.evaluator(claim, quote)
            if status not in {"supported", "unsupported", "uncertain"}:
                raise ValueError("Evaluator returned an unknown claim status")
            return f"{status}_claim", "relevant_evidence" if status == "supported" else "uncertain_evidence", "independent_evaluator"
        return "uncertain_claim", "uncertain_evidence", "not_evaluated"


class EvidenceLinker:
    def __init__(self, checker: EvidenceConsistencyChecker | None = None):
        self.checker = checker or EvidenceConsistencyChecker()

    def link(self, draft: EvidenceDraft, claim: str, chunks: Sequence[SourceChunk], *, document_id: str) -> EvidenceReference:
        if draft.document_id != document_id:
            raise fail("evidence_document_mismatch", "Evidence and claim documents differ", "evidence")
        chunk = SourceChunkMatcher().match(chunks, draft.source_chunk_id, document_id)
        start, end = draft.chunk_start, draft.chunk_end
        if end > len(chunk.text) or chunk.text[start:end] != draft.quote:
            # Character arithmetic is error-prone for providers. Realign only when
            # the exact verbatim quote has one unambiguous position in this chunk.
            # Repeated or absent quotes still fail closed in the validator below.
            first = chunk.text.find(draft.quote)
            second = chunk.text.find(draft.quote, first + 1) if first >= 0 else -1
            if first >= 0 and second < 0:
                start, end = first, first + len(draft.quote)
        spans = SourceSpanValidator.slice_source_spans(chunk, start, end)
        status, relevance, method = self.checker.assess(claim, draft.quote)
        reference = EvidenceReference(
            evidence_id=draft.evidence_id, document_id=document_id, source_chunk_id=chunk.chunk_id,
            quote=draft.quote, chunk_start=start, chunk_end=end,
            page_from=min(span.page_number for span in spans) if spans else chunk.page_from,
            page_to=max(span.page_number for span in spans) if spans else chunk.page_to,
            source_spans=spans, reference_status="valid_reference", relevance=relevance,
            claim_status=status, support_method=method,
        )
        EvidenceReferenceValidator().validate(reference, chunks, document_id=document_id)
        return reference

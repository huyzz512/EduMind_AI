"""Human gold never derives its authority from a model's confidence or output."""

from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from ..contracts.base import ContractModel, Identifier, NonEmptyStr, PositiveInt, SHA256


class GoldEvidence(ContractModel):
    source_document: Identifier
    source_page: PositiveInt
    source_sha256: SHA256
    quote: NonEmptyStr
    source_chunk_id: Identifier | None = None


class GoldRecord(ContractModel):
    record_id: Identifier
    record_type: Literal["flashcard", "mcq", "qa_evidence", "concept"]
    source_document: Identifier
    source_page: PositiveInt
    concept_id: Identifier
    query: NonEmptyStr
    reference_answer: NonEmptyStr
    evidence: tuple[GoldEvidence, ...]
    split: Literal["development", "test"]
    annotation_status: Literal["draft", "developer_fixture", "human_reviewed"]
    annotator_ref: Identifier | None = None
    reviewed_at: AwareDatetime | None = None
    options: dict[str, NonEmptyStr] | None = None
    correct_option_id: Identifier | None = None
    relevant_chunk_ids: tuple[Identifier, ...] = ()
    relevant_chunks_by_method: dict[str, tuple[Identifier, ...]] = Field(default_factory=dict)
    relevance_labels_complete: StrictBool = False

    @model_validator(mode="after")
    def check_annotation(self) -> "GoldRecord":
        if not self.evidence:
            raise ValueError("Gold records need source evidence")
        if not any(e.source_document == self.source_document and e.source_page == self.source_page for e in self.evidence):
            raise ValueError("Gold source page must be represented in evidence")
        if self.annotation_status == "human_reviewed" and (not self.annotator_ref or not self.reviewed_at):
            raise ValueError("Human review requires an annotator and timestamp")
        if self.record_type == "mcq":
            if not self.options or len(self.options) < 2 or self.correct_option_id not in self.options:
                raise ValueError("Gold MCQ needs options and one correct option")
            normalized = [" ".join(v.casefold().split()) for v in self.options.values()]
            if len(normalized) != len(set(normalized)):
                raise ValueError("Gold MCQ options must be distinct")
            if self.options[self.correct_option_id] != self.reference_answer:
                raise ValueError("Reference answer must match the correct option text")
        elif self.options is not None or self.correct_option_id is not None:
            raise ValueError("Only MCQ records carry options")
        if len(self.relevant_chunk_ids) != len(set(self.relevant_chunk_ids)):
            raise ValueError("Relevance IDs must be unique")
        if any(len(ids) != len(set(ids)) for ids in self.relevant_chunks_by_method.values()):
            raise ValueError("Method relevance IDs must be unique")
        return self


class GoldDataset(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    dataset_version: NonEmptyStr
    rubric_version: NonEmptyStr
    provenance: Literal["developer_fixture", "human_annotated"]
    records: tuple[GoldRecord, ...]

    @model_validator(mode="after")
    def check_records_and_leakage(self) -> "GoldDataset":
        ids = [r.record_id for r in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError("Gold record IDs must be unique")
        groups: dict[str, set[str]] = {}
        hashes: dict[str, str] = {}
        for record in self.records:
            if self.provenance == "human_annotated" and record.annotation_status != "human_reviewed":
                raise ValueError("Human gold requires reviewed records")
            if self.provenance == "developer_fixture" and record.annotation_status == "human_reviewed":
                raise ValueError("Do not relabel a fixture as human annotation")
            for evidence in record.evidence:
                previous = hashes.setdefault(evidence.source_document, evidence.source_sha256)
                if previous != evidence.source_sha256:
                    raise ValueError("Gold references conflicting hashes for one document")
                for key in ("doc:" + evidence.source_document, "sha:" + evidence.source_sha256):
                    groups.setdefault(key, set()).add(record.split)
        if any(len(splits) > 1 for splits in groups.values()):
            raise ValueError("Gold document/hash leakage across development/test")
        return self


def validate_gold_sources(dataset: GoldDataset, parsed_documents) -> dict[str, tuple[str, ...]]:
    """Audit exact quotes against immutable parsed pages; never manufacture gold."""
    documents = {doc.document_id: doc for doc in parsed_documents}
    if len(documents) != len(parsed_documents):
        raise ValueError("Parsed gold sources must have unique document IDs")
    findings = {}
    for record in dataset.records:
        issues = []
        for evidence in record.evidence:
            source = documents.get(evidence.source_document)
            if source is None:
                issues.append("source_document_missing")
            elif source.dataset_version != dataset.dataset_version or source.sha256 != evidence.source_sha256:
                issues.append("source_version_or_hash_mismatch")
            elif evidence.source_page > source.page_count:
                issues.append("source_page_out_of_range")
            elif evidence.quote not in source.pages[evidence.source_page - 1].raw_text:
                issues.append("gold_quote_not_found_at_source_page")
        findings[record.record_id] = tuple(dict.fromkeys(issues))
    return findings


class HumanEvaluationRecord(ContractModel):
    artifact_id: Identifier
    gold_record_id: Identifier
    correctness: Literal["correct", "incorrect", "uncertain"]
    grounding: Literal["supported", "unsupported", "uncertain"]
    annotation_status: Literal["draft", "human_reviewed", "developer_fixture"]
    annotator_ref: Identifier | None = None
    reviewed_at: AwareDatetime | None = None
    rubric_version: NonEmptyStr
    concept_ids: tuple[Identifier, ...] = ()
    prediction_sha256: SHA256 | None = None

    @model_validator(mode="after")
    def reviewed_identity(self) -> "HumanEvaluationRecord":
        if self.annotation_status == "human_reviewed" and (not self.annotator_ref or not self.reviewed_at):
            raise ValueError("Human evaluation requires reviewer identity and timestamp")
        return self

"""Build a private QA review packet from explicitly owner-scoped saved runs."""
from sqlalchemy import select
from app.db.models import SourceChunk,Document,DocumentAIState,EvidenceReferenceV2
from app.services.retrieval_pg import chunk_from_db
from edumind_ai_core.v2.contracts import V2Evidence
from edumind_ai_core.v2.qa_evaluation import QAReviewCase,RetrievalSnapshot,RetrievalIdentity
from typing import Literal
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from app.db.models import ContentReview, LearningArtifact
from app.services.content_review import revision, to_human_evaluation_record
from app.services.quality_review import verified_review_sources
from edumind_ai_core.contracts.content import LearningContentCandidate
from edumind_ai_core.evaluation.gold import HumanEvaluationRecord
from edumind_ai_core.v2.qa_evaluation import fingerprint


class ContentReviewBinding(BaseModel):
    """Explicit gold crosswalk/annotations, supplied to the private operator export."""
    model_config = ConfigDict(extra="forbid")
    review_id: str = Field(min_length=1, max_length=64)
    gold_record_id: str = Field(min_length=1)
    rubric_version: str = Field(min_length=1)
    annotation_status: Literal["draft", "human_reviewed", "developer_fixture"] = "draft"
    correctness: Literal["correct", "incorrect", "uncertain"] = "uncertain"
    grounding: Literal["supported", "unsupported", "uncertain"] = "uncertain"
    annotator_ref: str | None = None
    reviewed_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def explicit_human_labels(self):
        if self.annotation_status == "human_reviewed" and (
                not {"correctness", "grounding"}.issubset(self.model_fields_set)
                or not self.annotator_ref or self.reviewed_at is None):
            raise ValueError("Human labels, annotation author and timestamp must be explicit")
        return self


def export_content_reviews(db, *, owner_id, document_ids, bindings) -> tuple[HumanEvaluationRecord, ...]:
    """Export V1 feedback beside QA packets, never attach it to an unrelated V2 answer.

    A content_review currently refers to a learning_artifact, not a QA run. Keep the
    original artifact ID/fingerprint and require a gold-record crosswalk. Core's V1
    HumanEvaluationRecord and V2 QAReviewBundle remain distinct contracts.
    """
    if not owner_id or len(bindings) > 1000:
        raise ValueError("Explicit owner and at most 1000 review bindings are required")
    parsed = [ContentReviewBinding.model_validate(value) for value in bindings]
    if len({item.review_id for item in parsed}) != len(parsed):
        raise ValueError("Duplicate content review binding")
    rows = db.execute(select(ContentReview, LearningArtifact, Document)
        .join(LearningArtifact, LearningArtifact.id == ContentReview.artifact_id)
        .join(Document, Document.id == ContentReview.document_id)
        .where(Document.owner_id == owner_id, Document.id.in_(set(document_ids)),
               LearningArtifact.document_id == Document.id,
               ContentReview.id.in_([item.review_id for item in parsed]))).all() if parsed else []
    by_id = {row.id: (row, artifact, document) for row, artifact, document in rows}
    result = []
    for item in parsed:
        if item.review_id not in by_id:
            raise ValueError("Content review is missing or outside export owner/document scope")
        row, artifact, document = by_id[item.review_id]
        if row.source_revision != document.sha256 or row.target_revision != revision(document, artifact):
            raise ValueError("Content review source or prediction is stale")
        candidate = LearningContentCandidate.model_validate(artifact.candidate_json)
        if candidate.artifact_type not in {"flashcard", "mcq"}:
            raise ValueError("Unsupported content review target")
        if item.annotation_status == "human_reviewed" and (
                artifact.mode != "real_model" or not verified_review_sources(db, document, artifact)):
            raise ValueError("Human benchmark labels require current real-model evidence")
        record = to_human_evaluation_record(row, artifact_id=candidate.artifact_id,
            gold_record_id=item.gold_record_id, prediction_sha256=fingerprint(candidate),
            rubric_version=item.rubric_version, concept_ids=candidate.concept_ids,
            correctness=item.correctness, grounding=item.grounding,
            annotation_status=item.annotation_status, annotator_ref=item.annotator_ref,
            annotation_reviewed_at=item.reviewed_at)
        result.append(record)
    keys = [(record.artifact_id, record.gold_record_id, record.annotator_ref) for record in result]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate artifact/gold/annotator labels; resolve conflicting proposals first")
    return tuple(result)


def qa_review_case(db,run,job,document,output,*,case_id,split,prediction_sha256):
    state=db.get(DocumentAIState,run.state_id) if run.state_id else None
    if state is None or state.document_id!=document.id or state.document_hash!=document.sha256 or state.status!="ready":
        raise ValueError("QA preparation is stale")
    chunks=tuple(chunk_from_db(row) for row in db.scalars(select(SourceChunk).join(Document).where(
        Document.id==document.id,Document.owner_id==job.owner_id,Document.sha256==document.sha256)
        .order_by(SourceChunk.chunk_index,SourceChunk.id).limit(33)))
    evidence=tuple(V2Evidence.model_validate(row.payload_json) for row in db.scalars(
        select(EvidenceReferenceV2).where(EvidenceReferenceV2.state_id==state.id).order_by(EvidenceReferenceV2.evidence_id)))
    trace=(run.validation_json or {}).get("retrieval") or {}
    retrieval=None
    if trace.get("trace_version")=="qa-retrieval-2" and trace.get("candidate_pool_complete") is True:
        if (trace.get("source_revision")!=document.sha256
            or trace.get("source_chunk_hashes")!={c.chunk_id:c.content_sha256 for c in chunks}):
            raise ValueError("QA source snapshot changed")
        identity=RetrievalIdentity.model_validate({key:trace.get(key) for key in RetrievalIdentity.model_fields})
        retrieval=RetrievalSnapshot(identity=identity,candidates=trace["candidates"],
            selected_chunk_ids=tuple(p["chunk_id"] for p in trace["passages"]),top_k=trace["top_k"],
            token_budget=trace["token_budget"],min_relevance=trace["min_relevance"])
    generation=job.request_json.get("generation") or {}
    return QAReviewCase(case_id=case_id,document_id=document.id,document_sha256=document.sha256,
        document_name=document.original_filename,language=generation.get("language","vi"),split=split,
        question=generation["query"],source_chunks=chunks,evidence=evidence,artifact=output.artifact,
        validation=output.validation,prediction_sha256=prediction_sha256,retrieval=retrieval)

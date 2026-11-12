"""Build a private QA review packet from explicitly owner-scoped saved runs."""
from sqlalchemy import select
from app.db.models import SourceChunk,Document,DocumentAIState,EvidenceReferenceV2
from app.services.retrieval_pg import chunk_from_db
from edumind_ai_core.v2.contracts import V2Evidence
from edumind_ai_core.v2.qa_evaluation import QAReviewCase,RetrievalSnapshot,RetrievalIdentity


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

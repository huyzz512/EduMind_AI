"""Index/search endpoints. Ownership is checked BEFORE accessing embedding storage."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from edumind_ai_core.contracts.retrieval import VectorRecord
from edumind_ai_core.retrieval.service import RetrievalService, SourceAwareRAGService

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.models import Document, SourceChunk, User
from app.db.session import get_db
from app.schemas.retrieval import IndexResponse, SearchRequest, SearchResponse
from app.services.embedding_provider import get_embedding_service
from app.services.retrieval_pg import PGVectorStore, chunk_from_db

router = APIRouter(prefix="/retrieval", tags=["Retrieval / RAG Context"])


def _owned_document(db: Session, user_id: str, document_id: str) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user_id))
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.post("/documents/{document_id}/index", response_model=IndexResponse)
def index_document(
    document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IndexResponse:
    doc = _owned_document(db, user.id, document_id)
    if doc.status != "processed":
        raise HTTPException(status_code=409, detail="Document must finish PDF processing before indexing")
    rows = list(db.scalars(select(SourceChunk).where(SourceChunk.document_id == document_id).order_by(SourceChunk.chunk_index)))
    if not rows:
        raise HTTPException(status_code=409, detail="Document has no source chunks")

    embedder = get_embedding_service(settings)
    metadata = embedder.get_model_metadata()
    store = PGVectorStore(db, metadata, test_mode=settings.environment == "test")
    ids = [row.id for row in rows]
    count = store.count_existing(ids)
    if count == len(rows):
        return IndexResponse(document_id=document_id, status="already_indexed",
                             chunks_indexed=0, embedding_mode=metadata.mode, index_key=store.index_key)
    if count:
        raise HTTPException(status_code=409, detail="Partial index exists; manual repair required")
    try:
        # Pass original PDF provenance to Huy's AI Core; batch encodes chunks.
        records = [VectorRecord(chunk=chunk_from_db(row)) for row in rows]
        vectors = embedder.embed_batch([record.chunk.text for record in records])
        store.add_embeddings(records, vectors, metadata)
        db.commit()
    except (ValueError, IntegrityError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Embedding indexing rejected due to data or model mismatch") from exc
    except (RuntimeError, OSError) as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Embedding model is temporarily unavailable") from exc
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Unable to save vectors") from None

    return IndexResponse(document_id=document_id, status="indexed",
                         chunks_indexed=len(rows), embedding_mode=metadata.mode, index_key=store.index_key)


@router.post("/search", response_model=SearchResponse)
def search_documents(
    data: SearchRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SearchResponse:
    # Do not leak whether a foreign/private document exists.
    requested = set(data.document_ids)
    accessible = set(db.scalars(select(Document.id).where(
        Document.owner_id == user.id, Document.id.in_(requested), Document.status == "processed"
    )).all())
    if len(accessible) != len(requested):
        raise HTTPException(status_code=404, detail="Document not found or not processed")
    embedder = get_embedding_service(settings)
    metadata = embedder.get_model_metadata()
    store = PGVectorStore(db, metadata, test_mode=settings.environment == "test")
    rag = SourceAwareRAGService(RetrievalService(embedder, store))
    try:
        context = rag.retrieve(
            data.query, allowed_document_ids=sorted(accessible),
            document_ids=sorted(accessible), top_k=data.top_k,
            token_budget=data.token_budget, min_similarity=data.min_similarity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid retrieval data or source provenance") from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=503, detail="Embedding model unavailable") from exc
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Vector query failed") from None
    return SearchResponse(context=context, embedding_mode=metadata.mode)

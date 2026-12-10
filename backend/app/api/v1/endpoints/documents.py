"""Private PDF upload & status APIs. All database reads are filtered by owner_id."""
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Callable
from uuid import uuid4
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select, delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.models import AIJobV2, Document, DocumentPage, ProcessingJob, SourceChunk, User
from app.db.models.common import new_id
from app.db.session import get_db, get_session_factory
from app.schemas.documents import (
    ChunkResponse, DocumentResponse, JobResponse, PageResponse, UploadResponse,
)
from app.services.pdf_processing import process_document_job
from app.services.document_quality import document_quality_report
from app.services.storage import (document_path, sanitized_filename, storage_reference,
                                  stage_document_deletion, delete_document_file)

router = APIRouter(prefix="/documents", tags=["Documents"])


def _owned_document(db: Session, owner_id: str, document_id: str) -> Document:
    # 404 for both nonexistent and someone else's ID: avoids information leak.
    document = db.scalar(select(Document).where(
        Document.id == document_id, Document.owner_id == owner_id
    ))
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.get("/{document_id}/quality")
def quality_report(document_id: str, user: Annotated[User, Depends(get_current_user)],
                   db: Annotated[Session, Depends(get_db)]) -> dict:
    return document_quality_report(db, _owned_document(db, user.id, document_id))


@router.delete("/{document_id}", status_code=204)
def remove_document(document_id: str, user: Annotated[User, Depends(get_current_user)],
                    db: Annotated[Session, Depends(get_db)],
                    settings: Annotated[Settings, Depends(get_settings)]) -> None:
    _owned_document(db, user.id, document_id)
    # Enqueue operations take this owner lock too. Fence worker claims before the
    # document lock (workers take job -> document); never delete a live job's file.
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    for model in (ProcessingJob, AIJobV2):
        jobs = db.scalars(select(model).where(model.document_id == document_id)
                          .order_by(model.id).with_for_update()
                          .execution_options(populate_existing=True)).all()
        if any(job.status in {"queued", "running"} for job in jobs):
            raise HTTPException(status_code=409, detail="Wait for active document jobs before deleting")
    db.scalar(select(Document).where(Document.id == document_id).with_for_update())
    try:
        source, staged = stage_document_deletion(settings, owner_id=user.id, document_id=document_id)
    except (OSError, ValueError):
        raise HTTPException(status_code=503, detail="Document storage is unavailable") from None
    try:
        db.execute(delete(Document).where(Document.id == document_id, Document.owner_id == user.id))
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        if staged is not None:
            staged.replace(source)
        raise
    try:
        delete_document_file(staged)
    except OSError:
        # Private quarantine is inaccessible through /file. Operator can retry
        # unlinking .*.delete-*; never log absolute storage paths or PDF content.
        logging.getLogger("edumind.access").error("document_quarantine_cleanup_pending")


@router.post("/upload", response_model=UploadResponse, status_code=202)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(description="PDF (max 15 MiB by default)")],
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    worker_sessions: Annotated[Callable[[], Session], Depends(get_session_factory)],
) -> UploadResponse:
    try:
        display_name = sanitized_filename(file.filename)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid PDF filename") from None

    # IDs are UUID hex from backend; never trust the original upload filename for disk paths.
    document_id = new_id()
    target = document_path(settings, owner_id=user.id, document_id=document_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.parent / f"{document_id}.{uuid4().hex}.upload"
    digest = sha256()
    total = 0
    signature = b""
    try:
        # Stream in bounded chunks to avoid loading entire uploads into RAM.
        with staging.open("xb") as handle:
            while True:
                part = await file.read(1024 * 1024)
                if not part:
                    break
                total += len(part)
                if total > settings.max_upload_bytes:
                    raise HTTPException(status_code=413, detail="PDF exceeds upload size limit")
                if len(signature) < 1024:
                    signature += part[:1024 - len(signature)]
                digest.update(part)
                handle.write(part)
        if not total or b"%PDF-" not in signature:
            raise HTTPException(status_code=415, detail="File is not a PDF")

        # Serialize uploads by owner before checking the hash. This also works
        # on existing databases containing historical duplicate documents.
        db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        old = db.scalar(select(Document).where(
            Document.owner_id == user.id, Document.sha256 == digest.hexdigest()
        ).order_by(Document.created_at.desc(), Document.id.desc()))
        if old is not None:
            job = db.scalar(select(ProcessingJob).where(
                ProcessingJob.document_id == old.id
            ).order_by(ProcessingJob.created_at.desc()))
            if job is not None:
                return UploadResponse(document_id=old.id, job_id=job.id,
                                      status=job.status, duplicate=True)

        # Atomic rename ensures worker never reads a partially written PDF.
        staging.replace(target)
        document = Document(
            id=document_id,
            owner_id=user.id,
            original_filename=display_name,
            storage_ref=storage_reference(owner_id=user.id, document_id=document_id),
            sha256=digest.hexdigest(),
            dataset_version="pilot-v1",  # Shared contract; agree version with Huy.
            status="uploaded",
        )
        job = ProcessingJob(id=new_id(), document_id=document_id,
                            status="queued", stage="waiting", diagnostics={})
        db.add_all([document, job])
        try:
            db.commit()  # Persist both document and job before worker starts.
        except SQLAlchemyError:
            db.rollback()
            target.unlink(missing_ok=True)
            raise HTTPException(status_code=503, detail="Unable to save upload metadata") from None

        if settings.pdf_background_tasks_enabled:
            background_tasks.add_task(process_document_job, job.id, worker_sessions, settings)
        return UploadResponse(document_id=document_id, job_id=job.id,
                              status="queued", duplicate=False)
    finally:
        await file.close()
        staging.unlink(missing_ok=True)


@router.get("", response_model=list[DocumentResponse])
def list_my_documents(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[Document]:
    return list(db.scalars(select(Document).where(
        Document.owner_id == user.id
    ).order_by(Document.created_at.desc())))


@router.get("/{document_id}", response_model=DocumentResponse)
def get_my_document(
    document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Document:
    return _owned_document(db, user.id, document_id)


@router.get("/{document_id}/jobs/{job_id}", response_model=JobResponse)
def get_job(
    document_id: str,
    job_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ProcessingJob:
    _owned_document(db, user.id, document_id)
    job = db.scalar(select(ProcessingJob).where(
        ProcessingJob.id == job_id, ProcessingJob.document_id == document_id
    ))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{document_id}/pages", response_model=list[PageResponse])
def get_document_pages(
    document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DocumentPage]:
    _owned_document(db, user.id, document_id)
    return list(db.scalars(select(DocumentPage).where(
        DocumentPage.document_id == document_id
    ).order_by(DocumentPage.page_number)))


@router.get("/{document_id}/chunks", response_model=list[ChunkResponse])
def get_document_chunks(
    document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[SourceChunk]:
    _owned_document(db, user.id, document_id)
    return list(db.scalars(select(SourceChunk).where(
        SourceChunk.document_id == document_id
    ).order_by(SourceChunk.chunk_index)))


@router.get("/{document_id}/file")
def view_private_pdf(
    document_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    """Stream the original PDF to its owner, never expose an anonymous static upload URL."""
    document = _owned_document(db, user.id, document_id)
    pdf_path = document_path(settings, owner_id=user.id, document_id=document.id)
    if not pdf_path.is_file():
        raise HTTPException(status_code=404, detail="Original PDF is unavailable")
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=document.original_filename,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )

"""AI Core adapter: process an authorized, materialized local PDF outside the HTTP request.

Jobs are claimed from PostgreSQL with leases; HTTP BackgroundTasks is only an optional fast-start.
"""
from datetime import datetime, timedelta, timezone
import logging
import threading
from pathlib import Path
from typing import Callable

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.documents import DocumentReference
from edumind_ai_core.parsing.interfaces import ParserError
from edumind_ai_core.pipeline import PDFPipeline

from app.core.config import Settings
from app.db.models import Document, DocumentPage, ProcessingJob, SourceChunk
from app.services.storage import document_path
from app.services.text_display import sanitize_extracted_text
from app.services.pdf_jobs import claim_pdf, heartbeat_pdf, live_pdf_job

# Configured as privacy-safe JSON log by Step 11, no PDF text or stack traces.
logger = logging.getLogger("edumind.access")


def process_document_job(
    job_id: str,
    session_factory: Callable[[], Session],
    settings: Settings,
    *, lease_token: str | None = None,
) -> bool:
    """Called after upload response. Each invocation uses its own DB Session.

    Parser exceptions become a readable job status; raw document text and file paths
    are never stored in error messages.
    """
    if lease_token is None:
        with session_factory() as db:
            claim = claim_pdf(db, lease_seconds=settings.pdf_lease_seconds, job_id=job_id)
        if claim is None:
            return False
        _, lease_token = claim
    with session_factory() as db:
        job = live_pdf_job(db, job_id, lease_token)
        if job is None:
            return False
        document = db.get(Document, job.document_id)
        if document is None:
            return False
        logger.info("pdf_processing_started", extra={"safe_fields": {"job_id": job_id, "stage": "parsing"}})
        # Copy IDs/metadata before closing the session, not a user-supplied path.
        owner_id, document_id = document.owner_id, document.id
        sha256_hex = document.sha256
        dataset_version = document.dataset_version
        filename, source_ref = document.original_filename, document.storage_ref

    stop = threading.Event()

    def maintain_lease():
        while not stop.wait(max(5, settings.pdf_lease_seconds // 3)):
            try:
                with session_factory() as db:
                    if not heartbeat_pdf(db, job_id, lease_token, lease_seconds=settings.pdf_lease_seconds):
                        return
            except Exception:
                logger.warning("pdf_heartbeat_failed")

    thread = threading.Thread(target=maintain_lease, name="pdf-lease", daemon=True)
    thread.start()
    try:
        # AI Core uses one-based page numbers and verifies SHA256 against the bytes.
        reference = DocumentReference(
            document_id=document_id,
            source_ref=source_ref,
            sha256=sha256_hex,
            dataset_version=dataset_version,
            title=filename,
        )
        source: Path = document_path(settings, owner_id=owner_id, document_id=document_id)
        config = AIConfig(max_document_bytes=settings.max_upload_bytes, ocr_enabled=False)
        result = PDFPipeline(config=config).run(source, reference=reference)

        with session_factory() as db:
            job = live_pdf_job(db, job_id, lease_token, lock=True)
            document = db.scalar(select(Document).where(
                Document.id == document_id, Document.owner_id == owner_id,
                Document.sha256 == sha256_hex).with_for_update())
            if job is None or document is None:
                return True

            # Persist raw and cleaned pages separately to retain provenance.
            for parsed, cleaned in zip(result.parsed_document.pages, result.cleaned_document.pages):
                db.add(DocumentPage(
                    document_id=document_id,
                    page_number=parsed.page_number,
                    raw_text=parsed.raw_text,
                    cleaned_text=cleaned.cleaned_text,
                    needs_ocr=parsed.needs_ocr,
                    parser_version=result.parsed_document.parser_version,
                    diagnostics={
                        "display_text": sanitize_extracted_text(cleaned.cleaned_text or parsed.raw_text),
                        "warnings": list(parsed.warnings),
                        "cleaning_warnings": sorted({*cleaned.warnings, *(warning for block in cleaned.blocks for warning in block.warnings)}),
                        "cleaning_change_count": sum(block.raw_text != block.cleaned_text for block in cleaned.blocks),
                        "extraction_method": parsed.extraction_method,
                    },
                ))

            for chunk in result.chunks:
                # Keep the original AI chunk ID and source offsets. Do not regenerate.
                db.add(SourceChunk(
                    id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    text=chunk.text,
                    heading=chunk.heading,
                    section=chunk.section,
                    page_from=chunk.page_from,
                    page_to=chunk.page_to,
                    chunk_index=chunk.chunk_index,
                    source_block_ids=list(chunk.source_block_ids),
                    source_spans=[span.model_dump(mode="json") for span in chunk.source_spans],
                    token_count=chunk.token_count,
                    content_sha256=chunk.content_sha256,
                    dataset_version=chunk.dataset_version,
                    pipeline_version=chunk.pipeline_version,
                    parser_version=chunk.parser_version,
                    chunker_version=chunk.chunker_version,
                    tokenizer_version=chunk.tokenizer_version,
                ))

            document.page_count = result.parsed_document.page_count
            if result.parsed_document.status == "needs_ocr":
                document.status = "needs_ocr"
                job.status = "needs_ocr"
                job.stage = "ocr_required"
            else:
                document.status = "processed"
                job.status = "completed"
                job.stage = "done"
            job.diagnostics = {
                "manual_retry_count": job.diagnostics.get("manual_retry_count", 0),
                "pages": result.parsed_document.page_count,
                "chunks": len(result.chunks),
                "warnings": list(result.parsed_document.warnings),
                "cleaning_report": {
                    "cleaner_version": result.cleaned_document.cleaner_version,
                    "noise_suggestions": len(result.cleaned_document.noise_suggestions),
                    "duplicate_paragraphs": len(result.cleaned_document.duplicate_paragraphs),
                    "verified_removed_blocks": len(result.cleaned_document.verified_removed_block_ids),
                },
            }
            job.finished_at = datetime.now(timezone.utc)
            job.lease_token = job.lease_until = None
            db.commit()  # Pages, chunks, document and job transition are ONE transaction.
            logger.info("pdf_processing_finished", extra={"safe_fields": {
                "job_id": job_id, "stage": job.stage,
                "page_count": result.parsed_document.page_count, "chunk_count": len(result.chunks),
            }})

    except Exception as exc:
        # Convert known parser errors to stable codes, never echo internal errors
        # or PDF content into DB, HTTP response, or logs.
        code = exc.code.value if isinstance(exc, ParserError) else "processing_error"
        with session_factory() as db:
            job = live_pdf_job(db, job_id, lease_token, lock=True)
            document = db.get(Document, document_id)
            if job is not None and document is not None:
                retryable = isinstance(exc, (OSError, TimeoutError, SQLAlchemyError)) and not isinstance(exc, ParserError)
                retry = retryable and job.attempt_count < job.max_attempts
                job.status = "queued" if retry else "failed"
                job.stage = "retry_scheduled" if retry else "failed"
                job.error_code = code
                job.error_message = "PDF processing failed; see error_code"
                moment = datetime.now(timezone.utc)
                job.finished_at = None if retry else moment
                job.next_attempt_at = moment + timedelta(seconds=min(120, 2 ** job.attempt_count))
                job.lease_token = job.lease_until = None
                document.status = "processing" if retry else "failed"
                db.commit()
                logger.warning("pdf_processing_failed", extra={"safe_fields": {
                    "job_id": job_id, "stage": "failed", "error_code": code,
                }})
    finally:
        stop.set()
        thread.join(timeout=2)
    return True

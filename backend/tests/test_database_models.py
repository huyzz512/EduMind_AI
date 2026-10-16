"""Dùng SQLite in-memory; không ghi vào PostgreSQL thật của người dùng."""
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import User, Document, DocumentPage, SourceChunk, ProcessingJob


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    @event.listens_for(engine, "connect")
    def enforce_fk(dbapi_connection, _connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)  # Chỉ ở UNIT TEST! Không dùng trên PostgreSQL thật.
    try:
        yield engine
    finally:
        engine.dispose()


def test_create_user_document_page_chunk_job(engine):
    with Session(engine) as session:
        user = User(email="student@example.test", full_name="Hoc sinh", password_hash="$test-only-not-a-real-password")
        session.add(user)
        session.flush()

        doc = Document(owner_id=user.id, original_filename="demo.pdf", storage_ref="storage:demo.pdf", sha256="a" * 64)
        session.add(doc)
        session.flush()

        page = DocumentPage(document_id=doc.id, page_number=1, raw_text="Hello PDF", diagnostics={})
        chunk = SourceChunk(
            id="chunk-demo", document_id=doc.id, text="Hello PDF", page_from=1, page_to=1,
            chunk_index=0, source_block_ids=["block-1"], source_spans=[],
            pipeline_version="0.1.0", parser_version="test-v1", chunker_version="test-v1", tokenizer_version="whitespace-v1",
        )
        job = ProcessingJob(document_id=doc.id, diagnostics={})
        session.add_all([page, chunk, job])
        session.commit()
        assert session.scalar(select(Document).where(Document.id == doc.id)) is not None
        assert session.scalar(select(DocumentPage).where(DocumentPage.document_id == doc.id)).page_number == 1
        assert session.scalar(select(SourceChunk).where(SourceChunk.document_id == doc.id)).id == "chunk-demo"
        assert session.scalar(select(ProcessingJob).where(ProcessingJob.document_id == doc.id)).status == "queued"


def test_no_duplicate_page_number(engine):
    with Session(engine) as session:
        user = User(email="unique@example.test", full_name="Demo", password_hash="not-a-password")
        session.add(user)
        session.flush()
        doc = Document(owner_id=user.id, original_filename="x.pdf", storage_ref="storage:x", sha256="b" * 64)
        session.add(doc)
        session.flush()
        session.add_all([
            DocumentPage(document_id=doc.id, page_number=1, raw_text="A", diagnostics={}),
            DocumentPage(document_id=doc.id, page_number=1, raw_text="B", diagnostics={}),
        ])
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_foreign_key_rejects_orphan_page(engine):
    with Session(engine) as session:
        session.add(DocumentPage(document_id="missing-doc", page_number=1, raw_text="", diagnostics={}))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_deleting_document_cascades_to_pages(engine):
    with Session(engine) as session:
        user = User(email="delete@example.test", full_name="Demo", password_hash="not-a-password")
        session.add(user)
        session.flush()
        doc = Document(owner_id=user.id, original_filename="x.pdf", storage_ref="storage:x", sha256="c" * 64)
        session.add(doc)
        session.flush()
        session.add(DocumentPage(document_id=doc.id, page_number=1, raw_text="A", diagnostics={}))
        session.commit()
        doc_id = doc.id
        session.delete(doc)
        session.commit()
        assert session.scalar(select(DocumentPage).where(DocumentPage.document_id == doc_id)) is None

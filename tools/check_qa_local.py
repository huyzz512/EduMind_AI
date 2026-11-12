"""Opt-in real local QA retrieval smoke check with disposable synthetic PostgreSQL tables.

No OpenAI calls. All database work is inside an outer transaction rolled back on
exit (including schema DDL). Never reads or changes existing application tables.
Run in the v2-worker image with mounted local models and its database environment.
"""
from hashlib import sha256
import json
import os
from time import perf_counter
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import Base
from app.db.models import User, Document, SourceChunk
from app.db.models.chunk_embedding import ChunkEmbedding
from app.services.retrieval_pg import PGVectorStore, chunk_from_db
from app.services.v2_qa import warm_qa_models, ensure_qa_index
from app.services.v2_retrieval_acl import PGScopedDenseSearcher, PGScopedLexicalSearcher
from edumind_ai_core.v2.retrieval import HybridRetriever


class SyntheticCounter:
    # Explicitly labelled engineering test counter, never a provider billing metric.
    model = "synthetic-whitespace-smoke-only"
    def count(self, value):
        return len(value.split())


def main():
    if os.environ.get("QA_SMOKE_ALLOW_TEMP_SCHEMA") != "true":
        raise SystemExit("Set QA_SMOKE_ALLOW_TEMP_SCHEMA=true for this explicit local check")
    started = perf_counter()
    settings = get_settings()
    print("Loading local BGE and reranker (no provider calls)...",flush=True)
    embedding, reranker = warm_qa_models(settings)
    loaded = perf_counter()-started
    metadata = embedding.get_model_metadata()
    print("Local models ready; checking synthetic PostgreSQL retrieval...",flush=True)
    engine = create_engine(settings.database_url,connect_args={"options":"-c statement_timeout=30000 -c lock_timeout=5000"})
    schema = "edumind_qa_smoke_"+uuid4().hex
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
            Base.metadata.create_all(connection,tables=[model.__table__ for model in
                (User,Document,SourceChunk,ChunkEmbedding)],checkfirst=False)
            with Session(bind=connection,join_transaction_mode="create_savepoint") as db:
                alice=User(email="alice@synthetic.invalid",full_name="Synthetic",password_hash="unused")
                bob=User(email="bob@synthetic.invalid",full_name="Synthetic",password_hash="unused")
                db.add_all([alice,bob]);db.flush()
                own=Document(owner_id=alice.id,original_filename="synthetic.pdf",storage_ref="synthetic:own",sha256="a"*64,status="processed")
                foreign=Document(owner_id=bob.id,original_filename="synthetic.pdf",storage_ref="synthetic:other",sha256="b"*64,status="processed")
                db.add_all([own,foreign]);db.flush()
                rows=[]
                for index,(cid,doc,content) in enumerate([
                    ("qa-allowed",own,"Supervised learning trains a model on labelled examples."),
                    ("qa-excluded",own,"Supervised learning must never expose this excluded source."),
                    ("qa-foreign",foreign,"Supervised learning must never expose another owner source.")]):
                    row=SourceChunk(id=cid,document_id=doc.id,text=content,page_from=1,page_to=1,
                        chunk_index=index,source_block_ids=["synthetic-block"],source_spans=[],
                        content_sha256=sha256(content.encode()).hexdigest(),pipeline_version="2.0.0",
                        parser_version="synthetic-test",chunker_version="synthetic-test",tokenizer_version="whitespace-v1")
                    db.add(row);rows.append(row)
                db.flush()
                store=PGVectorStore(db,metadata)
                own_chunks=tuple(chunk_from_db(row) for row in rows[:2])
                assert ensure_qa_index(db,own,own_chunks,embedding,store)==2
                assert ensure_qa_index(db,own,own_chunks,embedding,store)==0
                assert ensure_qa_index(db,foreign,(chunk_from_db(rows[2]),),embedding,store)==1
                scope=dict(owner_id=alice.id,source_revision=own.sha256,source_chunk_ids=("qa-allowed",))
                dense=PGScopedDenseSearcher(db,embedding=embedding,**scope)
                lexical=PGScopedLexicalSearcher(db,metadata=metadata,**scope)
                assert [hit.chunk_id for hit in lexical.search("supervised learning",authorized_document_ids=(own.id,),limit=20)]==["qa-allowed"]
                context=HybridRetriever(dense,lexical,reranker,SyntheticCounter()).retrieve(
                    "supervised learning",authorized_document_ids=(own.id,),top_k=4,
                    token_budget=4000,min_relevance=.5,source_revision=own.sha256)
                assert context.status=="ready" and [p.hit.chunk_id for p in context.passages]==["qa-allowed"]
                wrong=PGScopedLexicalSearcher(db,owner_id=alice.id,metadata=metadata,source_revision="c"*64)
                assert wrong.search("supervised learning",authorized_document_ids=(own.id,),limit=20)==()
                for adapter in (dense,lexical):
                    try:
                        adapter.search("supervised learning",authorized_document_ids=(foreign.id,),limit=20)
                    except PermissionError:
                        pass
                    else:
                        raise AssertionError("Foreign document was not denied")
                result=dict(status="passed",synthetic=True,openai_calls=0,local_model_load_seconds=round(loaded,2),
                    total_seconds=round(perf_counter()-started,2),embedding_revision=metadata.model_revision,
                    reranker_revision=reranker.revision,selected_chunks=len(context.passages),
                    checks=["real_bge_index","idempotent_index","pgvector","postgres_fts","real_cross_encoder",
                            "hybrid_rrf","sql_owner_acl","document_revision","prepared_chunk_scope"],
                    gold_accuracy=None)
        finally:
            transaction.rollback()
        assert connection.scalar(text("SELECT count(*) FROM pg_namespace WHERE nspname=:name"),{"name":schema})==0
    engine.dispose()
    print(json.dumps(result),flush=True)


if __name__=="__main__":
    main()

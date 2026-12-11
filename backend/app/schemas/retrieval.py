"""HTTP contracts. Retrieval returns cited source text, not an LLM answer."""
from typing import Literal

from pydantic import BaseModel, Field
from edumind_ai_core.contracts.retrieval import RAGContext


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    document_ids: list[str] = Field(min_length=1, max_length=20)
    top_k: int = Field(default=5, ge=1, le=10)
    token_budget: int = Field(default=1024, ge=32, le=4096)
    min_similarity: float | None = Field(default=None, ge=-1, le=1)


class IndexResponse(BaseModel):
    document_id: str
    status: Literal["indexed", "already_indexed"]
    chunks_indexed: int
    embedding_mode: Literal["fixture_test", "real_model"]
    index_key: str


class SearchResponse(BaseModel):
    # No generated answer: real LLM generation is a later integration step.
    context: RAGContext
    generated_answer: None = None
    embedding_mode: Literal["fixture_test", "real_model"]


class AnswerRequest(SearchRequest):
    """Explicit opt-in is required for sending private PDF excerpts to OpenAI."""
    allow_external_processing: bool = False
    task_type: Literal["qa", "topic_suggestions"] = "qa"
    response_style: Literal["answer", "explain", "example", "socratic"] = "answer"


class AnswerCitation(BaseModel):
    chunk_id: str
    page_from: int
    page_to: int


class AnswerResponse(BaseModel):
    answer: str
    citations: list[AnswerCitation]
    context: RAGContext
    embedding_mode: Literal["real_model"] = "real_model"
    llm_mode: Literal["real_model"] = "real_model"

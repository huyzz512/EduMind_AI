"""Standalone source-aware retrieval; authorization scope remains caller-owned."""

from .store import LocalVectorStore, VectorStoreProtocol
from .service import ContextBuilder, EvidenceSelector, RetrievalService, SimilaritySearch, SourceAwareRAGService

__all__ = ["LocalVectorStore", "VectorStoreProtocol", "ContextBuilder", "EvidenceSelector",
           "RetrievalService", "SimilaritySearch", "SourceAwareRAGService"]

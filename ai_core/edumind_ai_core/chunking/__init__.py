"""Chunking package; import structure classes lazily to avoid contract cycles."""

from .tokenizer import TOKENIZER_VERSION, count_tokens, token_spans


def __getattr__(name: str):
    if name in {"ChunkConfig", "StructureAwareChunker"}:
        from .structure import ChunkConfig, StructureAwareChunker
        return {"ChunkConfig": ChunkConfig, "StructureAwareChunker": StructureAwareChunker}[name]
    raise AttributeError(name)

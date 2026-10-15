"""Preserve ordered source paragraphs with explicit deterministic word budgets."""

from dataclasses import dataclass
from hashlib import sha256
import json
import re

from pydantic import model_validator

from ..contracts.base import ContractModel, NonNegativeInt, PositiveInt
from ..contracts.source import SourceChunk, SourceSpan
from ..cleaning.text import CleanBlock, CleanDocument
from .tokenizer import TOKENIZER_VERSION, count_tokens, token_spans

CHUNKER_VERSION = "structure-v1"


class ChunkConfig(ContractModel):
    chunk_size: PositiveInt = 512
    chunk_overlap: NonNegativeInt = 64
    min_chunk_size: PositiveInt = 1
    max_chunk_size: PositiveInt = 512

    @model_validator(mode="after")
    def validate_budget(self) -> "ChunkConfig":
        if not self.min_chunk_size <= self.chunk_size <= self.max_chunk_size:
            raise ValueError("Require min_chunk_size <= chunk_size <= max_chunk_size")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Overlap must be less than target chunk size")
        return self


@dataclass(frozen=True)
class _Piece:
    block: CleanBlock
    start: int
    end: int

    @property
    def text(self) -> str:
        return self.block.cleaned_text[self.start:self.end]


def _heading(text: str) -> bool:
    if count_tokens(text) > 16 or "\n" in text or len(text) > 180:
        return False
    return bool(re.match(r"^(?:#{1,6}\s|\d+(?:\.\d+)*[.)]?\s|(?:Chương|CHƯƠNG|Chapter|CHAPTER)\s)", text) or (text.isupper() and any(c.isalpha() for c in text)))


class StructureAwareChunker:
    def chunk(self, document: CleanDocument, *, config: ChunkConfig | None = None) -> tuple[SourceChunk, ...]:
        if config is None:
            ai_config = document.parsed_document.processing_config
            config = ChunkConfig(chunk_size=ai_config.chunk_size_tokens, max_chunk_size=ai_config.chunk_size_tokens,
                                 chunk_overlap=ai_config.chunk_overlap_tokens)
        chunks = []
        buffer: list[_Piece] = []
        heading: str | None = None
        budget = 0
        identity = json.dumps({"document":document.document_id,"sha256":document.parsed_document.sha256,
                               "dataset":document.parsed_document.dataset_version,"pipeline":document.parsed_document.pipeline_version,
                               "parser":document.parsed_document.parser_version,"cleaner":document.cleaner_version,
                               "removed":document.verified_removed_block_ids,"chunker":CHUNKER_VERSION,
                               "tokenizer":TOKENIZER_VERSION,"config":config.model_dump()}, sort_keys=True, separators=(",", ":"))

        def emit() -> None:
            if not buffer:
                return
            text = "\n\n".join(piece.text for piece in buffer)
            spans = []
            cursor = 0
            for piece in buffer:
                if piece.block.mapping_status == "exact":
                    spans.append(SourceSpan(block_id=piece.block.block_id, page_number=piece.block.page_number,
                                            raw_start=piece.block.raw_start+piece.start, raw_end=piece.block.raw_start+piece.end,
                                            chunk_start=cursor, chunk_end=cursor+len(piece.text)))
                cursor += len(piece.text)+2
            warnings = []
            if any(piece.block.mapping_status != "exact" for piece in buffer):
                warnings.append("some_raw_offsets_unknown_after_normalization")
            if count_tokens(text) < config.min_chunk_size:
                warnings.append("under_minimum_to_preserve_structure_or_final_tail")
            chunk_index = len(chunks)
            chunks.append(SourceChunk(
                chunk_id="chunk-"+sha256((identity+"|"+str(chunk_index)+"|"+text).encode("utf-8")).hexdigest()[:32],
                document_id=document.document_id, text=text, heading=heading, section=heading,
                page_from=min(p.block.page_number for p in buffer), page_to=max(p.block.page_number for p in buffer),
                source_block_ids=tuple(dict.fromkeys(piece.block.block_id for piece in buffer)),
                source_spans=tuple(spans), chunk_index=chunk_index, token_count=count_tokens(text),
                dataset_version=document.parsed_document.dataset_version, pipeline_version=document.parsed_document.pipeline_version,
                parser_version=document.parsed_document.parser_version, chunker_version=CHUNKER_VERSION,
                warnings=tuple(warnings),
            ))

        def suffix() -> list[_Piece]:
            remaining = config.chunk_overlap
            result = []
            for piece in reversed(buffer):
                positions = token_spans(piece.text)
                if remaining <= 0:
                    break
                use = min(remaining, len(positions))
                if use:
                    result.append(_Piece(piece.block, piece.start+positions[-use][0], piece.end))
                    remaining -= use
            return list(reversed(result))

        for page in document.pages:
            for block in page.blocks:
                for match in re.finditer(r"\S(?:.*?\S)?(?=\n\s*\n|$)", block.cleaned_text, re.DOTALL):
                    piece = _Piece(block, match.start(), match.end())
                    is_heading = _heading(piece.text)
                    if is_heading:
                        emit()
                        buffer = []
                        budget = 0
                        heading = piece.text
                    positions = token_spans(piece.text)
                    next_token = 0
                    while next_token < len(positions):
                        available = config.chunk_size-budget
                        if available <= 0:
                            emit()
                            buffer = suffix()
                            budget = sum(count_tokens(item.text) for item in buffer)
                            available = config.chunk_size-budget
                        remaining = len(positions)-next_token
                        # Keep an intact paragraph for a fresh chunk when possible.
                        if next_token == 0 and remaining <= config.chunk_size and remaining > available and buffer:
                            emit()
                            overlap = suffix()
                            overlap_budget = sum(count_tokens(item.text) for item in overlap)
                            # Drop overlap rather than split a paragraph solely to retain overlap.
                            buffer = overlap if overlap_budget+remaining <= config.chunk_size else []
                            budget = sum(count_tokens(item.text) for item in buffer)
                            available = config.chunk_size-budget
                        take = min(remaining, available)
                        start = positions[next_token][0]+piece.start
                        end = positions[next_token+take-1][1]+piece.start
                        buffer.append(_Piece(block, start, end))
                        budget += take
                        next_token += take
        emit()
        return tuple(chunks)

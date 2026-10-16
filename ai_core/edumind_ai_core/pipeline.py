"""Standalone PDF pipeline; caller materializes approved source bytes/path."""

from pathlib import Path

from .chunking.structure import ChunkConfig, StructureAwareChunker
from .cleaning import CleanDocument, TextCleaner
from .config import AIConfig
from .contracts.base import ContractModel
from .contracts.documents import DocumentInput, DocumentReference, ParsedDocument
from .contracts.errors import fail
from .contracts.source import SourceChunk
from .parsing import PyMuPDFParser


class PDFPipelineResult(ContractModel):
    parsed_document: ParsedDocument
    cleaned_document: CleanDocument
    chunks: tuple[SourceChunk, ...]


class PDFPipeline:
    def __init__(self, config: AIConfig | None = None, *, chunk_config: ChunkConfig | None = None):
        self.config = config or AIConfig()
        self.chunk_config = chunk_config

    def run_input(self, source: bytes | Path, *, document_input: DocumentInput,
                  verified_noise_block_ids: tuple[str, ...] = ()) -> PDFPipelineResult:
        if document_input.permission_status != "permitted":
            raise fail("permission_not_verified", "Caller must verify source permission before processing", "pdf_pipeline")
        return self.run(source, reference=document_input.reference,
                        verified_noise_block_ids=verified_noise_block_ids)

    def run(self, source: bytes | Path, *, reference: DocumentReference,
            verified_noise_block_ids: tuple[str, ...] = ()) -> PDFPipelineResult:
        parsed = PyMuPDFParser().parse(source, reference=reference, config=self.config)
        cleaned = TextCleaner().clean(parsed, verified_noise_block_ids=verified_noise_block_ids)
        chunks = StructureAwareChunker().chunk(cleaned, config=self.chunk_config)
        return PDFPipelineResult(parsed_document=parsed, cleaned_document=cleaned, chunks=chunks)

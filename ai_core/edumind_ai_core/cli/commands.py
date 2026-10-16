"""Subcommands are small adapters around the same services used by the backend."""

import argparse
from hashlib import sha256
from pathlib import Path

from pydantic import Field

from ..bkt.engine import simulate_learning_sequence
from ..chunking.structure import ChunkConfig, StructureAwareChunker
from ..cleaning.text import CleanDocument, TextCleaner
from ..config import AIConfig
from ..contracts.base import ContractModel
from ..contracts.documents import DocumentReference, ParsedDocument
from ..contracts.content import ArtifactType, LearningContentCandidate
from ..contracts.learning import BKTObservation, RecommendationQuestion, RecommendationRequest, Probability
from ..contracts.quality import DataQualityReport
from ..contracts.source import SourceChunk
from ..contracts.retrieval import RAGContext
from ..dataset.files import DatasetFileValidator, load_dataset_file
from ..dataset.splitting import split_dataset
from ..evaluation.benchmark import BenchmarkConfig, BenchmarkRunner, render_benchmark_report
from ..evaluation.gold import GoldDataset, HumanEvaluationRecord, validate_gold_sources
from ..generation.services import StructuredContentGenerator
from ..knowledge.extraction import ExtractionResult, KnowledgeExtractionService
from ..parsing import PyMuPDFParser
from ..quality.service import QualityGateService
from ..recommendation.service import RecommendationService
from ..retrieval import LocalVectorStore, RetrievalService, SourceAwareRAGService
from .io import read_json, read_records, write_output, write_text
from .reports import render_quality_report
from .services import embedding_for, provider_for

ARTIFACT_TYPES = ("summary", "flashcard", "mcq", "mindmap", "practice_question")


class RecommendationInput(ContractModel):
    request: RecommendationRequest
    questions: tuple[RecommendationQuestion, ...]
    mastery_by_concept: dict[str, Probability] = Field(default_factory=dict)


def register_commands(commands) -> None:
    def command(name, help_text):
        p = commands.add_parser(name, help=help_text)
        p.add_argument("--output", type=Path, required=True, help="New output file/directory; existing targets refused")
        return p

    def mode(p, *, paid=False):
        p.add_argument("--mode", choices=("fixture", "real"), default="fixture")
        if paid:
            p.add_argument("--allow-paid-inference", action="store_true")
        else:
            p.add_argument("--device", default="cpu")

    p = command("dataset-validate", "Validate JSON/JSONL manifest and actual local PDF files")
    p.add_argument("manifest", type=Path)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--dataset-version")
    p = command("dataset-split", "Deterministic grouped development/test split")
    p.add_argument("manifest", type=Path)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--test-fraction", type=float, default=.2)
    p = command("gold-validate", "Validate gold schema and exact source-page evidence")
    p.add_argument("gold", type=Path)
    p.add_argument("--parsed", type=Path, action="append", required=True)
    p = command("pdf-parse", "Parse a local PDF with pages, raw text and diagnostics")
    p.add_argument("pdf", type=Path)
    p.add_argument("--document-id", required=True)
    p.add_argument("--dataset-version", default="local-development-v1")
    p.add_argument("--reference", type=Path, help="Optional expected hash/reference contract")
    p = command("pdf-clean", "Clean a ParsedDocument JSON, preserving raw source")
    p.add_argument("parsed", type=Path)
    p.add_argument("--verified-noise-id", action="append", default=[])
    p = command("pdf-chunk", "Chunk a CleanDocument JSON to JSON/JSONL")
    p.add_argument("cleaned", type=Path)
    p.add_argument("--size", type=int, default=512)
    p.add_argument("--overlap", type=int, default=64)
    p.add_argument("--minimum", type=int, default=1)
    p.add_argument("--maximum", type=int, default=512)
    p = command("knowledge-extract", "Extract and link knowledge from SourceChunk records")
    p.add_argument("chunks", type=Path)
    p.add_argument("--permission-confirmed", action="store_true", required=True)
    p.add_argument("--topic", default="general")
    mode(p, paid=True)
    p = command("embedding-build", "Build a local vector index from SourceChunk records")
    p.add_argument("chunks", type=Path)
    p.add_argument("--extraction", type=Path)
    mode(p)
    p = command("retrieval-search", "Retrieve an authorized source-aware RAG context")
    p.add_argument("index", type=Path)
    p.add_argument("--query", required=True)
    p.add_argument("--allowed-document-id", action="append", required=True)
    p.add_argument("--concept-id", action="append")
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--budget", type=int, default=2048)
    p.add_argument("--extraction", type=Path)
    mode(p)
    p = command("content-generate", "Generate a typed candidate from validated knowledge and RAG context")
    p.add_argument("extraction", type=Path)
    p.add_argument("--context", type=Path, required=True)
    p.add_argument("--type", choices=ARTIFACT_TYPES, default="summary")
    mode(p, paid=True)
    p = command("quality-evaluate", "Evaluate all candidates, retaining rejects and missing metrics")
    p.add_argument("candidates", type=Path)
    p.add_argument("--extraction", type=Path, required=True)
    p.add_argument("--chunks", type=Path, required=True)
    p.add_argument("--reference-concepts", type=Path)
    p.add_argument("--scope")
    p = command("bkt-simulate", "Replay pseudonymous observations independently of Quiz Engine")
    p.add_argument("observations", type=Path)
    p = command("recommendation-generate", "Select approved questions with 60/30/10 and fallback")
    p.add_argument("input", type=Path)
    p = command("benchmark-run", "Run A/B/EduMind comparison from config and permitted dataset")
    p.add_argument("config", type=Path)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--gold", type=Path)
    p.add_argument("--human-evaluations", type=Path)
    p.add_argument("--allow-paid-inference", action="store_true")
    p.add_argument("--device", default="cpu")
    p = command("benchmark-evaluate", "Apply human annotations to saved predictions without inference")
    p.add_argument("run", type=Path)
    p.add_argument("--human-evaluations", type=Path, required=True)
    p = command("report-generate", "Render quality or benchmark JSON as Markdown")
    p.add_argument("input", type=Path)
    p = command("demo", "Run PDF-to-content pipeline; defaults to developer-authored fixture PDF")
    p.add_argument("--pdf", type=Path)
    p.add_argument("--permission-confirmed", action="store_true")
    p.add_argument("--query", default="What is TCP?")
    p.add_argument("--device", default="cpu")
    mode(p, paid=True)


def load_chunks(path: Path) -> tuple[SourceChunk, ...]:
    return tuple(SourceChunk.model_validate(record) for record in read_records(path))


def load_extraction(path: Path) -> ExtractionResult:
    return ExtractionResult.model_validate(read_json(path))


def make_index(chunks, embedding, extraction=None):
    concepts = {c.chunk_id: [u.concept_id for u in extraction.units if c.chunk_id in u.source_chunk_ids] for c in chunks} if extraction else None
    refs = {c.chunk_id: [r.evidence_id for r in extraction.evidence if c.chunk_id == r.source_chunk_id] for c in chunks} if extraction else None
    store = LocalVectorStore(embedding.get_model_metadata())
    retrieval = RetrievalService(embedding, store)
    retrieval.index_chunks(chunks, concepts_by_chunk=concepts, evidence_by_chunk=refs)
    return store, retrieval


def context_units(extraction, context):
    chunks = {p.chunk_id for p in context.passages}
    return tuple(u for u in extraction.units if u.validation_status == "valid" and set(u.source_chunk_ids).issubset(chunks))


def execute(args) -> int:
    # Output paths are checked before providers can incur cost.
    if args.output.exists():
        raise FileExistsError("Output already exists")
    if args.command == "dataset-validate":
        loaded = load_dataset_file(args.manifest, dataset_version=args.dataset_version)
        result = DatasetFileValidator().validate(loaded.manifest, base_directory=args.root, invalid_records=loaded.invalid_records)
        write_output(args.output, result)
        return 1 if result.status_counts.get("invalid", 0) or result.status_counts.get("parsing_failed", 0) else 0
    if args.command == "dataset-split":
        loaded = load_dataset_file(args.manifest)
        if loaded.invalid_records:
            raise ValueError("Fix invalid dataset records before splitting")
        write_output(args.output, split_dataset(loaded.manifest, seed=args.seed, test_fraction=args.test_fraction))
    elif args.command == "pdf-parse":
        config = AIConfig()
        if args.reference:
            reference = DocumentReference.model_validate(read_json(args.reference))
            if reference.document_id != args.document_id:
                raise ValueError("Document ID must match supplied reference")
        else:
            from ..dataset.files import compute_file_sha256
            digest, _ = compute_file_sha256(args.pdf, max_bytes=config.max_document_bytes)
            reference = DocumentReference(document_id=args.document_id, source_ref="cli-local-input",
                sha256=digest, dataset_version=args.dataset_version)
        write_output(args.output, PyMuPDFParser().parse(args.pdf, reference=reference, config=config))
    elif args.command == "gold-validate":
        gold = GoldDataset.model_validate(read_json(args.gold))
        sources = tuple(ParsedDocument.model_validate(read_json(path)) for path in args.parsed)
        findings = validate_gold_sources(gold, sources)
        write_output(args.output, {"provenance": gold.provenance, "findings": findings,
            "status": "invalid" if any(findings.values()) else "source_references_verified",
            "limitation": "Verified source quotes do not establish answer correctness or annotation expertise."})
        return 1 if any(findings.values()) else 0
    elif args.command == "pdf-clean":
        parsed = ParsedDocument.model_validate(read_json(args.parsed))
        write_output(args.output, TextCleaner().clean(parsed, verified_noise_block_ids=tuple(args.verified_noise_id)))
    elif args.command == "pdf-chunk":
        cleaned = CleanDocument.model_validate(read_json(args.cleaned))
        write_output(args.output, StructureAwareChunker().chunk(cleaned, config=ChunkConfig(
            chunk_size=args.size, chunk_overlap=args.overlap, min_chunk_size=args.minimum, max_chunk_size=args.maximum)))
    elif args.command == "knowledge-extract":
        chunks = load_chunks(args.chunks)
        provider = provider_for(args.mode, allow_paid=args.allow_paid_inference)
        result = KnowledgeExtractionService(provider).extract(chunks, permission_status="permitted", topic=args.topic)
        write_output(args.output, result)
        return 0 if result.status == "valid" else 1
    elif args.command == "embedding-build":
        chunks = load_chunks(args.chunks)
        extraction = load_extraction(args.extraction) if args.extraction else None
        embedding = embedding_for(args.mode, device=args.device)
        store, _ = make_index(chunks, embedding, extraction)
        store.save_index(args.output)
    elif args.command == "retrieval-search":
        embedding = embedding_for(args.mode, device=args.device)
        store = LocalVectorStore.load_index(args.index, expected_metadata=embedding.get_model_metadata())
        extraction = load_extraction(args.extraction) if args.extraction else None
        context = SourceAwareRAGService(RetrievalService(embedding, store)).retrieve(args.query,
            allowed_document_ids=args.allowed_document_id, concept_ids=args.concept_id,
            top_k=args.top_k, token_budget=args.budget, evidence=extraction.evidence if extraction else ())
        write_output(args.output, context)
        return 0 if context.status == "ready" else 1
    elif args.command == "content-generate":
        extraction = load_extraction(args.extraction)
        context = RAGContext.model_validate(read_json(args.context))
        provider = provider_for(args.mode, allow_paid=args.allow_paid_inference)
        result = StructuredContentGenerator(provider, args.type).generate(context_units(extraction, context), context,
            evidence=extraction.evidence)
        write_output(args.output, [result.candidate])
    elif args.command == "quality-evaluate":
        candidates = read_records(args.candidates)
        extraction = load_extraction(args.extraction)
        report = QualityGateService().evaluate_set(candidates, knowledge_units=extraction.units,
            evidence=extraction.evidence, chunks=load_chunks(args.chunks),
            reference_concept_ids=read_json(args.reference_concepts) if args.reference_concepts else None,
            coverage_scope_id=args.scope)
        write_output(args.output, report)
    elif args.command == "bkt-simulate":
        observations = tuple(BKTObservation.model_validate(r) for r in read_records(args.observations))
        write_output(args.output, {"mode": "simulated_test", "results": simulate_learning_sequence(observations)})
    elif args.command == "recommendation-generate":
        data = RecommendationInput.model_validate(read_json(args.input))
        result = RecommendationService().recommend(data.request, data.questions, data.mastery_by_concept)
        from ..evaluation.metrics import weak_topic_selection_rate
        write_output(args.output, {"mode": "simulated_test", "result": result,
            "weak_topic_selection_rate": weak_topic_selection_rate(result.actual_counts["weak"], len(result.selected_question_ids))})
    elif args.command == "benchmark-run":
        raw_config = read_json(args.config)
        if args.allow_paid_inference:
            raw_config["allow_paid_inference"] = True
        config = BenchmarkConfig.model_validate(raw_config)
        if config.mode != "fixture_test" and not args.allow_paid_inference:
            raise ValueError("Real CLI benchmark also requires --allow-paid-inference")
        mode = "fixture" if config.mode == "fixture_test" else "real"
        loaded = load_dataset_file(args.manifest)
        if loaded.invalid_records:
            raise ValueError("Fix manifest invalid records before benchmark")
        result = BenchmarkRunner(provider_for(mode, allow_paid=args.allow_paid_inference), embedding_for(mode, device=args.device)).run(
            config, loaded.manifest, base_directory=args.root, output_directory=args.output,
            gold=GoldDataset.model_validate(read_json(args.gold)) if args.gold else None,
            human_evaluations=tuple(HumanEvaluationRecord.model_validate(r) for r in read_records(args.human_evaluations)) if args.human_evaluations else ())
        return 1 if result["error_counts"] else 0
    elif args.command == "benchmark-evaluate":
        from ..evaluation.review import evaluate_saved_run
        reviews = tuple(HumanEvaluationRecord.model_validate(r) for r in read_records(args.human_evaluations))
        evaluate_saved_run(args.run, reviews, output_directory=args.output)
    elif args.command == "report-generate":
        raw = read_json(args.input)
        if "comparison" in raw and "experiment_id" in raw:
            content = render_benchmark_report(raw)
        else:
            content = render_quality_report(DataQualityReport.model_validate(raw))
        write_text(args.output, content)
    elif args.command == "demo":
        from .demo import run_demo
        return run_demo(args)
    else:
        raise ValueError("Unknown CLI command")
    return 0

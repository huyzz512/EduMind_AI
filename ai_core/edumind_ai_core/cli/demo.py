"""An offline demonstrator with an explicit synthetic source and per-stage outputs."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256

from ..bkt.engine import simulate_learning_sequence
from ..contracts.dataset import DatasetManifest
from ..contracts.documents import DocumentReference
from ..contracts.errors import AICoreError
from ..contracts.learning import BKTObservation, RecommendationQuestion, RecommendationRequest
from ..evaluation.benchmark import BenchmarkConfig, BenchmarkRunner
from ..evaluation.metrics import weak_topic_selection_rate
from ..generation.services import StructuredContentGenerator
from ..knowledge.extraction import KnowledgeExtractionService
from ..pipeline import PDFPipeline
from ..quality.service import QualityGateService
from ..recommendation.service import RecommendationService
from ..retrieval import SourceAwareRAGService
from .commands import ARTIFACT_TYPES, context_units, make_index
from .io import write_output, write_text
from .reports import render_quality_report
from .services import embedding_for, provider_for


def synthetic_pdf() -> bytes:
    import pymupdf

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((40, 50), "TCP is a transport protocol.\nUDP is a datagram protocol.\nIP is a network protocol.")
    document.set_metadata({"title": "Developer-authored synthetic demo", "author": "EduMind fixture"})
    data = document.tobytes()
    document.close()
    return data


def run_demo(args) -> int:
    if args.pdf and not args.permission_confirmed:
        raise ValueError("Confirm source permissions before extraction")
    provider = provider_for(args.mode, allow_paid=args.allow_paid_inference)
    embedding = embedding_for(args.mode, device=args.device)
    args.output.mkdir(parents=True, exist_ok=False)
    source = args.pdf.resolve() if args.pdf else args.output / "synthetic_source.pdf"
    if args.pdf is None:
        with source.open("xb") as stream:
            stream.write(synthetic_pdf())
    from ..config import AIConfig
    from ..dataset.files import compute_file_sha256
    digest, _ = compute_file_sha256(source, max_bytes=AIConfig().max_document_bytes)
    doc_id = "synthetic-notes" if args.pdf is None else "demo-document"
    reference = DocumentReference(document_id=doc_id, source_ref="caller-permitted-demo-input",
        sha256=digest, dataset_version="developer-fixture-v1" if args.pdf is None else "user-demo-v1")
    pipeline = PDFPipeline().run(source, reference=reference)
    write_output(args.output / "document_reference.json", reference)
    write_output(args.output / "parsed_document.json", pipeline.parsed_document)
    write_output(args.output / "cleaned_document.json", pipeline.cleaned_document)
    write_output(args.output / "chunks.jsonl", pipeline.chunks)
    extraction = KnowledgeExtractionService(provider).extract(pipeline.chunks, permission_status="permitted", topic="networks")
    write_output(args.output / "extraction.json", extraction)
    write_output(args.output / "knowledge_units.jsonl", extraction.units)
    write_output(args.output / "evidence.jsonl", extraction.evidence)
    write_output(args.output / "reference_concepts.json", [c.concept_id for c in extraction.concepts])
    store, retrieval = make_index(pipeline.chunks, embedding, extraction)
    store.save_index(args.output / "vector_index.json")
    context = SourceAwareRAGService(retrieval).retrieve(args.query, allowed_document_ids=[doc_id],
        top_k=5, token_budget=2048, evidence=extraction.evidence)
    write_output(args.output / "retrieval_results.json", context)
    units = context_units(extraction, context)
    candidates, failures = [], []
    for kind in ARTIFACT_TYPES:
        try:
            result = StructuredContentGenerator(provider, kind).generate(units, context, evidence=extraction.evidence)
            candidates.append(result.candidate)
        except (AICoreError, ValueError) as exc:
            failures.append({"artifact_type": kind, "error": exc.error.code if isinstance(exc, AICoreError) else type(exc).__name__})
    write_output(args.output / "learning_candidates.json", candidates)
    mode = "fixture_test" if args.mode == "fixture" else "real_model_experiment"
    report = QualityGateService().evaluate_set(candidates, knowledge_units=extraction.units,
        evidence=extraction.evidence, chunks=pipeline.chunks,
        reference_concept_ids=[c.concept_id for c in extraction.concepts], coverage_scope_id="demo-artifact-set")
    write_output(args.output / "quality_results.json", report)
    write_text(args.output / "data_quality_report.md", render_quality_report(report, mode=mode))
    first_concept = extraction.concepts[0].concept_id if extraction.concepts else "simulation-concept"
    observations = tuple(BKTObservation(observation_id=f"sim-{i}", learner_id="simulated-learner",
        question_id=f"sim-question-{i}", primary_concept_id=first_concept, is_correct=correct,
        observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=i))
        for i, correct in enumerate((True, False, True, True)))
    mastery = simulate_learning_sequence(observations)
    write_output(args.output / "observations.json", observations)
    write_output(args.output / "mastery_results.json", {"mode": "simulated_test", "results": mastery})
    approved = {r.artifact_id for r in report.results if r.validation_status == "accepted"}
    pool = tuple(RecommendationQuestion(question_id=c.artifact_id, primary_concept_id=c.concept_ids[0],
        concept_ids=c.concept_ids, validation_status="accepted") for c in candidates
        if c.artifact_type in {"mcq", "practice_question"} and c.artifact_id in approved)
    mastery_by_concept = {r.concept_id: r.mastery_next for r in mastery}
    request = RecommendationRequest(learner_id="simulated-learner", requested_count=10)
    recommendation = RecommendationService().recommend(request, pool, mastery_by_concept)
    write_output(args.output / "recommendation_input.json", {"request": request, "questions": pool, "mastery_by_concept": mastery_by_concept})
    write_output(args.output / "recommendation_results.json", {"mode": "simulated_test", "result": recommendation,
        "weak_topic_selection_rate": weak_topic_selection_rate(recommendation.actual_counts["weak"], len(recommendation.selected_question_ids))})
    benchmark_status = "not_run: real benchmark needs a separate config, call budget and authorization"
    if args.mode == "fixture" and args.pdf is None:
        manifest = DatasetManifest.model_validate({"dataset_version": reference.dataset_version, "documents": [{
            "document_id": doc_id, "title": "Synthetic demo notes", "source": "developer-authored fixture",
            "local_reference": "synthetic_source.pdf", "sha256": reference.sha256, "language": "en",
            "domain": "testing", "topic": "networks", "permission_status": "permitted",
            "permission_evidence": "developer-authored fixture", "dataset_split": "test"}]})
        config = BenchmarkConfig.model_validate({"experiment_id": "offline-demo", "queries": [{
            "query_id": "demo-query", "document_id": doc_id, "question": args.query}]})
        write_output(args.output / "manifest.json", manifest)
        write_output(args.output / "benchmark_config.json", config)
        result = BenchmarkRunner(provider, embedding).run(config, manifest, base_directory=args.output,
            output_directory=args.output / "benchmark")
        write_output(args.output / "benchmark_results.json", result)
        benchmark_status = "fixture_test"
    write_output(args.output / "run_summary.json", {"mode": mode, "source_provenance": "developer_fixture" if args.pdf is None else "user_supplied",
        "source_sha256": digest, "candidate_count": len(candidates), "generation_failures": failures,
        "benchmark_status": benchmark_status, "bkt_mode": "simulated_test",
        "limitations": ["No research correctness or learner-efficacy claim.", "Quality thresholds uncalibrated."]})
    return 1 if failures or extraction.status != "valid" else 0

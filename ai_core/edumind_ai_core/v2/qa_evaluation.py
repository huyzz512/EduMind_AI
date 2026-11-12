"""Offline human QA review and development-only reranker cutoff calibration.

No provider calls, automatic human labels, configuration updates or release approval.
The cutoff measures the candidate filter, before top-k/diversity/token selection.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Annotated, Literal
import unicodedata

from pydantic import AwareDatetime, Field, StrictBool, field_validator, model_validator

from edumind_ai_core.contracts.base import ContractModel, Identifier, NonEmptyStr, SHA256
from edumind_ai_core.contracts.source import SourceChunk
from edumind_ai_core.v2.contracts import Artifact, ValidationResult, V2Evidence
from edumind_ai_core.v2.evaluation import (EvaluationManifest, HumanReview, HumanRubric,
                                          evaluate_manifest, render_report)


def fingerprint(value) -> str:
    if isinstance(value, ContractModel):
        value = value.model_dump(mode="json")
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),
                             allow_nan=False).encode("utf-8")).hexdigest()


Score = Annotated[float,Field(ge=0,le=1,allow_inf_nan=False)]


class RetrievalIdentity(ContractModel):
    embedding_revision: NonEmptyStr
    embedding_index_key: SHA256
    lexical_revision: NonEmptyStr
    reranker_revision: NonEmptyStr
    algorithm_version: Literal["rrf60-diversity-v1"]
    score_transform: Literal["sigmoid"]


class CandidateScore(ContractModel):
    chunk_id: Identifier
    rank: Annotated[int,Field(strict=True,ge=1,le=40)]
    rerank_score: Score
    fusion_score: Annotated[float,Field(ge=0,allow_inf_nan=False)]


class RetrievalSnapshot(ContractModel):
    identity: RetrievalIdentity
    candidates: Annotated[tuple[CandidateScore,...],Field(max_length=40)]
    selected_chunk_ids: tuple[Identifier,...]
    top_k: Annotated[int,Field(strict=True,ge=1,le=10)]
    token_budget: Annotated[int,Field(strict=True,ge=256,le=6000)]
    min_relevance: Score

    @model_validator(mode="after")
    def candidates_match(self):
        ids=[c.chunk_id for c in self.candidates]
        if len(ids)!=len(set(ids)) or [c.rank for c in self.candidates]!=list(range(1,len(ids)+1)):
            raise ValueError("Duplicate candidates or nonconsecutive ranks")
        if len(set(self.selected_chunk_ids))!=len(self.selected_chunk_ids) or not set(self.selected_chunk_ids)<=set(ids):
            raise ValueError("Selected sources outside candidate pool")
        if len(self.selected_chunk_ids)>self.top_k:
            raise ValueError("Selection exceeds top-k")
        return self


class QAReviewCase(ContractModel):
    case_id: Identifier
    document_id: Identifier
    document_sha256: SHA256
    document_name: NonEmptyStr
    language: NonEmptyStr
    split: Literal["development","test"]
    question: Annotated[str,Field(min_length=2,max_length=1000)]
    source_chunks: Annotated[tuple[SourceChunk,...],Field(min_length=1,max_length=32)]
    evidence: tuple[V2Evidence,...] = ()
    artifact: Artifact
    validation: ValidationResult
    prediction_sha256: SHA256
    # Legacy runs may be reviewed, but cannot tune a censored candidate pool.
    retrieval: RetrievalSnapshot | None = None

    @model_validator(mode="after")
    def identities(self):
        if (self.artifact.kind!="qa" or self.artifact.document_id!=self.document_id
            or self.artifact.source_document_hash!=self.document_sha256
            or self.validation.artifact_id!=self.artifact.artifact_id
            or fingerprint(self.artifact)!=self.prediction_sha256):
            raise ValueError("QA prediction identity/fingerprint mismatch")
        chunks={c.chunk_id:c for c in self.source_chunks}
        if len(chunks)!=len(self.source_chunks) or any(c.document_id!=self.document_id for c in self.source_chunks):
            raise ValueError("QA source scope mismatch")
        for item in self.evidence:
            ref=item.reference
            if ref.document_id!=self.document_id or ref.source_chunk_id not in chunks:
                raise ValueError("QA evidence outside source scope")
            chunk=chunks[ref.source_chunk_id]
            if (chunk.text[ref.chunk_start:ref.chunk_end]!=ref.quote
                or not chunk.page_from<=ref.page_from<=ref.page_to<=chunk.page_to):
                raise ValueError("QA evidence no longer matches source")
        if self.retrieval and any(c.chunk_id not in chunks for c in self.retrieval.candidates):
            raise ValueError("QA candidates outside source scope")
        return self

    @property
    def case_sha256(self):
        return fingerprint(self)


class QAReviewBundle(ContractModel):
    version: Literal["qa-review-1"] = "qa-review-1"
    experiment_id: Identifier
    cases: Annotated[tuple[QAReviewCase,...],Field(max_length=1000)]

    @model_validator(mode="after")
    def identities(self):
        if len({c.case_id for c in self.cases})!=len(self.cases):
            raise ValueError("Duplicate QA case")
        splits={}
        for case in self.cases:
            previous=splits.setdefault(case.document_sha256,case.split)
            if previous!=case.split:
                raise ValueError("PDF hash leaks across development/test")
        return self


class QAAnnotation(ContractModel):
    case_id: Identifier
    case_sha256: SHA256
    reviewer_ref: Identifier
    reviewed_at: AwareDatetime
    source_review_complete: Literal[True]
    answerable: StrictBool
    relevant_chunk_ids: tuple[Identifier,...]
    # Written by a person from source, including the reason for unanswerability.
    reference_answer: Annotated[str,Field(min_length=5,max_length=12000)]
    answer_correct: StrictBool
    scores: HumanRubric
    factual_claims: Annotated[int,Field(strict=True,ge=0)]
    unsupported_claims: Annotated[int,Field(strict=True,ge=0)]

    @field_validator("source_review_complete",mode="before")
    @classmethod
    def explicit_completion(cls,value):
        if value is not True:
            raise ValueError("Explicit source review completion required")
        return value

    @model_validator(mode="after")
    def labels(self):
        if type(self.source_review_complete) is not bool:
            raise ValueError("Explicit source review completion required")
        if len(set(self.relevant_chunk_ids))!=len(self.relevant_chunk_ids):
            raise ValueError("Duplicate gold source")
        if self.answerable!=bool(self.relevant_chunk_ids):
            raise ValueError("Answerability and gold sources disagree")
        if self.unsupported_claims>self.factual_claims or len(self.reference_answer.strip())<5:
            raise ValueError("Invalid human annotation")
        return self


def validate_annotations(bundle, annotations):
    bundle=QAReviewBundle.model_validate(bundle.model_dump(mode="json"))
    cases={c.case_id:c for c in bundle.cases}
    result={}
    for item in annotations:
        item=QAAnnotation.model_validate(item.model_dump() if isinstance(item,QAAnnotation) else item)
        case=cases.get(item.case_id)
        if case is None or case.case_sha256!=item.case_sha256 or item.case_id in result:
            raise ValueError("Unknown/duplicate review or changed QA packet fingerprint")
        if not set(item.relevant_chunk_ids)<={c.chunk_id for c in case.source_chunks}:
            raise ValueError("Human gold source outside document")
        if case.artifact.payload.abstained:
            if item.factual_claims or item.unsupported_claims or (item.answerable and item.answer_correct):
                raise ValueError("Abstention review disagrees with answerability/claim counts")
        elif item.factual_claims<len(case.artifact.claims) or (not item.answerable and item.answer_correct):
            raise ValueError("Answer review omits claims or treats unsupported answer as correct")
        result[item.case_id]=item
    return result


def review_status(bundle, annotations=()):
    reviews=validate_annotations(bundle,annotations)
    return dict(experiment_id=bundle.experiment_id,cases=len(bundle.cases),human_reviews=len(reviews),
        pending_reviews=len(bundle.cases)-len(reviews),calibration_eligible=sum(c.retrieval is not None for c in bundle.cases),
        gold_answer_accuracy=None if not reviews else sum(r.answer_correct for r in reviews.values())/len(reviews),
        metric_scope="reviewed QA sample; not a held-out release result")


def _filter_metrics(cases,reviews,cutoff):
    tp=fp=fn=pool_relevant=gold=0
    correct_gate=answerable=unanswerable=false_gate=0
    for case in cases:
        review=reviews[case.case_id]
        relevant=set(review.relevant_chunk_ids)
        candidates=case.retrieval.candidates
        predicted={c.chunk_id for c in candidates if c.rerank_score>=cutoff}
        tp+=len(predicted&relevant);fp+=len(predicted-relevant);fn+=len(relevant-predicted)
        gold+=len(relevant);pool_relevant+=len({c.chunk_id for c in candidates}&relevant)
        correct_gate+=bool(predicted)==review.answerable
        answerable+=review.answerable;unanswerable+=not review.answerable
        false_gate+=not review.answerable and bool(predicted)
    return dict(cases=len(cases),true_positive=tp,false_positive=fp,false_negative=fn,
        candidate_filter_precision=tp/(tp+fp) if tp+fp else None,
        candidate_filter_recall=tp/gold if gold else None,
        candidate_filter_f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
        candidate_pool_recall_ceiling=pool_relevant/gold if gold else None,
        answerable_cases=answerable,unanswerable_cases=unanswerable,
        candidate_gate_accuracy=correct_gate/len(cases) if cases else None,
        unanswerable_candidate_gate_false_positive_rate=false_gate/unanswerable if unanswerable else None)


class CalibrationPolicy(ContractModel):
    version: Literal["qa-cutoff-1"] = "qa-cutoff-1"
    language: Literal["vi"] = "vi"
    objective: Literal["candidate_filter_micro_f1"] = "candidate_filter_micro_f1"
    grid: Literal["0-to-1-step-0.05;tie-higher-cutoff"] = "0-to-1-step-0.05;tie-higher-cutoff"
    cutoff: Score
    identity: RetrievalIdentity
    development_cases_sha256: SHA256
    development_annotations_sha256: SHA256
    development_document_hashes: Annotated[tuple[SHA256,...],Field(min_length=1)]
    production_approved: Literal[False] = False


def _eligible(bundle,reviews,split,identity=None):
    cases=[c for c in bundle.cases if c.split==split and c.language=="vi"]
    if not cases or any(c.case_id not in reviews or c.retrieval is None for c in cases):
        raise ValueError(f"All Vietnamese {split} cases need complete human labels and uncensored retrieval snapshots")
    expected=identity or cases[0].retrieval.identity
    if any(c.retrieval.identity!=expected for c in cases):
        raise ValueError("Mixed retrieval/model identities; export a single configuration")
    questions=[(c.document_sha256," ".join(unicodedata.normalize("NFC",c.question).casefold().split())) for c in cases]
    if len(questions)!=len(set(questions)):
        raise ValueError(f"Duplicate {split} document/question; select one saved run")
    return cases,expected


def calibrate(bundle,annotations):
    reviews=validate_annotations(bundle,annotations)
    cases,identity=_eligible(bundle,reviews,"development")
    if not any(reviews[c.case_id].answerable for c in cases) or not any(not reviews[c.case_id].answerable for c in cases):
        raise ValueError("Development needs both answerable and unanswerable questions")
    labels=[candidate.chunk_id in reviews[c.case_id].relevant_chunk_ids for c in cases
            for candidate in c.retrieval.candidates]
    if not any(labels) or all(labels):
        raise ValueError("Candidate pool needs both relevant and irrelevant human-labelled sources; inspect retrieval first")
    grid=[dict(cutoff=i/20,**_filter_metrics(cases,reviews,i/20)) for i in range(21)]
    best=max(grid,key=lambda row:(row["candidate_filter_f1"] or 0,row["cutoff"]))
    ordered=sorted(cases,key=lambda c:c.case_id)
    policy=CalibrationPolicy(cutoff=best["cutoff"],identity=identity,
        development_cases_sha256=fingerprint([c.case_sha256 for c in ordered]),
        development_annotations_sha256=fingerprint([reviews[c.case_id].model_dump(mode="json") for c in ordered]),
        development_document_hashes=tuple(sorted({c.document_sha256 for c in cases})))
    return policy,dict(split="development",objective=policy.objective,best=best,grid=grid,
        policy_sha256=fingerprint(policy),production_approved=False,
        limitations=["Candidate filter only, before top-k, diversity and token selection.",
                     "Cutoff is a suggestion; does not update runtime configuration."])


def evaluate_policy(bundle,annotations,policy):
    policy=CalibrationPolicy.model_validate(policy.model_dump(mode="json"))
    reviews=validate_annotations(bundle,annotations)
    cases,_=_eligible(bundle,reviews,"test",policy.identity)
    if {c.document_sha256 for c in cases}&set(policy.development_document_hashes):
        raise ValueError("Test PDF overlaps frozen development documents")
    metrics=_filter_metrics(cases,reviews,policy.cutoff)
    answerable=[c for c in cases if reviews[c.case_id].answerable]
    unanswerable=[c for c in cases if not reviews[c.case_id].answerable]
    measured=lambda items:sum(reviews[c.case_id].answer_correct for c in items)/len(items) if items else None
    return dict(split="test",policy_sha256=fingerprint(policy),cutoff=policy.cutoff,**metrics,
        saved_answer_accuracy=measured(cases),answerable_saved_answer_accuracy=measured(answerable),
        unanswerable_saved_answer_accuracy=measured(unanswerable),
        production_approved=False,limitations=[
            "Saved answers were generated with their original cutoff, not regenerated with the suggested cutoff.",
            "Candidate filter metrics are not final top-k retrieval or answer accuracy at the new cutoff.",
            "Human labels and sample coverage require independent review before release."])


def import_reviews(bundle,annotations,manifest,output_dir):
    reviews=validate_annotations(bundle,annotations)
    if not reviews:
        raise ValueError("No completed human reviews")
    if manifest.experiment_id!=bundle.experiment_id or manifest.reviews or any(c.gold_annotation_status!="draft" for c in manifest.cases):
        raise ValueError("Import into matching original draft manifest; preserve prior review outputs")
    cases={c.case_id:c for c in manifest.cases}
    predictions={(p.case_id,p.prediction_sha256):p for p in manifest.predictions}
    updated={};human=[];gold={}
    for case in bundle.cases:
        if case.case_id not in reviews:
            continue
        review=reviews[case.case_id]
        prediction=predictions.get((case.case_id,case.prediction_sha256))
        existing=cases.get(case.case_id)
        if prediction is None or existing is None or existing.artifact_kind!="qa" or existing.document_sha256!=case.document_sha256 or existing.split!=case.split:
            raise ValueError("QA packet does not match original manifest")
        # Hash from case ID prevents arbitrary file paths in editable annotation data.
        path="gold/qa-"+sha256(case.case_id.encode()).hexdigest()+".json"
        encoded=(json.dumps(dict(question=case.question,document_sha256=case.document_sha256,
            **review.model_dump(mode="json")),ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8")
        gold[path]=encoded
        updated[case.case_id]=existing.model_copy(update=dict(gold_annotation_status="human_reviewed",
            gold_annotator_ref=review.reviewer_ref,gold_reviewed_at=review.reviewed_at,
            gold_ref=path,gold_sha256=sha256(encoded).hexdigest()))
        human.append(HumanReview(case_id=case.case_id,method=prediction.method,prediction_sha256=case.prediction_sha256,
            reviewer_ref=review.reviewer_ref,reviewed_at=review.reviewed_at,rubric_version=manifest.rubric_version,
            scores=review.scores,factual_claims=review.factual_claims,unsupported_claims=review.unsupported_claims))
    result=EvaluationManifest.model_validate(dict(**{k:v for k,v in manifest.model_dump(mode="json").items() if k not in {"cases","reviews"}},
        cases=[updated.get(c.case_id,c).model_dump(mode="json") for c in manifest.cases],
        reviews=[r.model_dump(mode="json") for r in human]))
    output_dir.mkdir(parents=True,exist_ok=False)
    (output_dir/"gold").mkdir()
    for name,data in gold.items():
        (output_dir/name).write_bytes(data)
    (output_dir/"manifest.json").write_text(result.model_dump_json(indent=2),encoding="utf-8")
    report=evaluate_manifest(result)
    (output_dir/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    (output_dir/"report.md").write_text(render_report(report),encoding="utf-8")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="command",required=True)
    status=commands.add_parser("status");status.add_argument("bundle",type=Path)
    status.add_argument("--annotations",type=Path)
    for name in ("calibrate","evaluate","import-reviews"):
        command=commands.add_parser(name)
        command.add_argument("bundle",type=Path);command.add_argument("annotations",type=Path)
        if name=="evaluate":command.add_argument("policy",type=Path)
        if name=="import-reviews":command.add_argument("manifest",type=Path)
        command.add_argument("output_dir",type=Path)
    args=parser.parse_args()
    bundle=QAReviewBundle.model_validate_json(args.bundle.read_text("utf-8"))
    if args.command=="status":
        labels=json.loads(args.annotations.read_text("utf-8")) if args.annotations else ()
        print(json.dumps(review_status(bundle,labels),ensure_ascii=False));return
    annotations=json.loads(args.annotations.read_text("utf-8"))
    if args.command=="import-reviews":
        manifest=EvaluationManifest.model_validate_json(args.manifest.read_text("utf-8"))
        import_reviews(bundle,annotations,manifest,args.output_dir);return
    if args.command=="calibrate":
        policy,result=calibrate(bundle,annotations)
    else:
        policy=CalibrationPolicy.model_validate_json(args.policy.read_text("utf-8"))
        result=evaluate_policy(bundle,annotations,policy)
    args.output_dir.mkdir(parents=True,exist_ok=False)
    if args.command=="calibrate":
        (args.output_dir/"policy.json").write_text(policy.model_dump_json(indent=2),encoding="utf-8")
    (args.output_dir/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()

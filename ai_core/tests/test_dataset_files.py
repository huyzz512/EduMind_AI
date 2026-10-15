"""Manifest file validation uses actual generated PDFs and explicit permissions."""

from hashlib import sha256
import json

import pymupdf
import pytest
from pydantic import ValidationError

from edumind_ai_core.contracts.dataset import DatasetDocument, DatasetManifest, DatasetSplit
from edumind_ai_core.dataset.files import DatasetFileValidator, compute_file_sha256, load_dataset_file
from edumind_ai_core.dataset.splitting import find_group_leakage, split_dataset


def metadata(document_id="doc",**overrides):
    values=dict(document_id=document_id,title="Synthetic fixture",source="developer generated",
                local_reference="fixture.pdf",sha256="a"*64,language="vi",domain="fixture",topic="networks",
                permission_status="permitted",permission_evidence="developer-generated synthetic fixture")
    values.update(overrides)
    return values


def create_pdf(path,blank=False):
    with pymupdf.open() as doc:
        page=doc.new_page()
        if not blank:
            page.insert_text((40,40),"Synthetic source content.")
        data=doc.tobytes()
    path.write_bytes(data)
    return sha256(data).hexdigest()


def test_json_and_jsonl_import_keep_invalid_record_diagnostics(tmp_path):
    entries=[metadata(),{"title":"missing mandatory fields"},metadata("other"),metadata()]
    path=tmp_path/"manifest.json"
    path.write_text(json.dumps({"dataset_version":"fixture-v1","documents":entries}),encoding="utf-8")
    result=load_dataset_file(path)
    assert [doc.document_id for doc in result.manifest.documents]==["doc","other"]
    assert [record.record_number for record in result.invalid_records]==[2,4]
    lines=tmp_path/"manifest.jsonl"
    lines.write_text(json.dumps(metadata())+"\ninvalid-json\n"+json.dumps(metadata("other")),encoding="utf-8")
    imported=load_dataset_file(lines,dataset_version="fixture-v1")
    assert len(imported.manifest.documents)==2 and imported.invalid_records[0].record_number==2
    with pytest.raises(ValueError):
        load_dataset_file(lines)


def test_manifest_import_bad_envelope_invalid_json_and_unknown_version_fail(tmp_path):
    path=tmp_path/"bad.json"
    path.write_text("{invalid",encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_dataset_file(path)
    path.write_text('{"dataset_version":"fixture","schema_version":"unsupported","documents":[]}',encoding="utf-8")
    with pytest.raises(ValidationError):
        load_dataset_file(path)
    path.write_text('{"dataset_version":"fixture","documents":{}}',encoding="utf-8")
    with pytest.raises(ValueError):
        load_dataset_file(path)


def test_streamed_hash_matches_actual_bytes_and_honors_size_limit(tmp_path):
    path=tmp_path/"content.bin"
    data=b"synthetic"*(300000)
    path.write_bytes(data)
    digest,size=compute_file_sha256(path)
    assert digest==sha256(data).hexdigest() and size==len(data)
    with pytest.raises(ValueError,match="too_large"):
        compute_file_sha256(path,max_bytes=100)
    with pytest.raises(ValueError):
        compute_file_sha256(path,max_bytes=True)


def test_actual_file_validation_pages_duplicates_topics_and_checksum(tmp_path):
    digest=create_pdf(tmp_path/"fixture.pdf")
    documents=(DatasetDocument(**metadata("one",sha256=digest,page_count=1)),
               DatasetDocument(**metadata("two",sha256=digest,page_count=1)),
               DatasetDocument(**metadata("mismatch",sha256="b"*64)))
    report=DatasetFileValidator().validate(DatasetManifest(dataset_version="fixture-v1",documents=documents),base_directory=tmp_path)
    assert report.status_counts["duplicate"]==2
    assert report.status_counts["invalid"]==1
    assert report.findings[0].actual_page_count==1
    assert report.findings[2].issues==("sha256_mismatch",)
    assert report.topic_counts=={"networks":3}
    assert report.total_verified_pages==2
    assert report.duplicate_groups==(("one","two","mismatch"),)


def test_unknown_restricted_storage_missing_and_corrupt_sources_have_distinct_statuses(tmp_path):
    bad=b"not a PDF"
    (tmp_path/"corrupt.pdf").write_bytes(bad)
    docs=(DatasetDocument(**metadata("unknown",permission_status="unverified")),
          DatasetDocument(**metadata("restricted",permission_status="restricted")),
          DatasetDocument(**metadata("stored",local_reference=None,storage_reference="opaque://caller")),
          DatasetDocument(**metadata("missing",local_reference="missing.pdf")),
          DatasetDocument(**metadata("corrupt",local_reference="corrupt.pdf",sha256=sha256(bad).hexdigest())))
    report=DatasetFileValidator().validate(DatasetManifest(dataset_version="fixture",documents=docs),base_directory=tmp_path)
    assert [item.status for item in report.findings]==["permission_unknown","invalid","needs_review","invalid","parsing_failed"]
    assert report.findings[0].actual_sha256 is None
    assert report.findings[-1].issues==("invalid_pdf",)


def test_declared_page_mismatch_blank_pdf_and_path_escape_need_attention(tmp_path):
    digest=create_pdf(tmp_path/"fixture.pdf")
    blank_digest=create_pdf(tmp_path/"blank.pdf",blank=True)
    docs=(DatasetDocument(**metadata("wrong-count",sha256=digest,page_count=2)),
          DatasetDocument(**metadata("blank",sha256=blank_digest,local_reference="blank.pdf")),
          DatasetDocument(**metadata("escape",local_reference="../outside.pdf")))
    report=DatasetFileValidator().validate(DatasetManifest(dataset_version="fixture",documents=docs),base_directory=tmp_path)
    assert [item.status for item in report.findings]==["invalid","needs_review","invalid"]
    assert report.findings[0].issues==("page_count_mismatch",)
    assert "no_text_layer" in report.findings[1].issues
    assert report.findings[2].issues==("local_reference_outside_dataset_root",)


def test_empty_dataset_reports_no_file_or_research_evaluation_claim(tmp_path):
    report=DatasetFileValidator().validate(DatasetManifest(dataset_version="fixture"),base_directory=tmp_path)
    assert report.total_documents==report.total_verified_pages==0
    assert not any(report.status_counts.values())
    assert report.evaluation_type=="file_validation"


def test_grouped_split_is_order_independent_deterministic_and_exact_leakage_free():
    docs=tuple(DatasetDocument(**metadata(str(i),sha256=sha256(str(i//2).encode()).hexdigest())) for i in range(12))
    manifest=DatasetManifest(dataset_version="fixture",documents=docs)
    result=split_dataset(manifest,seed=42,test_fraction=0.5)
    assert result==split_dataset(manifest,seed=42,test_fraction=0.5)
    reversed_result=split_dataset(DatasetManifest(dataset_version="fixture",documents=tuple(reversed(docs))),seed=42,test_fraction=0.5)
    assert {doc.document_id:doc.dataset_split for doc in result.documents}=={doc.document_id:doc.dataset_split for doc in reversed_result.documents}
    assert find_group_leakage(result)==()
    assert result.split_seed==42
    assert {doc.dataset_split for doc in split_dataset(manifest,test_fraction=0).documents}=={DatasetSplit.DEVELOPMENT}
    assert {doc.dataset_split for doc in split_dataset(manifest,test_fraction=1).documents}=={DatasetSplit.TEST}


def test_reviewed_groups_connect_exact_hash_groups_and_leakage_is_reported():
    docs=(DatasetDocument(**metadata("a",sha256="a"*64,dataset_split="development")),
          DatasetDocument(**metadata("b",sha256="b"*64,dataset_split="test")),
          DatasetDocument(**metadata("c",sha256="a"*64,dataset_split="test")))
    manifest=DatasetManifest(dataset_version="fixture",documents=docs)
    reviewed={"a":"reviewed-near-duplicate","b":"reviewed-near-duplicate"}
    assert find_group_leakage(manifest,reviewed_group_ids=reviewed)
    result=split_dataset(manifest,reviewed_group_ids=reviewed)
    assert len({doc.dataset_split for doc in result.documents})==1
    assert find_group_leakage(result,reviewed_group_ids=reviewed)==()
    with pytest.raises(ValueError):
        split_dataset(manifest,reviewed_group_ids={"nonexistent":"group"})
    with pytest.raises(ValueError):
        split_dataset(manifest,seed=True)

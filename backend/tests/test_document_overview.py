"""Read-only overview and source topic contracts; no paid providers."""
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import select, func, delete
from sqlalchemy.orm import Session
from test_learning import sample
from app.db.models import AIJobV2, LearningArtifact, SourceChunk
from app.services.document_topics import source_topics


def test_topics_only_use_source_and_remove_boilerplate():
    chunks=[SimpleNamespace(id="one",heading="EduMind AI / tài liệu kiểm thử",page_from=2,
        text="Khóa ngoại là thuộc tính tham chiếu khóa chính.\n2. Toàn vẹn tham chiếu\nNguồn: EduMind AI")]
    topics=source_topics("test.pdf",chunks,previous=["Bịa chủ đề", "Toàn vẹn tham chiếu"])
    labels=[x["label"] for x in topics]
    assert "Khóa ngoại" in labels and "Toàn vẹn tham chiếu" in labels
    assert not any("EduMind" in x or "Bịa" in x for x in labels)
    assert len(set(labels))==len(labels)
    assert all(x["chunk_id"]=="one" and x["page"]==2 for x in topics)


def test_overview_is_read_only_scoped_and_never_infers_semantic_edges(sample):
    c,engine,_,alice,bob,doc,_=sample
    url=f"/api/v1/learning/documents/{doc}/mindmap-overview"
    assert c.get(url).status_code==401
    assert c.get(url,headers=bob).status_code==404
    with Session(engine) as db:
        before=[db.scalar(select(func.count()).select_from(model)) for model in (AIJobV2,LearningArtifact)]
    with patch("app.services.mindmap_overview.public_generation",side_effect=AssertionError("No jobs should exist")):
        result=c.get(url,headers=alice)
    assert result.status_code==200, result.text
    data=result.json()
    assert data["status"]=="outline_only" and data["knowledge_map"] is None
    assert len(data["nodes"])>=2 and all(e["kind"]=="contains" for e in data["edges"])
    assert all(n["chunk_id"] in {None,"router","switch","dns"} for n in data["nodes"])
    with Session(engine) as db:
        assert before==[db.scalar(select(func.count()).select_from(model)) for model in (AIJobV2,LearningArtifact)]
    with Session(engine) as db:
        db.execute(delete(SourceChunk).where(SourceChunk.document_id==doc));db.commit()
    empty=c.get(url,headers=alice).json()
    assert empty["status"]=="insufficient_data" and empty["nodes"]==[]


def test_topic_endpoint_returns_actual_subjects_only(sample):
    c,_,_,alice,bob,doc,_=sample
    url=f"/api/v1/learning/documents/{doc}/topic-suggestions"
    assert c.get(url,headers=bob).status_code==404
    result=c.get(url,headers=alice)
    assert result.status_code==200
    assert {"Router","Switch","DNS"}.issubset(set(result.json()["topics"]))


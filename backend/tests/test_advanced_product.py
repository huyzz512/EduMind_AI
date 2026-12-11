"""Owner opt-in, public snapshots, server-only keys and real activity. No paid calls."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func, event
from sqlalchemy.orm import Session
from test_learning import sample, body
from app.db.models import CommunitySet, CommunityVote, CommunityStudy, Document, DocumentPage, LearningArtifact, LearnerMastery, SourceChunk
from app.services.study_activity import aggregate_activity
from app.services.community import current_artifacts


def prepared(sample, kind="flashcard", *, real=True):
    client, engine, _, alice, _, document, _ = sample
    response = client.post(f"/api/v1/learning/documents/{document}/generate", headers=alice, json=body(kind))
    assert response.status_code == 200, response.text
    with Session(engine) as db:
        artifact = db.get(LearningArtifact, response.json()["id"])
        artifact.validation_status = "accepted"
        artifact.mode = "real_model" if real else "fixture_test"
        artifact.quality_json = {**artifact.quality_json, "validation_status": "accepted"}
        db.commit()
        return artifact.id


def publish(sample, ids, headers=None, **changes):
    client, _, _, alice, _, document, _ = sample
    return client.post(f"/api/v1/documents/{document}/community", headers=headers or alice,
        json={"title": "Mạng máy tính — ôn tập", "artifact_ids": ids, "confirm_rights": True, **changes})


def test_publication_requires_owner_explicit_consent_real_gate_and_valid_sources(sample):
    c, engine, _, alice, bob, doc, _ = sample
    artifact = prepared(sample, real=False)
    assert publish(sample, [artifact], headers=bob).status_code == 404
    assert publish(sample, [artifact], confirm_rights=False).status_code == 403
    assert publish(sample, [artifact]).status_code == 409  # fixture cannot be published
    assert publish(sample, ["foreign-or-missing"]).status_code == 404
    with Session(engine) as db:
        row = db.get(LearningArtifact, artifact); row.mode = "real_model"; db.commit()
    options = c.get(f"/api/v1/documents/{doc}/community", headers=alice).json()
    assert options["eligible"][0]["id"] == artifact
    with Session(engine) as db:
        row = db.get(LearningArtifact, artifact); row.validation_status = "needs_review"; db.commit()
    assert publish(sample, [artifact]).status_code == 409
    with Session(engine) as db:
        row = db.get(LearningArtifact, artifact); row.validation_status = "accepted"
        row.quality_json = {**row.quality_json, "source_revision_sha256": "stale"}; db.commit()
    assert publish(sample, [artifact]).status_code == 409
    assert c.get("/api/v1/community").status_code == 401


def test_shared_flashcards_remain_readonly_private_pdf_and_votes_receipts_are_unique(sample):
    c, engine, _, alice, bob, doc, _ = sample
    artifact = prepared(sample)
    published = publish(sample, [artifact]); assert published.status_code == 201, published.text
    set_id = published.json()["id"]
    again = publish(sample, [artifact]); assert again.status_code == 201 and again.json()["id"] == set_id
    response = c.get(f"/api/v1/community/{set_id}", headers=bob)
    assert response.status_code == 200 and response.json()["flashcards"]
    text = response.text
    for field in ("document_id", "owner_id", "storage_ref", "source_revisions", "source_references", "reporter_id"):
        assert f'"{field}"' not in text
    assert c.get(f"/api/v1/documents/{doc}/file", headers=bob).status_code == 404
    for _ in range(2):
        assert c.put(f"/api/v1/community/{set_id}/vote", headers=bob, json={"voted": True}).json()["votes"] == 1
        assert c.post(f"/api/v1/community/{set_id}/study", headers=bob).json()["study_count"] == 1
    assert c.put(f"/api/v1/community/{set_id}/vote", headers=alice, json={"voted": True}).status_code == 403
    assert c.put(f"/api/v1/community/{set_id}/vote", headers=bob, json={"voted": False}).json()["votes"] == 0
    assert c.delete(f"/api/v1/community/{set_id}", headers=bob).status_code == 404
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(LearnerMastery)) == 0
        assert db.scalar(select(func.count()).select_from(CommunityStudy)) == 1
    assert c.delete(f"/api/v1/community/{set_id}", headers=alice).status_code == 204
    assert c.get(f"/api/v1/community/{set_id}", headers=bob).status_code == 404
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(CommunityStudy)) == 0


def test_shared_quiz_hides_keys_until_valid_complete_server_submission_and_never_updates_bkt(sample):
    c, engine, _, alice, bob, _, _ = sample
    artifact = prepared(sample, "mcq")
    publication = publish(sample, [artifact]); assert publication.status_code == 201, publication.text
    set_id = publication.json()["id"]
    public = c.get(f"/api/v1/community/{set_id}", headers=bob).json()
    question = public["questions"][0]
    assert set(question) == {"id", "question_text", "options", "topic"}
    assert "correct_option_id" not in str(public) and "explanation" not in str(public)
    with Session(engine) as db:
        row = db.get(CommunitySet, set_id); key = row.snapshot_json["questions"][0]["correct_option_id"]
        snapshot = deepcopy(row.snapshot_json)
    answer = {"item_id": question["id"], "selected_option_id": key}
    for answers in ([], [answer, answer], [{**answer, "selected_option_id": "made-up"}], [{**answer, "item_id": "other"}]):
        assert c.post(f"/api/v1/community/{set_id}/quiz", headers=bob, json={"answers": answers}).status_code == 422
    assert c.post(f"/api/v1/community/{set_id}/study", headers=bob).status_code == 409
    for _ in range(2):
        result = c.post(f"/api/v1/community/{set_id}/quiz", headers=bob, json={"answers": [answer]})
        assert result.status_code == 200 and result.json()["score_percent"] == 100
        assert result.json()["answers"][0]["explanation"]
    with Session(engine) as db:
        assert db.get(CommunitySet, set_id).snapshot_json == snapshot
        assert db.scalar(select(func.count()).select_from(CommunityStudy)) == 1
        assert db.scalar(select(func.count()).select_from(LearnerMastery)) == 0


def test_changed_source_or_gate_hides_publication_but_owner_can_withdraw(sample):
    c, engine, _, alice, bob, doc, _ = sample
    artifact = prepared(sample)
    set_id = publish(sample, [artifact]).json()["id"]
    with Session(engine) as db:
        row = db.get(Document, doc); row.sha256 = "c" * 64; db.commit()
    assert c.get(f"/api/v1/community/{set_id}", headers=bob).status_code == 404
    assert c.get("/api/v1/community", headers=bob).json()["items"] == []
    assert c.put(f"/api/v1/community/{set_id}/vote", headers=bob, json={"voted": True}).status_code == 404
    options = c.get(f"/api/v1/documents/{doc}/community", headers=alice).json()
    assert options["stale"] and options["publication"]["id"] == set_id
    assert c.delete(f"/api/v1/community/{set_id}", headers=alice).status_code == 204


def test_source_chunk_corruption_disables_shared_snapshot_even_with_unchanged_document_hash(sample):
    c, engine, _, _, bob, doc, _ = sample
    set_id = publish(sample, [prepared(sample)]).json()["id"]
    with Session(engine) as db:
        for chunk in db.scalars(select(SourceChunk).where(SourceChunk.document_id == doc)):
            chunk.text = "Source replaced without valid evidence"
        db.commit()
    assert c.get(f"/api/v1/community/{set_id}", headers=bob).status_code == 404


def test_activity_uses_vietnam_day_boundary_preserves_yesterday_streak_and_no_fake_events():
    now = datetime(2026, 12, 11, 1, tzinfo=timezone.utc)
    # 18:00 UTC is already tomorrow in Vietnam. Include duplicate same-day events.
    events = [datetime(2026, 12, 3 + day, 18, tzinfo=timezone.utc) for day in range(7)]
    events += [events[-1], now + timedelta(days=1)]
    result = aggregate_activity(events, correct_answers=3, completed_quizzes=2, verified_reviews=1, conquered=True, now=now)
    assert result["current_streak"] == 7 and result["longest_streak"] == 7
    assert result["xp"] == 45 and len(result["days"]) == 84
    assert result["days"][-1] == {"date": "2026-12-11", "count": 0}
    assert result["days"][-2]["count"] == 2
    assert all(badge["earned"] for badge in result["badges"])
    empty = aggregate_activity([], correct_answers=0, completed_quizzes=0, verified_reviews=0, conquered=False, now=now)
    assert empty["xp"] == empty["current_streak"] == 0
    assert not any(day["count"] for day in empty["days"])


def test_dashboard_activity_excludes_other_accounts_and_unsubmitted_work(sample):
    c, _, _, alice, bob, _, _ = sample
    for headers in (alice, bob):
        result = c.get("/api/v1/dashboard/me/overview", headers=headers)
        assert result.status_code == 200
        activity = result.json()["activity"]
        assert len(activity["days"]) == 84 and activity["xp"] == activity["current_streak"] == 0


def test_retrieval_style_contract_is_closed_and_keeps_external_consent(sample):
    c, _, _, alice, _, doc, _ = sample
    request = {"query": "Router là gì?", "document_ids": [doc], "response_style": "socratic"}
    assert c.post("/api/v1/retrieval/answer", headers=alice, json=request).status_code == 403
    assert c.post("/api/v1/retrieval/answer", headers=alice, json={**request, "response_style": "reveal_answer"}).status_code == 422


def test_shared_source_validation_batches_chunks_instead_of_querying_each_artifact(sample):
    _, engine, _, _, _, _, _ = sample
    publication = publish(sample, [prepared(sample), prepared(sample, "mcq")])
    assert publication.status_code == 201, publication.text
    with Session(engine) as db:
        row = db.get(CommunitySet, publication.json()["id"])
        queries = []
        def record(_connection, _cursor, statement, _parameters, _context, _many):
            queries.append(statement)
        event.listen(engine, "before_cursor_execute", record)
        try:
            assert len(current_artifacts(db, row)) == 2
            assert len(queries) <= 3  # Document, artifacts and every required chunk in one read.
        finally: event.remove(engine, "before_cursor_execute", record)


def test_reader_target_uses_existing_exact_page_spans_to_disambiguate_repeated_quotes(sample):
    c, engine, _, alice, _, doc, _ = sample
    artifact = prepared(sample)
    source = c.get(f"/api/v1/learning/documents/{doc}/artifacts/{artifact}/sources", headers=alice)
    assert source.status_code == 200, source.text
    ref = source.json()["references"][0]
    with Session(engine) as db:
        chunk = db.get(SourceChunk, ref["source_chunk_id"])
        prefix = "😀 " + chunk.text + "\n"
        db.add(DocumentPage(document_id=doc, page_number=1, raw_text=prefix + chunk.text,
            cleaned_text=chunk.text, needs_ocr=False, diagnostics={}))
        chunk.source_spans = [{"block_id": chunk.source_block_ids[0], "page_number": 1,
            "chunk_start": 0, "chunk_end": len(chunk.text), "raw_start": len(prefix), "raw_end": len(prefix) + len(chunk.text),
            "mapping_status": "exact"}]
        db.commit()
    source = c.get(f"/api/v1/learning/documents/{doc}/artifacts/{artifact}/sources", headers=alice).json()
    target = source["references"][0]["reader_target"]
    assert target["page"] == 1 and target["rawStart"] >= len(prefix)
    with Session(engine) as db:
        page = db.scalar(select(DocumentPage).where(DocumentPage.document_id == doc))
        assert page.raw_text[target["rawStart"]:target["rawEnd"]] == target["quote"]
        chunk = db.get(SourceChunk, ref["source_chunk_id"])
        chunk.source_spans = [{**chunk.source_spans[0], "mapping_status": "unknown"}]; db.commit()
    source = c.get(f"/api/v1/learning/documents/{doc}/artifacts/{artifact}/sources", headers=alice).json()
    assert "reader_target" not in source["references"][0]

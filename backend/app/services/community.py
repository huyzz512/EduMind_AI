"""Community publication is an application concern, independent of AI Core/BKT."""
from fastapi import HTTPException
from sqlalchemy import select, func
from edumind_ai_core.contracts.content import LearningContentCandidate
from app.db.models import CommunitySet, CommunityStudy, CommunityVote, ContentReview, Document, LearningArtifact, SourceChunk
from app.services.content_review import revision
from app.services.learning_sources import verified_source_references


def current_artifacts(db, row):
    if not isinstance(row.source_revisions, dict) or not row.source_revisions: return None
    document = db.get(Document, row.document_id)
    if document is None or document.owner_id != row.owner_id or document.status != "processed": return None
    artifacts = db.scalars(select(LearningArtifact).where(LearningArtifact.document_id == document.id,
        LearningArtifact.id.in_(row.source_revisions))).all()
    if len(artifacts) != len(row.source_revisions): return None
    required_by_id = {}
    references = []
    for artifact in artifacts:
        if (artifact.validation_status != "accepted" or artifact.mode != "real_model"
                or artifact.artifact_type not in {"flashcard", "mcq"}
                or not isinstance(artifact.quality_json, dict)
                or revision(document, artifact) != row.source_revisions[artifact.id]): return None
        try: candidate = LearningContentCandidate.model_validate(artifact.candidate_json)
        except (TypeError, ValueError): return None
        required_by_id[artifact.id] = set(candidate.payload.evidence_ids)
        raw = artifact.quality_json.get("source_references")
        if isinstance(raw, list): references.extend(raw)
    # One bounded DB read for all quotes; reuse the Reader's exact evidence validator.
    chunk_ids = {ref.get("source_chunk_id") for ref in references
        if isinstance(ref, dict) and isinstance(ref.get("source_chunk_id"), str)}
    chunks = {chunk.id: chunk for chunk in db.scalars(select(SourceChunk).where(
        SourceChunk.document_id == document.id, SourceChunk.id.in_(chunk_ids))).all()}
    for artifact in artifacts:
        required = required_by_id[artifact.id]
        actual = {source["evidence_id"] for source in verified_source_references(document, artifact, chunks)["references"]}
        if not required or not required.issubset(actual): return None
    return artifacts


def get_set(db, set_id, *, lock=False):
    stmt = select(CommunitySet).where(CommunitySet.id == set_id)
    if lock: stmt = stmt.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(stmt)
    if row is None or current_artifacts(db, row) is None:
        raise HTTPException(404, "Bộ học liệu đã được thu hồi hoặc nguồn không còn hợp lệ.")
    return row


def summary(db, row, user_id):
    return {"id": row.id, "title": row.title, "created_at": row.created_at,
        "is_owner": row.owner_id == user_id,
        "flashcard_count": len(row.snapshot_json["flashcards"]), "quiz_count": len(row.snapshot_json["questions"]),
        "verified_notes": row.snapshot_json["verified_notes"],
        "study_count": db.scalar(select(func.count()).select_from(CommunityStudy).where(CommunityStudy.set_id == row.id)),
        "votes": db.scalar(select(func.count()).select_from(CommunityVote).where(CommunityVote.set_id == row.id)),
        "voted": db.get(CommunityVote, (row.id, user_id)) is not None,
        "studied": db.get(CommunityStudy, (row.id, user_id)) is not None}


def detail(db, row, user_id):
    # Explicit allow-list: no source PDF/filename, owner identity, raw quotes or answer key.
    return {**summary(db, row, user_id), "flashcards": row.snapshot_json["flashcards"],
        "questions": [{key: question[key] for key in ("id", "question_text", "options", "topic")}
                      for question in row.snapshot_json["questions"]]}


def publish(db, user_id, document_id, data):
    document = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user_id).with_for_update())
    if document is None: raise HTTPException(404, "Không tìm thấy tài liệu.")
    if not data.confirm_rights: raise HTTPException(403, "Cần xác nhận quyền chia sẻ và công bố nội dung.")
    ids = sorted(set(data.artifact_ids))
    artifacts = db.scalars(select(LearningArtifact).where(LearningArtifact.document_id == document_id,
        LearningArtifact.id.in_(ids)).order_by(LearningArtifact.id).with_for_update()).all()
    if len(artifacts) != len(ids): raise HTTPException(404, "Không tìm thấy học liệu được chọn.")
    row = CommunitySet(owner_id=user_id, document_id=document_id, title=data.title.strip(),
        source_revisions={item.id: revision(document, item) for item in artifacts}, snapshot_json={})
    if current_artifacts(db, row) is None:
        raise HTTPException(409, "Chỉ chia sẻ học liệu AI thật đã đạt kiểm định, có dẫn chứng còn hợp lệ.")
    old = db.scalar(select(CommunitySet).where(CommunitySet.document_id == document_id))
    if old:
        if old.source_revisions == row.source_revisions and old.title == row.title: return detail(db, old, user_id)
        raise HTTPException(409, "Hãy thu hồi bản cũ trước khi công bố một bộ học liệu khác.")
    snapshot = {"flashcards": [], "questions": [], "verified_notes": 0}
    for artifact in artifacts:
        try: candidate = LearningContentCandidate.model_validate(artifact.candidate_json)
        except (ValueError, TypeError): raise HTTPException(409, "Học liệu không đúng hợp đồng dữ liệu.") from None
        payload = candidate.payload.model_dump(mode="json")
        notes = db.scalars(select(ContentReview).where(ContentReview.artifact_id == artifact.id,
            ContentReview.target_revision == row.source_revisions[artifact.id], ContentReview.status == "verified")
            .order_by(ContentReview.published_version)).all()
        snapshot["verified_notes"] += len(notes)
        if artifact.artifact_type == "flashcard":
            snapshot["flashcards"].append({"id": f"f{len(snapshot['flashcards']) + 1}", "front": payload["front"],
                "back": payload["back"], "topic": artifact.topic,
                "notes": [note.verified_note for note in notes if note.verified_note]})
        else:
            snapshot["questions"].append({"id": f"q{len(snapshot['questions']) + 1}", "question_text": payload["question_text"],
                "options": [{"option_id": option["option_id"], "text": option["text"]} for option in payload["options"]],
                "correct_option_id": payload["correct_option_id"], "explanation": payload["explanation"], "topic": artifact.topic})
    row.snapshot_json = snapshot
    db.add(row); db.commit()
    return detail(db, row, user_id)


def record_study(db, row, user_id):
    if user_id != row.owner_id and db.get(CommunityStudy, (row.id, user_id)) is None:
        db.add(CommunityStudy(set_id=row.id, user_id=user_id)); db.flush()


def grade(db, row, user_id, answers):
    questions = row.snapshot_json["questions"]
    selections = {answer.item_id: answer.selected_option_id for answer in answers}
    if not questions or len(answers) != len(selections) or set(selections) != {question["id"] for question in questions}:
        raise HTTPException(422, "Hãy trả lời đầy đủ mỗi câu hỏi đúng một lần.")
    result = []
    for question in questions:
        selected = selections[question["id"]]
        if selected not in {option["option_id"] for option in question["options"]}:
            raise HTTPException(422, "Phương án trả lời không hợp lệ.")
        result.append({"id": question["id"], "is_correct": selected == question["correct_option_id"],
            "correct_option_id": question["correct_option_id"], "explanation": question["explanation"]})
    record_study(db, row, user_id); db.commit()
    return {"answers": result, "score_percent": round(100 * sum(answer["is_correct"] for answer in result) / len(result), 1)}

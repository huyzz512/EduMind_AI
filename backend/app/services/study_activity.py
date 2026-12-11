"""Product rewards from real, owner-scoped events; never changes learner mastery."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from app.db.models import AIQuizSubmissionV2, CommunityStudy, ContentReview, Document, QuizSession

VIETNAM = timezone(timedelta(hours=7))


def aggregate_activity(events, *, correct_answers, completed_quizzes, verified_reviews, conquered, now=None):
    today = (now or datetime.now(timezone.utc)).astimezone(VIETNAM).date()
    counts = Counter()
    for stamp in events:
        if stamp is None: continue
        if stamp.tzinfo is None: stamp = stamp.replace(tzinfo=timezone.utc)
        day = stamp.astimezone(VIETNAM).date()
        if day <= today: counts[day] += 1
    current = 0
    cursor = today if today in counts else today - timedelta(days=1)
    while cursor in counts:
        current += 1; cursor -= timedelta(days=1)
    longest = run = 0
    last = None
    for day in sorted(counts):
        run = run + 1 if last is not None and day == last + timedelta(days=1) else 1
        longest = max(longest, run); last = day
    return {"timezone": "Asia/Ho_Chi_Minh", "current_streak": current, "longest_streak": longest,
        "xp": correct_answers * 10 + completed_quizzes * 5 + verified_reviews * 5,
        "days": [{"date": (today - timedelta(days=83 - index)).isoformat(),
                  "count": counts[today - timedelta(days=83 - index)]} for index in range(84)],
        "badges": [
            {"id": "verifier", "label": "Người kiểm chứng dữ liệu", "earned": verified_reviews > 0,
             "criterion": "Đã xác minh ít nhất một góp ý của người khác bằng quyền người duyệt."},
            {"id": "streak7", "label": "7 ngày bền bỉ", "earned": longest >= 7,
             "criterion": "Có hoạt động học được ghi nhận trong 7 ngày liên tiếp."},
            {"id": "conqueror", "label": "Chinh phục tài liệu", "earned": conquered,
             "criterion": "Hoàn thành ít nhất một Quiz với điểm từ 80%."}],
        "xp_rule": "10 XP/câu đúng + 5 XP/Quiz đã nộp + 5 XP/góp ý đã xác minh. Lượt xem trang không được tính."}


def study_activity(db, user_id, correct_answers, completed_quizzes):
    sessions = db.scalars(select(QuizSession).join(Document, Document.id == QuizSession.document_id).where(
        QuizSession.owner_id == user_id, Document.owner_id == user_id, QuizSession.status == "submitted",
        QuizSession.correct_count.is_not(None), QuizSession.total_questions > 0, QuizSession.submitted_at.is_not(None))).all()
    v2 = db.scalars(select(AIQuizSubmissionV2).join(Document, Document.id == AIQuizSubmissionV2.document_id).where(
        AIQuizSubmissionV2.owner_id == user_id, Document.owner_id == user_id)).all()
    valid_v2 = [row for row in v2 if type(row.result_json.get("total_questions")) is int
        and type(row.result_json.get("correct_count")) is int and row.result_json["total_questions"] > 0
        and 0 <= row.result_json["correct_count"] <= row.result_json["total_questions"]]
    verified = db.scalars(select(ContentReview).where(ContentReview.reviewer_id == user_id,
        ContentReview.reporter_id != user_id, ContentReview.status == "verified")).all()
    community = db.scalars(select(CommunityStudy.created_at).where(CommunityStudy.user_id == user_id)).all()
    conquered = any(row.correct_count / row.total_questions >= .8 for row in sessions) or any(
        row.result_json["correct_count"] / row.result_json["total_questions"] >= .8 for row in valid_v2)
    return aggregate_activity([*(row.submitted_at for row in sessions), *(row.created_at for row in valid_v2),
        *(row.reviewed_at for row in verified), *community], correct_answers=correct_answers,
        completed_quizzes=completed_quizzes, verified_reviews=len(verified), conquered=conquered)

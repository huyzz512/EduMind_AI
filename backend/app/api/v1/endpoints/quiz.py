"""JWT-protected quiz endpoints: answer key is withheld until grading."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.dependencies import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.quiz import (CreateQuizRequest, SubmitQuizRequest, QuizSessionResponse,
    QuizResultResponse, QuizHistoryItem, MasteryResponse, RecommendationResponse, ReviewTarget)
from app.services.quiz import (owned_session, start_quiz, submit_quiz, to_session_response,
    list_history, list_mastery, recommend_quiz, review_targets, _result)

router = APIRouter(prefix="/quiz", tags=["Quiz / BKT / Recommendations"])

@router.post("/documents/{document_id}/sessions", response_model=QuizSessionResponse, status_code=201)
def create_quiz(document_id: str, data: CreateQuizRequest,
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    return start_quiz(db, user.id, document_id, data)

@router.get("/sessions/{session_id}", response_model=QuizSessionResponse)
def get_quiz(session_id: str, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    return to_session_response(db, owned_session(db, user.id, session_id))

@router.post("/sessions/{session_id}/submit", response_model=QuizResultResponse)
def submit(session_id: str, data: SubmitQuizRequest,
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    return submit_quiz(db, user.id, session_id, data)

@router.get("/sessions/{session_id}/result", response_model=QuizResultResponse)
def result(session_id: str, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    session = owned_session(db, user.id, session_id)
    if session.status != "submitted":
        raise HTTPException(status_code=409, detail="Complete the quiz before accessing answers")
    return _result(db, session)

@router.get("/me/history", response_model=list[QuizHistoryItem])
def history(user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    return list_history(db, user.id)

@router.get("/me/mastery", response_model=list[MasteryResponse])
def mastery(user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    return list_mastery(db, user.id)

@router.get("/me/review-targets", response_model=list[ReviewTarget])
def priorities(user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    return review_targets(db, user.id)

@router.post("/documents/{document_id}/recommendations", response_model=RecommendationResponse)
def recommendations(document_id: str, data: CreateQuizRequest,
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    return recommend_quiz(db, user.id, document_id, data)

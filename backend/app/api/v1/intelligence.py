from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_user
from app.core.database import get_db
from app.models.auth import User
from app.models.intelligence import MistakeRecord, Recommendation, StudentAttempt, SubmittedSolution, TestResult
from app.models.knowledge import Chapter, Question
from app.services.analytics_engine import (
    build_dashboard_payload,
    build_mistake_dna_payload,
    build_performance_intelligence_payload,
    refresh_recommendations,
)

router = APIRouter(prefix="/intelligence", tags=["Student Intelligence"])


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db), user: User = Depends(require_user)):
    return build_dashboard_payload(db, user.id)


@router.get("/mistake-dna")
def get_mistake_dna(db: Session = Depends(get_db), user: User = Depends(require_user)):
    return build_mistake_dna_payload(db, user.id)


@router.patch("/mistakes/{mistake_id}/resolve")
def resolve_mistake(mistake_id: str, db: Session = Depends(get_db), user: User = Depends(require_user)):
    rec = db.execute(
        select(MistakeRecord).where(MistakeRecord.id == mistake_id, MistakeRecord.user_id == user.id)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Mistake record not found.")
    rec.resolved = True
    refresh_recommendations(db, user.id)
    db.commit()
    return {"id": rec.id, "resolved": True}


@router.get("/performance")
def get_performance(db: Session = Depends(get_db), user: User = Depends(require_user)):
    return build_performance_intelligence_payload(db, user.id)


@router.post("/recommendations/{rec_id}/complete")
def complete_recommendation(rec_id: str, db: Session = Depends(get_db), user: User = Depends(require_user)):
    rec = db.execute(
        select(Recommendation).where(Recommendation.id == rec_id, Recommendation.user_id == user.id)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    rec.is_completed = True
    db.commit()
    return {"id": rec.id, "is_completed": True}


@router.get("/study-history")
def get_study_history(db: Session = Depends(get_db), user: User = Depends(require_user)):
    attempts = db.execute(
        select(StudentAttempt)
        .where(StudentAttempt.user_id == user.id)
        .order_by(desc(StudentAttempt.attempted_at))
        .limit(40)
    ).scalars().all()
    q_ids = {a.question_id for a in attempts}
    questions = (
        {q.id: q for q in db.execute(select(Question).where(Question.id.in_(q_ids))).scalars().all()}
        if q_ids
        else {}
    )
    chapters = {c.id: c.name for c in db.execute(select(Chapter)).scalars().all()}
    solutions = db.execute(
        select(SubmittedSolution)
        .where(SubmittedSolution.user_id == user.id)
        .order_by(desc(SubmittedSolution.created_at))
        .limit(20)
    ).scalars().all()
    tests = db.execute(
        select(TestResult).where(TestResult.user_id == user.id).order_by(desc(TestResult.completed_at)).limit(20)
    ).scalars().all()

    return {
        "attempts": [
            {
                "id": a.id,
                "question_code": questions[a.question_id].question_code if a.question_id in questions else "Unknown",
                "chapter_name": chapters.get(questions[a.question_id].chapter_id, "") if a.question_id in questions else "",
                "is_correct": a.is_correct,
                "score_awarded": a.score_awarded,
                "time_spent_seconds": a.time_spent_seconds,
                "attempted_at": a.attempted_at.isoformat(),
            }
            for a in attempts
        ],
        "solutions": [
            {
                "id": s.id,
                "student_answer_text": s.student_answer_text,
                "status": s.status,
                "created_at": s.created_at.isoformat(),
            }
            for s in solutions
        ],
        "tests": [
            {
                "id": t.id,
                "score_awarded": t.score_awarded,
                "max_score": t.max_score,
                "accuracy": t.accuracy,
                "completed_at": t.completed_at.isoformat(),
            }
            for t in tests
        ],
    }

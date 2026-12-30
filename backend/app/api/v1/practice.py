from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user
from app.core.database import get_db
from app.models.auth import User
from app.models.intelligence import MockTest, PracticeSession, StudentAttempt, TestResult
from app.models.knowledge import Question
from app.services.analytics_engine import (
    record_mistake,
    refresh_recommendations,
    select_adaptive_questions,
    update_mastery_from_attempt,
)
from app.services.math_verifier import verify_expressions

router = APIRouter(prefix="/practice", tags=["Adaptive Practice Engine"])


class AttemptSubmitRequest(BaseModel):
    question_id: str
    submitted_answer: str | list[str]
    time_spent_seconds: float = Field(ge=0.0, le=7200.0, default=60.0)
    confidence_self_report: Optional[int] = Field(default=None, ge=1, le=5)
    hints_used: int = Field(default=0, ge=0, le=10)
    practice_session_id: Optional[str] = None
    mistake_reason_tag: Optional[str] = Field(default=None, max_length=64)


class PracticeSessionCreate(BaseModel):
    mode: str = Field(default="adaptive", pattern="^(chapter|topic|mixed|timed|adaptive)$")
    exam_level: str = Field(default="both", pattern="^(jee_main|jee_advanced|both)$")
    subject_id: Optional[str] = None
    chapter_id: Optional[str] = None
    topic_id: Optional[str] = None
    time_limit_seconds: Optional[int] = Field(default=None, ge=60, le=10800)


class MockTestSubmitRequest(BaseModel):
    answers: dict[str, str | list[str]]
    time_taken_seconds: float = Field(ge=0.0, le=14400.0, default=0.0)


def _serialize_question_safe(q: Question, priority_score: Optional[float] = None, reason: Optional[str] = None) -> dict:
    payload = {
        "id": q.id,
        "question_code": q.question_code,
        "question_type": q.question_type,
        "exam_level": q.exam_level,
        "difficulty": q.difficulty,
        "expected_time_seconds": q.expected_time_seconds,
        "prompt_markdown": q.prompt_markdown,
        "is_ai_generated": q.is_ai_generated,
        "verification_status": q.verification_status,
        "subject": {"id": q.subject.id, "code": q.subject.code, "name": q.subject.name},
        "chapter": {"id": q.chapter.id, "code": q.chapter.code, "name": q.chapter.name},
        "topic": {"id": q.topic.id, "code": q.topic.code, "name": q.topic.name},
        "source": {"name": q.source.name, "source_type": q.source.source_type},
        "options": [{"id": o.id, "label": o.label, "content_markdown": o.content_markdown} for o in q.options],
    }
    if priority_score is not None:
        payload["adaptive_score"] = priority_score
    if reason is not None:
        payload["selection_reason"] = reason
    return payload


def _grade_question(q: Question, raw_answer: str | list[str]) -> tuple[bool, float, float, str]:
    max_score = 4.0
    if q.question_type == "mcq_single":
        expected = str(q.correct_answer_json.get("value", "")).strip().upper()
        submitted = (raw_answer[0] if isinstance(raw_answer, list) and raw_answer else str(raw_answer)).strip().upper()
        correct = submitted == expected
        score = 4.0 if correct else -1.0
        return correct, score, max_score, expected

    if q.question_type == "mcq_multi":
        expected_list = sorted(str(v).strip().upper() for v in q.correct_answer_json.get("values", []))
        if isinstance(raw_answer, list):
            sub_list = sorted(str(v).strip().upper() for v in raw_answer if str(v).strip())
        else:
            sub_list = sorted(s.strip().upper() for s in str(raw_answer).split(",") if s.strip())
        correct = sub_list == expected_list
        score = 4.0 if correct else -1.0
        return correct, score, max_score, ",".join(expected_list)

    # Numerical / algebraic answer verified via SymPy
    expected_str = str(q.correct_answer_json.get("value", "")).strip()
    sub_str = str(raw_answer[0] if isinstance(raw_answer, list) else raw_answer).strip()
    tol = float(q.numerical_tolerance or 1e-2)
    vr = verify_expressions(sub_str, expected_str, tolerance=tol)
    correct = bool(vr.is_equivalent)
    score = 4.0 if correct else 0.0
    return correct, score, max_score, expected_str


@router.get("/adaptive-queue")
def get_adaptive_queue(
    limit: int = Query(default=10, ge=1, le=25),
    subject_id: Optional[str] = Query(default=None),
    chapter_id: Optional[str] = Query(default=None),
    topic_id: Optional[str] = Query(default=None),
    exam_level: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    ranked = select_adaptive_questions(
        db=db,
        user_id=user.id,
        limit=limit,
        subject_id=subject_id,
        chapter_id=chapter_id,
        topic_id=topic_id,
        exam_level=exam_level,
    )
    return [_serialize_question_safe(q, score, reason) for q, score, reason in ranked]


@router.post("/sessions")
def create_practice_session(
    payload: PracticeSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    session_row = PracticeSession(
        user_id=user.id,
        mode=payload.mode,
        exam_level=payload.exam_level,
        subject_id=payload.subject_id,
        chapter_id=payload.chapter_id,
        topic_id=payload.topic_id,
        time_limit_seconds=payload.time_limit_seconds,
        status="active",
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return {"id": session_row.id, "mode": session_row.mode, "status": session_row.status, "started_at": session_row.started_at}


@router.post("/attempts")
def submit_attempt(
    payload: AttemptSubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    q = db.execute(
        select(Question)
        .options(selectinload(Question.chapter), selectinload(Question.subject), selectinload(Question.topic))
        .where(Question.id == payload.question_id)
    ).scalar_one_or_none()
    if q is None:
        raise HTTPException(status_code=404, detail="Question not found.")

    is_correct, score_awarded, max_score, expected_display = _grade_question(q, payload.submitted_answer)

    attempt = StudentAttempt(
        user_id=user.id,
        question_id=q.id,
        practice_session_id=payload.practice_session_id,
        submitted_answer_json={"answer": payload.submitted_answer},
        is_correct=is_correct,
        score_awarded=score_awarded,
        max_score=max_score,
        time_spent_seconds=payload.time_spent_seconds,
        confidence_self_report=payload.confidence_self_report,
        hints_used=payload.hints_used,
    )
    db.add(attempt)
    db.flush()

    mastery = update_mastery_from_attempt(db, user.id, q, is_correct, payload.time_spent_seconds)

    mistake_cat = None
    if not is_correct:
        if payload.mistake_reason_tag:
            mistake_cat = payload.mistake_reason_tag
        elif payload.time_spent_seconds > q.expected_time_seconds * 1.8:
            mistake_cat = "time_management_error"
        elif q.question_type == "numerical":
            mistake_cat = "calculation_error"
        else:
            mistake_cat = "conceptual_error"
        record_mistake(
            db=db,
            user_id=user.id,
            error_category=mistake_cat,
            summary=f"Incorrect attempt on {q.question_code} ({q.chapter.name}: {q.topic.name}). Expected {expected_display}.",
            subject_id=q.subject_id,
            chapter_id=q.chapter_id,
            topic_id=q.topic_id,
            concept_id=q.concept_id,
            question_id=q.id,
            attempt_id=attempt.id,
            severity=2 if q.exam_level == "jee_main" else 3,
        )

    refresh_recommendations(db, user.id)
    db.commit()

    return {
        "attempt_id": attempt.id,
        "question_id": q.id,
        "is_correct": is_correct,
        "score_awarded": score_awarded,
        "max_score": max_score,
        "expected_answer": expected_display,
        "canonical_solution_markdown": q.canonical_solution_markdown,
        "mistake_category_logged": mistake_cat,
        "updated_mastery": {
            "chapter_name": q.chapter.name,
            "topic_name": q.topic.name,
            "mastery_score": mastery.mastery_score,
            "accuracy": mastery.accuracy,
            "attempts_count": mastery.attempts_count,
        },
    }


@router.get("/mock-tests")
def list_mock_tests(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    tests = db.execute(select(MockTest).where(MockTest.is_published.is_(True))).scalars().all()
    return [
        {
            "id": t.id,
            "title": t.title,
            "exam_level": t.exam_level,
            "duration_minutes": t.duration_minutes,
            "total_marks": t.total_marks,
            "question_count": len(t.question_ids_json),
        }
        for t in tests
    ]


@router.get("/mock-tests/{test_id}")
def get_mock_test(test_id: str, db: Session = Depends(get_db), _user: User = Depends(require_user)):
    t = db.execute(select(MockTest).where(MockTest.id == test_id)).scalar_one_or_none()
    if t is None:
        raise HTTPException(status_code=404, detail="Mock test not found.")
    questions = db.execute(
        select(Question)
        .options(
            selectinload(Question.options),
            selectinload(Question.subject),
            selectinload(Question.chapter),
            selectinload(Question.topic),
            selectinload(Question.source),
        )
        .where(Question.id.in_(t.question_ids_json))
    ).scalars().all()
    return {
        "id": t.id,
        "title": t.title,
        "exam_level": t.exam_level,
        "duration_minutes": t.duration_minutes,
        "total_marks": t.total_marks,
        "questions": [_serialize_question_safe(q) for q in questions],
    }


@router.post("/mock-tests/{test_id}/submit")
def submit_mock_test(
    test_id: str,
    payload: MockTestSubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    t = db.execute(select(MockTest).where(MockTest.id == test_id)).scalar_one_or_none()
    if t is None:
        raise HTTPException(status_code=404, detail="Mock test not found.")

    questions = db.execute(
        select(Question).options(selectinload(Question.subject), selectinload(Question.chapter)).where(Question.id.in_(t.question_ids_json))
    ).scalars().all()
    q_map = {q.id: q for q in questions}

    total_score = 0.0
    max_score = 0.0
    correct_count = 0
    breakdown: dict[str, dict] = {}
    avg_time = payload.time_taken_seconds / max(len(t.question_ids_json), 1)

    for qid in t.question_ids_json:
        q = q_map.get(qid)
        if q is None:
            continue
        max_score += 4.0
        subj_entry = breakdown.setdefault(q.subject.name, {"attempts": 0, "correct": 0, "score": 0.0})
        if qid not in payload.answers or payload.answers[qid] in ("", []):
            continue
        is_corr, score, _, expected_disp = _grade_question(q, payload.answers[qid])
        total_score += score
        subj_entry["attempts"] += 1
        subj_entry["score"] += score
        if is_corr:
            correct_count += 1
            subj_entry["correct"] += 1

        att = StudentAttempt(
            user_id=user.id,
            question_id=q.id,
            submitted_answer_json={"answer": payload.answers[qid], "mock_test_id": t.id},
            is_correct=is_corr,
            score_awarded=score,
            max_score=4.0,
            time_spent_seconds=avg_time,
        )
        db.add(att)
        db.flush()
        update_mastery_from_attempt(db, user.id, q, is_corr, avg_time)
        if not is_corr:
            record_mistake(
                db=db,
                user_id=user.id,
                error_category="conceptual_error" if q.question_type != "numerical" else "calculation_error",
                summary=f"Missed {q.question_code} in mock test '{t.title}'. Expected {expected_disp}.",
                subject_id=q.subject_id,
                chapter_id=q.chapter_id,
                topic_id=q.topic_id,
                question_id=q.id,
                attempt_id=att.id,
            )

    attempted_total = sum(v["attempts"] for v in breakdown.values())
    accuracy = round((correct_count / attempted_total) * 100.0, 1) if attempted_total else 0.0
    result = TestResult(
        user_id=user.id,
        mock_test_id=t.id,
        score_awarded=total_score,
        max_score=max_score,
        accuracy=accuracy,
        time_taken_seconds=payload.time_taken_seconds,
        subject_breakdown_json=breakdown,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(result)
    refresh_recommendations(db, user.id)
    db.commit()
    db.refresh(result)
    return {
        "result_id": result.id,
        "mock_test_title": t.title,
        "score_awarded": result.score_awarded,
        "max_score": result.max_score,
        "accuracy": result.accuracy,
        "subject_breakdown": result.subject_breakdown_json,
    }

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_admin
from app.core.audit import record_audit_event
from app.core.database import get_db
from app.models.auth import AuditLog, User
from app.models.intelligence import AIAnalysis, AIUsageLog, ModelEvaluation, StudentAttempt, SubmittedSolution
from app.models.knowledge import Chapter, Question, QuestionSource, Subject, Topic
from app.services.evaluation_runner import run_live_evaluation

router = APIRouter(prefix="/admin", tags=["Administration & Evaluation"])


class RunEvaluationRequest(BaseModel):
    task_type: str = Field(default="math_answer", pattern="^(math_answer|error_classification)$")


class UpdateQuestionStatusRequest(BaseModel):
    verification_status: str = Field(pattern="^(verified|pending_review|flagged|rejected)$")


class CreateQuestionRequest(BaseModel):
    subject_id: str
    chapter_id: str
    topic_id: str
    question_code: str = Field(min_length=3, max_length=80)
    question_type: str = Field(pattern="^(mcq_single|mcq_multi|numerical|subjective)$")
    exam_level: str = Field(pattern="^(jee_main|jee_advanced)$")
    difficulty: float = Field(ge=1.0, le=5.0, default=2.5)
    prompt_markdown: str = Field(min_length=10)
    correct_answer_value: str = Field(min_length=1)
    canonical_solution_markdown: str = Field(min_length=5)
    is_ai_generated: bool = False


@router.get("/overview")
def admin_overview(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    total_users = db.execute(select(func.count(User.id))).scalar() or 0
    total_questions = db.execute(select(func.count(Question.id))).scalar() or 0
    total_attempts = db.execute(select(func.count(StudentAttempt.id))).scalar() or 0
    total_solutions = db.execute(select(func.count(SubmittedSolution.id))).scalar() or 0
    flagged_analyses = db.execute(select(func.count(AIAnalysis.id)).where(AIAnalysis.flagged_by_user.is_(True))).scalar() or 0
    total_ai_cost = db.execute(select(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0))).scalar() or 0.0

    return {
        "total_users": total_users,
        "total_questions": total_questions,
        "total_attempts": total_attempts,
        "total_solutions": total_solutions,
        "flagged_ai_responses": flagged_analyses,
        "total_ai_cost_usd": round(float(total_ai_cost), 6),
        "system_status": "healthy",
    }


@router.get("/users")
def list_users(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.execute(select(User).order_by(desc(User.created_at)).limit(100)).scalars().all()
    return [
        {
            "id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "role": u.role,
            "email_verified": u.email_verified,
            "account_status": u.account_status,
            "created_at": u.created_at.isoformat(),
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in rows
    ]


@router.get("/questions")
def admin_list_questions(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.execute(
        select(Question)
        .options(selectinload(Question.subject), selectinload(Question.chapter), selectinload(Question.source))
        .order_by(desc(Question.created_at))
        .limit(100)
    ).scalars().all()
    return [
        {
            "id": q.id,
            "question_code": q.question_code,
            "subject": q.subject.name,
            "chapter": q.chapter.name,
            "exam_level": q.exam_level,
            "question_type": q.question_type,
            "difficulty": q.difficulty,
            "verification_status": q.verification_status,
            "is_ai_generated": q.is_ai_generated,
            "source": q.source.name,
        }
        for q in rows
    ]


@router.post("/questions")
def admin_create_question(
    payload: CreateQuestionRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    src_type = "ai_generated" if payload.is_ai_generated else "original_curated"
    source = db.execute(select(QuestionSource).where(QuestionSource.source_type == src_type)).scalars().first()
    if source is None:
        raise HTTPException(status_code=400, detail="Required question source not initialized.")

    existing = db.execute(select(Question.id).where(Question.question_code == payload.question_code)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Question code already exists.")

    q = Question(
        subject_id=payload.subject_id,
        chapter_id=payload.chapter_id,
        topic_id=payload.topic_id,
        source_id=source.id,
        question_code=payload.question_code,
        question_type=payload.question_type,
        exam_level=payload.exam_level,
        difficulty=payload.difficulty,
        prompt_markdown=payload.prompt_markdown,
        correct_answer_json={"value": payload.correct_answer_value},
        canonical_solution_markdown=payload.canonical_solution_markdown,
        verification_status="pending_review" if payload.is_ai_generated else "verified",
        is_ai_generated=payload.is_ai_generated,
    )
    db.add(q)
    record_audit_event(db, "admin.question_created", user_id=admin.id, metadata={"code": payload.question_code})
    db.commit()
    return {"id": q.id, "question_code": q.question_code, "verification_status": q.verification_status}


@router.patch("/questions/{question_id}/status")
def admin_update_question_status(
    question_id: str,
    payload: UpdateQuestionStatusRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    q = db.execute(select(Question).where(Question.id == question_id)).scalar_one_or_none()
    if q is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    q.verification_status = payload.verification_status
    record_audit_event(
        db,
        "admin.question_status_updated",
        user_id=admin.id,
        metadata={"question_code": q.question_code, "status": payload.verification_status},
    )
    db.commit()
    return {"id": q.id, "verification_status": q.verification_status}


@router.get("/ai-usage")
def admin_ai_usage(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    logs = db.execute(select(AIUsageLog).order_by(desc(AIUsageLog.created_at)).limit(60)).scalars().all()
    return [
        {
            "id": l.id,
            "task_type": l.task_type,
            "provider": l.provider,
            "model_name": l.model_name,
            "prompt_version": l.prompt_version,
            "status": l.status,
            "latency_ms": l.latency_ms,
            "estimated_cost_usd": l.estimated_cost_usd,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.get("/flagged")
def admin_flagged_responses(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.execute(
        select(AIAnalysis).where(AIAnalysis.flagged_by_user.is_(True)).order_by(desc(AIAnalysis.created_at)).limit(50)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "submitted_solution_id": r.submitted_solution_id,
            "provider": r.provider,
            "model_name": r.model_name,
            "primary_error_category": r.primary_error_category,
            "flag_reason": r.flag_reason,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/evaluations")
def admin_evaluations(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.execute(select(ModelEvaluation).order_by(desc(ModelEvaluation.created_at)).limit(30)).scalars().all()
    return [
        {
            "id": r.id,
            "evaluation_name": r.evaluation_name,
            "task_type": r.task_type,
            "dataset_name": r.dataset_name,
            "sample_count": r.sample_count,
            "metrics": r.metrics_json,
            "failures": r.failures_json,
            "limitations_note": r.limitations_note,
            "provider": r.provider,
            "model_name": r.model_name,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/evaluations/run")
def admin_run_evaluation(
    payload: RunEvaluationRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    ev = run_live_evaluation(db, task_type=payload.task_type)
    record_audit_event(db, "admin.evaluation_run", user_id=admin.id, metadata={"task_type": payload.task_type})
    db.commit()
    return {
        "id": ev.id,
        "evaluation_name": ev.evaluation_name,
        "task_type": ev.task_type,
        "sample_count": ev.sample_count,
        "metrics": ev.metrics_json,
        "failures": ev.failures_json,
        "limitations_note": ev.limitations_note,
    }


@router.get("/audit-logs")
def admin_audit_logs(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.execute(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(60)).scalars().all()
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "status": r.status,
            "ip_address": r.ip_address,
            "metadata": r.event_metadata,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]

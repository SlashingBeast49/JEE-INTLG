from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user
from app.core.database import get_db
from app.models.auth import User
from app.models.knowledge import Chapter, Concept, Question, Subject, Topic

router = APIRouter(prefix="/knowledge", tags=["Academic Knowledge Base"])


@router.get("/subjects")
def list_subjects(db: Session = Depends(get_db)):
    subjects = db.execute(select(Subject).order_by(Subject.display_order)).scalars().all()
    return [
        {
            "id": s.id,
            "code": s.code,
            "name": s.name,
            "description": s.description,
            "syllabus_version": s.syllabus_version,
        }
        for s in subjects
    ]


@router.get("/syllabus/tree")
def get_syllabus_tree(db: Session = Depends(get_db)):
    subjects = db.execute(
        select(Subject)
        .options(
            selectinload(Subject.chapters)
            .selectinload(Chapter.topics)
            .selectinload(Topic.concepts)
        )
        .order_by(Subject.display_order)
    ).scalars().all()
    return [
        {
            "id": s.id,
            "code": s.code,
            "name": s.name,
            "description": s.description,
            "syllabus_version": s.syllabus_version,
            "chapters": [
                {
                    "id": c.id,
                    "code": c.code,
                    "name": c.name,
                    "description": c.description,
                    "topics": [
                        {
                            "id": t.id,
                            "code": t.code,
                            "name": t.name,
                            "description": t.description,
                            "concepts": [
                                {
                                    "id": con.id,
                                    "code": con.code,
                                    "name": con.name,
                                    "key_formulas": con.key_formulas,
                                    "common_pitfalls": con.common_pitfalls,
                                    "difficulty_baseline": con.difficulty_baseline,
                                }
                                for con in t.concepts
                            ],
                        }
                        for t in c.topics
                    ],
                }
                for c in s.chapters
            ],
        }
        for s in subjects
    ]


@router.get("/questions")
def list_questions(
    subject_id: Optional[str] = Query(default=None),
    chapter_id: Optional[str] = Query(default=None),
    exam_level: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(require_user),
):
    stmt = (
        select(Question)
        .options(
            selectinload(Question.options),
            selectinload(Question.subject),
            selectinload(Question.chapter),
            selectinload(Question.topic),
            selectinload(Question.source),
        )
        .where(Question.verification_status == "verified")
        .order_by(Question.difficulty.asc())
        .limit(limit)
    )
    if subject_id:
        stmt = stmt.where(Question.subject_id == subject_id)
    if chapter_id:
        stmt = stmt.where(Question.chapter_id == chapter_id)
    if exam_level in {"jee_main", "jee_advanced"}:
        stmt = stmt.where(Question.exam_level == exam_level)

    rows = db.execute(stmt).scalars().all()
    return [
        {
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
            "options": [
                {"id": o.id, "label": o.label, "content_markdown": o.content_markdown}
                for o in q.options
            ],
        }
        for q in rows
    ]


@router.get("/questions/{question_id}")
def get_question(
    question_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(require_user),
):
    q = db.execute(
        select(Question)
        .options(
            selectinload(Question.options),
            selectinload(Question.subject),
            selectinload(Question.chapter),
            selectinload(Question.topic),
            selectinload(Question.source),
        )
        .where(Question.id == question_id)
    ).scalar_one_or_none()
    if q is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    return {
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
        "source": {"name": q.source.name, "source_type": q.source.source_type, "authority_note": q.source.authority_note},
        "options": [{"id": o.id, "label": o.label, "content_markdown": o.content_markdown} for o in q.options],
    }

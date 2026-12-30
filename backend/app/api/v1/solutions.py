from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.models.auth import User
from app.models.intelligence import AIAnalysis, SolutionStep, SubmittedSolution
from app.models.knowledge import Question
from app.services.ai_orchestrator import (
    analyze_student_solution,
    extract_text_from_images,
    validate_and_inspect_image,
)
from app.services.analytics_engine import record_mistake, refresh_recommendations

router = APIRouter(prefix="/solutions", tags=["Solution Intelligence"])

_SAFE_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


class FlagAnalysisRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


def _serialize_solution(sol: SubmittedSolution) -> dict:
    latest = sol.analyses[0] if sol.analyses else None
    return {
        "id": sol.id,
        "question_id": sol.question_id,
        "problem_statement_text": sol.problem_statement_text,
        "expected_answer_text": sol.expected_answer_text,
        "student_answer_text": sol.student_answer_text,
        "typed_explanation_text": sol.typed_explanation_text,
        "image_count": len(sol.image_paths_json or []),
        "ocr_extracted_text": sol.ocr_extracted_text,
        "ocr_confidence": sol.ocr_confidence,
        "status": sol.status,
        "created_at": sol.created_at.isoformat(),
        "steps": [
            {
                "step_number": st.step_number,
                "raw_text": st.raw_text,
                "parsed_math_expr": st.parsed_math_expr,
                "is_valid": st.is_valid,
                "validation_note": st.validation_note,
                "error_category": st.error_category,
                "is_first_error": st.is_first_error,
            }
            for st in sol.steps
        ],
        "analysis": (
            {
                "id": latest.id,
                "provider": latest.provider,
                "model_name": latest.model_name,
                "prompt_version": latest.prompt_version,
                "correctness_status": latest.correctness_status,
                "mathematical_correctness": latest.mathematical_correctness,
                "conceptual_understanding_status": latest.conceptual_understanding_status,
                "confidence": latest.confidence,
                "primary_error_category": latest.primary_error_category,
                "secondary_error_categories": latest.secondary_error_categories_json,
                "detected_concept_name": latest.detected_concept_name,
                "first_incorrect_step_number": latest.first_incorrect_step_number,
                "student_approach_summary": latest.student_approach_summary,
                "principles_applied": latest.principles_applied_json,
                "sympy_verification": latest.sympy_verification_json,
                "explanation_markdown": latest.explanation_markdown,
                "correct_approach_markdown": latest.correct_approach_markdown,
                "recommended_action": latest.recommended_action,
                "flagged_by_user": latest.flagged_by_user,
                "flag_reason": latest.flag_reason,
                "latency_ms": latest.latency_ms,
                "estimated_cost_usd": latest.estimated_cost_usd,
            }
            if latest
            else None
        ),
    }


@router.post("/analyze")
async def analyze_solution(
    problem_statement: str = Form(default=""),
    expected_answer: str = Form(default=""),
    student_answer: str = Form(default=""),
    typed_explanation: str = Form(default=""),
    question_id: Optional[str] = Form(default=None),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    enforce_rate_limit(
        f"solutions:{user.id}",
        max_requests=30,
        window_seconds=300,
        message="Solution analysis rate limit reached. Please wait briefly before submitting again.",
    )
    settings = get_settings()

    if len(files) > 5:
        raise HTTPException(status_code=400, detail="You may upload up to 5 solution images per submission.")

    saved_paths: list[Path] = []
    saved_rel: list[str] = []

    for f in files:
        if not f.filename:
            continue
        mime = (f.content_type or "").lower()
        if mime not in settings.allowed_mime_types or mime not in _SAFE_EXT:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{mime}'. Allowed: PNG, JPEG, WEBP.",
            )
        content = await f.read()
        if len(content) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"Uploaded file exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
            )
        safe_name = f"{user.id}_{uuid.uuid4().hex}{_SAFE_EXT[mime]}"
        dest = settings.upload_path / safe_name
        dest.write_bytes(content)
        valid_img, img_msg = validate_and_inspect_image(dest)
        if not valid_img:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=img_msg)
        saved_paths.append(dest)
        saved_rel.append(safe_name)

    if not typed_explanation.strip() and not student_answer.strip() and not saved_paths:
        raise HTTPException(
            status_code=400,
            detail="Please provide your typed explanation, final answer, or at least one solution image.",
        )

    linked_q: Optional[Question] = None
    canonical_solution = ""
    concept_default = ""
    if question_id:
        linked_q = db.execute(
            select(Question).options(selectinload(Question.topic)).where(Question.id == question_id)
        ).scalar_one_or_none()
        if linked_q is not None:
            problem_statement = problem_statement or linked_q.prompt_markdown
            if not expected_answer:
                if "value" in linked_q.correct_answer_json:
                    expected_answer = str(linked_q.correct_answer_json["value"])
                elif "values" in linked_q.correct_answer_json:
                    expected_answer = ",".join(linked_q.correct_answer_json["values"])
            canonical_solution = linked_q.canonical_solution_markdown
            concept_default = linked_q.topic.name

    ocr_result = extract_text_from_images(saved_paths)
    combined_explanation = typed_explanation.strip()
    if ocr_result.text:
        combined_explanation = (
            f"{combined_explanation}\n{ocr_result.text}".strip() if combined_explanation else ocr_result.text
        )

    analysis_dict, math_report = analyze_student_solution(
        db=db,
        user_id=user.id,
        problem_statement=problem_statement,
        student_answer=student_answer,
        typed_explanation=combined_explanation,
        expected_answer=expected_answer,
        canonical_solution=canonical_solution,
        detected_concept_default=concept_default,
        ocr_note=ocr_result.note,
        ocr_needs_clarification=ocr_result.needs_clarification,
    )

    sol = SubmittedSolution(
        user_id=user.id,
        question_id=linked_q.id if linked_q else None,
        subject_id=linked_q.subject_id if linked_q else None,
        chapter_id=linked_q.chapter_id if linked_q else None,
        concept_id=linked_q.concept_id if linked_q else None,
        problem_statement_text=problem_statement,
        expected_answer_text=expected_answer,
        student_answer_text=student_answer,
        typed_explanation_text=typed_explanation,
        image_paths_json=saved_rel,
        ocr_extracted_text=ocr_result.text,
        ocr_confidence=ocr_result.confidence if saved_paths else None,
        status="needs_clarification" if analysis_dict["correctness_status"] == "unclear" and ocr_result.needs_clarification else "analyzed",
    )
    db.add(sol)
    db.flush()

    for sc in math_report.step_checks:
        db.add(
            SolutionStep(
                submitted_solution_id=sol.id,
                step_number=sc.step_number,
                raw_text=sc.raw_text,
                parsed_math_expr=sc.parsed_expr,
                is_valid=sc.is_valid,
                validation_note=sc.note,
                error_category=sc.error_category,
                is_first_error=sc.is_first_error,
            )
        )

    analysis_row = AIAnalysis(submitted_solution_id=sol.id, **analysis_dict)
    db.add(analysis_row)

    # Record into Mistake DNA whenever an error is identified
    primary_err = analysis_dict["primary_error_category"]
    if primary_err and primary_err != "none" and sol.status == "analyzed":
        record_mistake(
            db=db,
            user_id=user.id,
            error_category=primary_err,
            summary=f"Solution Lab ({analysis_dict['detected_concept_name']}): {primary_err.replace('_', ' ')} detected.",
            subject_id=sol.subject_id,
            chapter_id=sol.chapter_id,
            topic_id=linked_q.topic_id if linked_q else None,
            concept_id=sol.concept_id,
            question_id=sol.question_id,
            submitted_solution_id=sol.id,
            severity=2,
        )
        refresh_recommendations(db, user.id)

    db.commit()

    loaded = db.execute(
        select(SubmittedSolution)
        .options(selectinload(SubmittedSolution.steps), selectinload(SubmittedSolution.analyses))
        .where(SubmittedSolution.id == sol.id)
    ).scalar_one()
    return _serialize_solution(loaded)


@router.get("")
def list_my_solutions(db: Session = Depends(get_db), user: User = Depends(require_user)):
    rows = db.execute(
        select(SubmittedSolution)
        .options(selectinload(SubmittedSolution.steps), selectinload(SubmittedSolution.analyses))
        .where(SubmittedSolution.user_id == user.id)
        .order_by(desc(SubmittedSolution.created_at))
        .limit(25)
    ).scalars().all()
    return [_serialize_solution(r) for r in rows]


@router.post("/{solution_id}/flag")
def flag_solution_analysis(
    solution_id: str,
    payload: FlagAnalysisRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    sol = db.execute(
        select(SubmittedSolution)
        .options(selectinload(SubmittedSolution.analyses))
        .where(SubmittedSolution.id == solution_id, SubmittedSolution.user_id == user.id)
    ).scalar_one_or_none()
    if sol is None or not sol.analyses:
        raise HTTPException(status_code=404, detail="Solution analysis not found.")
    latest = sol.analyses[0]
    latest.flagged_by_user = True
    latest.flag_reason = payload.reason
    db.commit()
    return {"message": "AI analysis flagged for administrator review."}

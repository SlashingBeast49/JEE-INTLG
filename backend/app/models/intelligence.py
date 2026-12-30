from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.common import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class PracticeSession(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "practice_sessions"
    __table_args__ = (Index("ix_practice_sessions_user_started", "user_id", "started_at"),)

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(String(32), default="adaptive", nullable=False)
    exam_level: Mapped[str] = mapped_column(String(32), default="both", nullable=False)
    subject_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    chapter_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True
    )
    topic_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    time_limit_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class StudentAttempt(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "student_attempts"
    __table_args__ = (
        Index("ix_attempts_user_time", "user_id", "attempted_at"),
        Index("ix_attempts_user_question", "user_id", "question_id"),
    )

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    practice_session_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("practice_sessions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    submitted_answer_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    score_awarded: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=4.0)
    time_spent_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence_self_report: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    hints_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SubmittedSolution(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "submitted_solutions"
    __table_args__ = (Index("ix_solutions_user_created", "user_id", "created_at"),)

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("student_attempts.id", ondelete="SET NULL"), nullable=True
    )
    question_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    subject_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    chapter_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True
    )
    concept_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True
    )
    problem_statement_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_answer_text: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    student_answer_text: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    typed_explanation_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    image_paths_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    ocr_extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    steps: Mapped[list["SolutionStep"]] = relationship(
        back_populates="solution", cascade="all, delete-orphan", order_by="SolutionStep.step_number"
    )
    analyses: Mapped[list["AIAnalysis"]] = relationship(
        back_populates="solution", cascade="all, delete-orphan", order_by="AIAnalysis.created_at.desc()"
    )


class SolutionStep(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "solution_steps"

    submitted_solution_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("submitted_solutions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_math_expr: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_valid: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    validation_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_first_error: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    solution: Mapped["SubmittedSolution"] = relationship(back_populates="steps")


class AIAnalysis(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "ai_analyses"
    __table_args__ = (Index("ix_ai_analyses_flagged", "flagged_by_user", "created_at"),)

    submitted_solution_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("submitted_solutions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1.0.0", nullable=False)
    correctness_status: Mapped[str] = mapped_column(String(32), nullable=False)
    mathematical_correctness: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    conceptual_understanding_status: Mapped[str] = mapped_column(String(64), default="assessed", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    primary_error_category: Mapped[str] = mapped_column(String(64), default="none", nullable=False)
    secondary_error_categories_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    detected_concept_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    first_incorrect_step_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    student_approach_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    principles_applied_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    sympy_verification_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    explanation_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    correct_approach_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, default="", nullable=False)
    flagged_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    flag_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    solution: Mapped["SubmittedSolution"] = relationship(back_populates="analyses")


class MistakeRecord(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "mistake_records"
    __table_args__ = (
        Index("ix_mistakes_user_cat_time", "user_id", "error_category", "occurred_at"),
        Index("ix_mistakes_user_recurring", "user_id", "recurring_key"),
    )

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="SET NULL"), nullable=True
    )
    attempt_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("student_attempts.id", ondelete="SET NULL"), nullable=True
    )
    submitted_solution_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("submitted_solutions.id", ondelete="SET NULL"), nullable=True
    )
    subject_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    chapter_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True, index=True
    )
    topic_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    concept_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    error_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    recurring_key: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MasteryRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "mastery_records"
    __table_args__ = (
        UniqueConstraint("user_id", "subject_id", "chapter_id", "topic_id", name="uq_mastery_scope"),
        Index("ix_mastery_user_subject", "user_id", "subject_id"),
    )

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    chapter_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="CASCADE"), nullable=True
    )
    topic_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="CASCADE"), nullable=True
    )
    concept_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True
    )
    mastery_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    attempts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_time_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_practiced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class MockTest(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "mock_tests"

    title: Mapped[str] = mapped_column(String(180), nullable=False)
    exam_level: Mapped[str] = mapped_column(String(32), default="jee_main", nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    total_marks: Mapped[float] = mapped_column(Float, default=40.0, nullable=False)
    question_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TestResult(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "test_results"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mock_test_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mock_tests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    score_awarded: Mapped[float] = mapped_column(Float, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    time_taken_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    subject_breakdown_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StudyPlan(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "study_plans"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    focus_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    plan_items_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Recommendation(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "recommendations"
    __table_args__ = (Index("ix_recommendations_user_done", "user_id", "is_completed"),)

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recommendation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    target_subject_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    target_chapter_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True
    )
    target_concept_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True
    )
    action_url: Mapped[str] = mapped_column(String(255), default="/practice", nullable=False)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MentorConversation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "mentor_conversations"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(180), default="Study Mentor Session", nullable=False)

    messages: Mapped[list["MentorMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="MentorMessage.created_at"
    )


class MentorMessage(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "mentor_messages"

    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mentor_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    cited_records_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    provider: Mapped[str] = mapped_column(String(48), default="retrieval_fallback", nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), default="deterministic-rag-v1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation: Mapped["MentorConversation"] = relationship(back_populates="messages")


class ModelEvaluation(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "model_evaluations"

    evaluation_name: Mapped[str] = mapped_column(String(180), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(180), nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    failures_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    limitations_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    provider: Mapped[str] = mapped_column(String(48), default="sympy+deterministic", nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), default="eval-v1", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1.0.0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIUsageLog(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "ai_usage_logs"
    __table_args__ = (Index("ix_ai_usage_task_time", "task_type", "created_at"),)

    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    task_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1.0.0", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="success", nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StudentWorkspaceState(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "student_workspace_states"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    workspace_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

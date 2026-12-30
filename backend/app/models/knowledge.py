from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.common import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class Subject(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "subjects"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    syllabus_version: Mapped[str] = mapped_column(String(64), default="JEE-2025-Configurable", nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    chapters: Mapped[list["Chapter"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan", order_by="Chapter.display_order"
    )


class Chapter(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "chapters"
    __table_args__ = (Index("ix_chapters_subject_order", "subject_id", "display_order"),)

    subject_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    syllabus_version: Mapped[str] = mapped_column(String(64), default="JEE-2025-Configurable", nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    subject: Mapped["Subject"] = relationship(back_populates="chapters")
    topics: Mapped[list["Topic"]] = relationship(
        back_populates="chapter", cascade="all, delete-orphan", order_by="Topic.display_order"
    )


class Topic(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "topics"
    __table_args__ = (Index("ix_topics_chapter_order", "chapter_id", "display_order"),)

    chapter_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(96), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    chapter: Mapped["Chapter"] = relationship(back_populates="topics")
    concepts: Mapped[list["Concept"]] = relationship(back_populates="topic", cascade="all, delete-orphan")


class Concept(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "concepts"

    topic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_concept_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    code: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    key_formulas: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    common_pitfalls: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    difficulty_baseline: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)

    topic: Mapped["Topic"] = relationship(back_populates="concepts")


class QuestionSource(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "question_sources"

    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(48), nullable=False, index=True
    )  # verified_bank | original_curated | ai_generated | official_pyq_ref
    authority_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    verified_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Question(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "questions"
    __table_args__ = (
        Index("ix_questions_filter", "subject_id", "chapter_id", "exam_level", "difficulty"),
        Index("ix_questions_status", "verification_status", "is_ai_generated"),
    )

    subject_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    chapter_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chapters.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    topic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    concept_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("question_sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    question_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    question_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # mcq_single | mcq_multi | numerical | subjective
    exam_level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # jee_main | jee_advanced
    difficulty: Mapped[float] = mapped_column(Float, nullable=False, default=2.5)  # 1.0 - 5.0
    expected_time_seconds: Mapped[int] = mapped_column(Integer, default=150, nullable=False)
    prompt_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    correct_answer_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    numerical_tolerance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    canonical_solution_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    sympy_check_expr: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="verified", nullable=False, index=True
    )  # verified | pending_review | flagged | rejected
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    options: Mapped[list["QuestionOption"]] = relationship(
        back_populates="question", cascade="all, delete-orphan", order_by="QuestionOption.display_order"
    )
    subject: Mapped["Subject"] = relationship()
    chapter: Mapped["Chapter"] = relationship()
    topic: Mapped["Topic"] = relationship()
    concept: Mapped[Optional["Concept"]] = relationship()
    source: Mapped["QuestionSource"] = relationship()


class QuestionOption(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "question_options"

    question_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(8), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    question: Mapped["Question"] = relationship(back_populates="options")

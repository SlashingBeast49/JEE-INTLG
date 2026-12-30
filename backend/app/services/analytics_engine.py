from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.models.intelligence import (
    MasteryRecord,
    MistakeRecord,
    MockTest,
    Recommendation,
    StudentAttempt,
    SubmittedSolution,
    TestResult,
)
from app.models.knowledge import Chapter, Concept, Question, Subject, Topic


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def update_mastery_from_attempt(
    db: Session,
    user_id: str,
    question: Question,
    is_correct: bool,
    time_spent_seconds: float,
) -> MasteryRecord:
    """Update chapter-level MasteryRecord from an actual student attempt."""
    now = _utcnow()
    rec = db.execute(
        select(MasteryRecord).where(
            MasteryRecord.user_id == user_id,
            MasteryRecord.subject_id == question.subject_id,
            MasteryRecord.chapter_id == question.chapter_id,
            MasteryRecord.topic_id == question.topic_id,
        )
    ).scalar_one_or_none()

    if rec is None:
        rec = MasteryRecord(
            user_id=user_id,
            subject_id=question.subject_id,
            chapter_id=question.chapter_id,
            topic_id=question.topic_id,
            concept_id=question.concept_id,
            mastery_score=0.0,
            accuracy=0.0,
            attempts_count=0,
            correct_count=0,
            avg_time_seconds=0.0,
            last_practiced_at=now,
        )
        db.add(rec)
        db.flush()

    prev_n = rec.attempts_count
    new_n = prev_n + 1
    new_correct = rec.correct_count + (1 if is_correct else 0)
    new_accuracy = (new_correct / new_n) * 100.0
    new_avg_time = ((rec.avg_time_seconds * prev_n) + time_spent_seconds) / new_n

    # Difficulty-weighted mastery update (smooth exponential factor bounded 0..100)
    diff_weight = 0.7 + 0.15 * float(question.difficulty)
    speed_bonus = 1.05 if (is_correct and time_spent_seconds <= question.expected_time_seconds) else 0.96
    signal = (100.0 if is_correct else 12.0) * min(diff_weight * speed_bonus, 1.2)
    signal = min(max(signal, 0.0), 100.0)
    alpha = 0.35 if prev_n >= 3 else 0.6
    new_mastery = signal if prev_n == 0 else ((1.0 - alpha) * rec.mastery_score + alpha * signal)

    rec.attempts_count = new_n
    rec.correct_count = new_correct
    rec.accuracy = round(new_accuracy, 2)
    rec.avg_time_seconds = round(new_avg_time, 2)
    rec.mastery_score = round(min(max(new_mastery, 0.0), 100.0), 2)
    rec.last_practiced_at = now
    return rec


def record_mistake(
    db: Session,
    user_id: str,
    error_category: str,
    summary: str,
    subject_id: Optional[str] = None,
    chapter_id: Optional[str] = None,
    topic_id: Optional[str] = None,
    concept_id: Optional[str] = None,
    question_id: Optional[str] = None,
    attempt_id: Optional[str] = None,
    submitted_solution_id: Optional[str] = None,
    severity: int = 2,
) -> Optional[MistakeRecord]:
    if not error_category or error_category == "none":
        return None
    recurring_key = f"{chapter_id or 'general'}:{error_category}"
    rec = MistakeRecord(
        user_id=user_id,
        question_id=question_id,
        attempt_id=attempt_id,
        submitted_solution_id=submitted_solution_id,
        subject_id=subject_id,
        chapter_id=chapter_id,
        topic_id=topic_id,
        concept_id=concept_id,
        error_category=error_category,
        severity=max(1, min(severity, 3)),
        summary=summary[:500],
        recurring_key=recurring_key,
        resolved=False,
    )
    db.add(rec)
    return rec


def refresh_recommendations(db: Session, user_id: str) -> list[Recommendation]:
    """Regenerate active personalized recommendations strictly from actual student records."""
    # Clear old incomplete recommendations created by auto-engine
    old_recs = db.execute(
        select(Recommendation).where(Recommendation.user_id == user_id, Recommendation.is_completed.is_(False))
    ).scalars().all()
    for r in old_recs:
        db.delete(r)
    db.flush()

    mastery_rows = db.execute(
        select(MasteryRecord).where(MasteryRecord.user_id == user_id).order_by(MasteryRecord.mastery_score.asc())
    ).scalars().all()
    mistakes = db.execute(
        select(MistakeRecord).where(MistakeRecord.user_id == user_id, MistakeRecord.resolved.is_(False))
    ).scalars().all()

    created: list[Recommendation] = []

    if not mastery_rows and not mistakes:
        r = Recommendation(
            user_id=user_id,
            recommendation_type="onboarding_diagnostic",
            priority=1,
            title="Start with the Foundation Diagnostic Test",
            rationale="Complete your first set of verified Physics, Chemistry, and Mathematics questions so JEE Intelligence can map your baseline mastery and Mistake DNA.",
            action_url="/practice",
            evidence_json={"attempts_count": 0},
        )
        db.add(r)
        created.append(r)
        db.flush()
        return created

    chapter_ids = {m.chapter_id for m in mastery_rows if m.chapter_id} | {m.chapter_id for m in mistakes if m.chapter_id}
    chapters_by_id = (
        {c.id: c for c in db.execute(select(Chapter).where(Chapter.id.in_(chapter_ids))).scalars().all()}
        if chapter_ids
        else {}
    )

    # Top recurring mistake recommendation
    if mistakes:
        rec_counts = Counter(m.recurring_key for m in mistakes)
        top_key, top_count = rec_counts.most_common(1)[0]
        ch_part, err_part = top_key.split(":", 1) if ":" in top_key else ("general", top_key)
        ch = chapters_by_id.get(ch_part)
        title = (
            f"Resolve recurring {err_part.replace('_', ' ')} in {ch.name}"
            if ch
            else f"Address recurring {err_part.replace('_', ' ')}"
        )
        rec = Recommendation(
            user_id=user_id,
            recommendation_type="mistake_remediation",
            priority=1,
            title=title[:200],
            rationale=f"You have {top_count} recorded {err_part.replace('_', ' ')} event(s) in this pattern. Submit a step-by-step solution in Solution Intelligence to isolate the exact step.",
            target_subject_id=ch.subject_id if ch else None,
            target_chapter_id=ch.id if ch else None,
            action_url="/solution-intelligence",
            evidence_json={"recurring_key": top_key, "count": top_count},
        )
        db.add(rec)
        created.append(rec)

    # Weakest chapter mastery recommendations
    for mr in mastery_rows[:2]:
        if mr.mastery_score < 75.0:
            ch = chapters_by_id.get(mr.chapter_id) if mr.chapter_id else None
            if ch is None:
                continue
            rec = Recommendation(
                user_id=user_id,
                recommendation_type="chapter_practice",
                priority=1 if mr.mastery_score < 50 else 2,
                title=f"Strengthen {ch.name} (Mastery: {mr.mastery_score:.0f}/100)",
                rationale=f"Current accuracy is {mr.accuracy:.0f}% across {mr.attempts_count} attempt(s). Targeted practice of 3–5 adaptive problems can raise your mastery stability.",
                target_subject_id=mr.subject_id,
                target_chapter_id=ch.id,
                action_url=f"/practice?chapter_id={ch.id}",
                evidence_json={"mastery_score": mr.mastery_score, "accuracy": mr.accuracy, "attempts": mr.attempts_count},
            )
            db.add(rec)
            created.append(rec)

    if not created:
        rec = Recommendation(
            user_id=user_id,
            recommendation_type="level_up",
            priority=2,
            title="Attempt JEE Advanced mixed-topic practice",
            rationale="Your practiced chapters currently show strong mastery. Broaden coverage across unpracticed syllabus chapters or try a higher difficulty tier.",
            action_url="/practice?mode=adaptive&exam_level=jee_advanced",
            evidence_json={"practiced_scopes": len(mastery_rows)},
        )
        db.add(rec)
        created.append(rec)

    db.flush()
    return created


def select_adaptive_questions(
    db: Session,
    user_id: str,
    limit: int = 10,
    subject_id: Optional[str] = None,
    chapter_id: Optional[str] = None,
    topic_id: Optional[str] = None,
    exam_level: Optional[str] = None,
) -> list[tuple[Question, float, str]]:
    """Score and rank verified questions using student mastery, mistake recurrence, and recency."""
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
    )
    if subject_id:
        stmt = stmt.where(Question.subject_id == subject_id)
    if chapter_id:
        stmt = stmt.where(Question.chapter_id == chapter_id)
    if topic_id:
        stmt = stmt.where(Question.topic_id == topic_id)
    if exam_level and exam_level in {"jee_main", "jee_advanced"}:
        stmt = stmt.where(Question.exam_level == exam_level)

    candidates = db.execute(stmt).scalars().all()
    if not candidates:
        return []

    mastery_rows = db.execute(select(MasteryRecord).where(MasteryRecord.user_id == user_id)).scalars().all()
    mastery_by_topic = {m.topic_id: m for m in mastery_rows if m.topic_id}

    mistake_rows = db.execute(
        select(MistakeRecord).where(MistakeRecord.user_id == user_id, MistakeRecord.resolved.is_(False))
    ).scalars().all()
    mistakes_by_chapter = Counter(m.chapter_id for m in mistake_rows if m.chapter_id)

    recent_attempts = db.execute(
        select(StudentAttempt.question_id, StudentAttempt.is_correct, StudentAttempt.attempted_at)
        .where(StudentAttempt.user_id == user_id)
        .order_by(desc(StudentAttempt.attempted_at))
        .limit(100)
    ).all()
    last_seen: dict[str, tuple[bool, datetime]] = {}
    for qid, is_corr, dt in recent_attempts:
        if qid not in last_seen:
            last_seen[qid] = (bool(is_corr), _as_utc(dt) or _utcnow())

    scored: list[tuple[Question, float, str]] = []
    for q in candidates:
        score = 50.0
        reasons: list[str] = []

        mr = mastery_by_topic.get(q.topic_id)
        if mr is None:
            score += 18.0
            reasons.append("Unpracticed topic (diagnostic coverage)")
        else:
            deficit = max(0.0, 100.0 - mr.mastery_score)
            score += deficit * 0.35
            if mr.mastery_score < 60:
                reasons.append(f"Low mastery ({mr.mastery_score:.0f}/100)")
            # Difficulty alignment
            target_diff = 1.5 + (mr.mastery_score / 100.0) * 2.8
            diff_gap = abs(q.difficulty - target_diff)
            score += max(0.0, 15.0 - diff_gap * 6.0)

        m_count = mistakes_by_chapter.get(q.chapter_id, 0)
        if m_count > 0:
            score += min(m_count * 7.0, 25.0)
            reasons.append(f"Targets {m_count} active mistake(s) in chapter")

        seen = last_seen.get(q.id)
        if seen is not None:
            was_correct, dt = seen
            if was_correct:
                score -= 22.0
                reasons.append("Already answered correctly")
            else:
                score += 10.0
                reasons.append("Revision after previous incorrect attempt")

        reason_str = "; ".join(reasons) if reasons else "Balanced syllabus practice"
        scored.append((q, round(score, 2), reason_str))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:limit]


def build_dashboard_payload(db: Session, user_id: str) -> dict[str, Any]:
    """Compute student dashboard strictly from actual database records."""
    attempts = db.execute(
        select(StudentAttempt)
        .where(StudentAttempt.user_id == user_id)
        .order_by(StudentAttempt.attempted_at.asc())
    ).scalars().all()
    solutions_count = len(
        db.execute(select(SubmittedSolution.id).where(SubmittedSolution.user_id == user_id)).scalars().all()
    )
    mistakes = db.execute(
        select(MistakeRecord).where(MistakeRecord.user_id == user_id).order_by(desc(MistakeRecord.occurred_at))
    ).scalars().all()
    mastery_rows = db.execute(select(MasteryRecord).where(MasteryRecord.user_id == user_id)).scalars().all()
    test_results = db.execute(
        select(TestResult).where(TestResult.user_id == user_id).order_by(desc(TestResult.completed_at)).limit(5)
    ).scalars().all()
    subjects = db.execute(select(Subject).order_by(Subject.display_order)).scalars().all()
    chapters = {c.id: c for c in db.execute(select(Chapter)).scalars().all()}
    recommendations = db.execute(
        select(Recommendation)
        .where(Recommendation.user_id == user_id, Recommendation.is_completed.is_(False))
        .order_by(Recommendation.priority.asc(), desc(Recommendation.created_at))
        .limit(5)
    ).scalars().all()

    if not recommendations:
        recommendations = refresh_recommendations(db, user_id)
        db.commit()

    is_new = len(attempts) == 0 and solutions_count == 0
    total_attempts = len(attempts)
    correct_attempts = sum(1 for a in attempts if a.is_correct)
    accuracy = round((correct_attempts / total_attempts) * 100.0, 1) if total_attempts else 0.0
    avg_time = round(sum(a.time_spent_seconds for a in attempts) / total_attempts, 1) if total_attempts else 0.0

    # Practice consistency (distinct active days in last 14 days)
    cutoff_14 = _utcnow() - timedelta(days=14)
    active_days = {(_as_utc(a.attempted_at) or _utcnow()).date().isoformat() for a in attempts if (_as_utc(a.attempted_at) or _utcnow()) >= cutoff_14}

    # Subject-wise breakdown
    q_ids = {a.question_id for a in attempts}
    questions_map = (
        {q.id: q for q in db.execute(select(Question).where(Question.id.in_(q_ids))).scalars().all()}
        if q_ids
        else {}
    )
    subj_bucket: dict[str, dict[str, Any]] = {
        s.id: {"subject_id": s.id, "code": s.code, "name": s.name, "attempts": 0, "correct": 0, "accuracy": 0.0, "avg_mastery": 0.0}
        for s in subjects
    }
    for a in attempts:
        q = questions_map.get(a.question_id)
        if q and q.subject_id in subj_bucket:
            subj_bucket[q.subject_id]["attempts"] += 1
            if a.is_correct:
                subj_bucket[q.subject_id]["correct"] += 1

    mastery_by_subj: dict[str, list[float]] = defaultdict(list)
    for mr in mastery_rows:
        mastery_by_subj[mr.subject_id].append(mr.mastery_score)
    for sid, b in subj_bucket.items():
        if b["attempts"] > 0:
            b["accuracy"] = round((b["correct"] / b["attempts"]) * 100.0, 1)
        scores = mastery_by_subj.get(sid, [])
        if scores:
            b["avg_mastery"] = round(sum(scores) / len(scores), 1)

    # Chapter mastery aggregated
    chapter_agg: dict[str, dict[str, Any]] = {}
    for mr in mastery_rows:
        if not mr.chapter_id or mr.chapter_id not in chapters:
            continue
        ch = chapters[mr.chapter_id]
        bucket = chapter_agg.setdefault(
            ch.id,
            {
                "chapter_id": ch.id,
                "chapter_name": ch.name,
                "subject_id": mr.subject_id,
                "subject_name": subj_bucket.get(mr.subject_id, {}).get("name", ""),
                "attempts": 0,
                "correct": 0,
                "mastery_scores": [],
            },
        )
        bucket["attempts"] += mr.attempts_count
        bucket["correct"] += mr.correct_count
        bucket["mastery_scores"].append(mr.mastery_score)

    chapter_mastery = []
    for item in chapter_agg.values():
        acc = (item["correct"] / item["attempts"] * 100.0) if item["attempts"] else 0.0
        ms = sum(item["mastery_scores"]) / len(item["mastery_scores"]) if item["mastery_scores"] else 0.0
        chapter_mastery.append(
            {
                "chapter_id": item["chapter_id"],
                "chapter_name": item["chapter_name"],
                "subject_name": item["subject_name"],
                "attempts": item["attempts"],
                "accuracy": round(acc, 1),
                "mastery_score": round(ms, 1),
            }
        )
    chapter_mastery.sort(key=lambda x: x["mastery_score"])
    weakest = chapter_mastery[:4]
    strongest = list(reversed(chapter_mastery[-4:]))

    # Daily learning trend (last 14 days strictly from actual attempts)
    trend_map: dict[str, dict[str, Any]] = defaultdict(lambda: {"attempts": 0, "correct": 0})
    for a in attempts:
        dt = _as_utc(a.attempted_at)
        if dt and dt >= cutoff_14:
            key = dt.date().isoformat()
            trend_map[key]["attempts"] += 1
            if a.is_correct:
                trend_map[key]["correct"] += 1
    learning_trends = [
        {
            "date": d,
            "attempts": v["attempts"],
            "correct": v["correct"],
            "accuracy": round((v["correct"] / v["attempts"]) * 100.0, 1) if v["attempts"] else 0.0,
        }
        for d, v in sorted(trend_map.items())
    ]

    mock_map = (
        {m.id: m.title for m in db.execute(select(MockTest).where(MockTest.id.in_({t.mock_test_id for t in test_results}))).scalars().all()}
        if test_results
        else {}
    )

    overall_mastery = round(sum(c["mastery_score"] for c in chapter_mastery) / len(chapter_mastery), 1) if chapter_mastery else 0.0

    # Milestones based strictly on real achievements
    milestones = [
        {"title": "First Problem Solved", "achieved": correct_attempts >= 1, "progress": min(correct_attempts, 1), "target": 1},
        {"title": "Solution Lab Analyzed", "achieved": solutions_count >= 1, "progress": min(solutions_count, 1), "target": 1},
        {"title": "10 Verified Attempts", "achieved": total_attempts >= 10, "progress": min(total_attempts, 10), "target": 10},
        {"title": "3 Active Study Days", "achieved": len(active_days) >= 3, "progress": min(len(active_days), 3), "target": 3},
    ]

    return {
        "is_new_student": is_new,
        "summary": {
            "overall_mastery": overall_mastery,
            "total_attempts": total_attempts,
            "correct_attempts": correct_attempts,
            "accuracy": accuracy,
            "avg_time_seconds": avg_time,
            "active_days_last_14": len(active_days),
            "solutions_analyzed": solutions_count,
            "unresolved_mistakes": sum(1 for m in mistakes if not m.resolved),
        },
        "subject_performance": list(subj_bucket.values()),
        "chapter_mastery": chapter_mastery,
        "weakest_concepts": weakest,
        "strongest_concepts": strongest,
        "learning_trends": learning_trends,
        "recent_mistakes": [
            {
                "id": m.id,
                "error_category": m.error_category,
                "summary": m.summary,
                "chapter_name": chapters[m.chapter_id].name if m.chapter_id in chapters else "General",
                "severity": m.severity,
                "resolved": m.resolved,
                "occurred_at": m.occurred_at.isoformat(),
            }
            for m in mistakes[:6]
        ],
        "recent_tests": [
            {
                "id": t.id,
                "title": mock_map.get(t.mock_test_id, "Mock Test"),
                "score_awarded": t.score_awarded,
                "max_score": t.max_score,
                "accuracy": t.accuracy,
                "completed_at": t.completed_at.isoformat(),
            }
            for t in test_results
        ],
        "recommendations": [
            {
                "id": r.id,
                "recommendation_type": r.recommendation_type,
                "priority": r.priority,
                "title": r.title,
                "rationale": r.rationale,
                "action_url": r.action_url,
                "evidence_json": r.evidence_json,
            }
            for r in recommendations
        ],
        "milestones": milestones,
    }


def build_mistake_dna_payload(db: Session, user_id: str) -> dict[str, Any]:
    """Compute longitudinal Mistake DNA profile from actual mistake records."""
    mistakes = db.execute(
        select(MistakeRecord).where(MistakeRecord.user_id == user_id).order_by(MistakeRecord.occurred_at.asc())
    ).scalars().all()
    chapters = {c.id: c.name for c in db.execute(select(Chapter)).scalars().all()}
    subjects = {s.id: s.name for s in db.execute(select(Subject)).scalars().all()}

    if not mistakes:
        return {
            "has_data": False,
            "total_mistakes": 0,
            "unresolved_count": 0,
            "note": "No mistakes recorded yet. Mistake frequency reflects practice areas to refine—never intelligence or ability.",
            "error_distribution": [],
            "topic_heatmap": [],
            "historical_trends": [],
            "repeated_mistakes": [],
            "records": [],
        }

    cat_counts = Counter(m.error_category for m in mistakes)
    error_distribution = [
        {"category": cat, "label": cat.replace("_", " ").title(), "count": count}
        for cat, count in cat_counts.most_common()
    ]

    # Chapter × error_category heatmap
    heatmap_bucket: dict[str, dict[str, Any]] = {}
    for m in mistakes:
        ch_name = chapters.get(m.chapter_id or "", "General / Custom")
        subj_name = subjects.get(m.subject_id or "", "Unassigned")
        entry = heatmap_bucket.setdefault(
            ch_name, {"chapter_name": ch_name, "subject_name": subj_name, "total": 0, "categories": defaultdict(int)}
        )
        entry["total"] += 1
        entry["categories"][m.error_category] += 1
    topic_heatmap = [
        {
            "chapter_name": v["chapter_name"],
            "subject_name": v["subject_name"],
            "total": v["total"],
            "top_category": max(v["categories"].items(), key=lambda kv: kv[1])[0],
            "breakdown": dict(v["categories"]),
        }
        for v in sorted(heatmap_bucket.values(), key=lambda x: x["total"], reverse=True)
    ]

    # Daily trend
    trend_map: dict[str, int] = defaultdict(int)
    for m in mistakes:
        dt = _as_utc(m.occurred_at)
        if dt:
            trend_map[dt.date().isoformat()] += 1
    historical_trends = [{"date": d, "count": c} for d, c in sorted(trend_map.items())]

    # Repeated mistake patterns (count >= 2)
    rec_counts = Counter(m.recurring_key for m in mistakes if m.recurring_key)
    repeated = []
    for key, cnt in rec_counts.most_common(10):
        ch_id, err_cat = key.split(":", 1) if ":" in key else ("", key)
        repeated.append(
            {
                "recurring_key": key,
                "chapter_name": chapters.get(ch_id, "General"),
                "error_category": err_cat,
                "label": err_cat.replace("_", " ").title(),
                "occurrences": cnt,
                "is_recurring": cnt >= 2,
            }
        )

    return {
        "has_data": True,
        "total_mistakes": len(mistakes),
        "unresolved_count": sum(1 for m in mistakes if not m.resolved),
        "note": "Mistake DNA tracks error patterns purely to guide targeted practice and does not measure intelligence or innate ability.",
        "error_distribution": error_distribution,
        "topic_heatmap": topic_heatmap,
        "historical_trends": historical_trends,
        "repeated_mistakes": repeated,
        "records": [
            {
                "id": m.id,
                "error_category": m.error_category,
                "label": m.error_category.replace("_", " ").title(),
                "chapter_name": chapters.get(m.chapter_id or "", "General"),
                "summary": m.summary,
                "severity": m.severity,
                "resolved": m.resolved,
                "occurred_at": m.occurred_at.isoformat(),
            }
            for m in reversed(mistakes[-30:])
        ],
    }


def build_performance_intelligence_payload(db: Session, user_id: str) -> dict[str, Any]:
    """Statistical & linear trend analytics with explicit uncertainty and NO fabricated rank claims."""
    attempts = db.execute(
        select(StudentAttempt).where(StudentAttempt.user_id == user_id).order_by(StudentAttempt.attempted_at.asc())
    ).scalars().all()
    if not attempts:
        return {
            "has_data": False,
            "total_attempts": 0,
            "difficulty_adjusted_score": 0.0,
            "consistency_index": 0.0,
            "avg_time_seconds": 0.0,
            "accuracy": 0.0,
            "difficulty_bands": [],
            "forecast": {
                "available": False,
                "reason": "At least 5 recorded attempts across practice sessions are required before computing a trend estimate.",
                "disclaimer": "JEE Intelligence does not claim JEE rank predictions without large representative validation datasets.",
            },
        }

    q_ids = {a.question_id for a in attempts}
    q_map = {q.id: q for q in db.execute(select(Question).where(Question.id.in_(q_ids))).scalars().all()}

    weighted_num = 0.0
    weighted_den = 0.0
    times = []
    bands: dict[str, dict[str, Any]] = {
        "Foundation (1.0-2.4)": {"band": "Foundation (1.0-2.4)", "attempts": 0, "correct": 0, "avg_time": 0.0, "_times": []},
        "Core JEE Main (2.5-3.2)": {"band": "Core JEE Main (2.5-3.2)", "attempts": 0, "correct": 0, "avg_time": 0.0, "_times": []},
        "Advanced (3.3-5.0)": {"band": "Advanced (3.3-5.0)", "attempts": 0, "correct": 0, "avg_time": 0.0, "_times": []},
    }
    for a in attempts:
        q = q_map.get(a.question_id)
        diff = float(q.difficulty) if q else 2.5
        weighted_den += diff
        if a.is_correct:
            weighted_num += diff
        times.append(a.time_spent_seconds)
        if diff < 2.5:
            bk = "Foundation (1.0-2.4)"
        elif diff <= 3.2:
            bk = "Core JEE Main (2.5-3.2)"
        else:
            bk = "Advanced (3.3-5.0)"
        bands[bk]["attempts"] += 1
        if a.is_correct:
            bands[bk]["correct"] += 1
        bands[bk]["_times"].append(a.time_spent_seconds)

    diff_adj_score = round((weighted_num / weighted_den) * 100.0, 1) if weighted_den else 0.0
    accuracy = round((sum(1 for a in attempts if a.is_correct) / len(attempts)) * 100.0, 1)
    avg_time = round(float(np.mean(times)), 1) if times else 0.0

    cutoff = _utcnow() - timedelta(days=14)
    active_days = {(_as_utc(a.attempted_at) or _utcnow()).date().isoformat() for a in attempts if (_as_utc(a.attempted_at) or _utcnow()) >= cutoff}
    consistency_idx = round(min((len(active_days) / 14.0) * 100.0, 100.0), 1)

    difficulty_bands = []
    for b in bands.values():
        acc_b = round((b["correct"] / b["attempts"]) * 100.0, 1) if b["attempts"] else 0.0
        avg_t = round(float(np.mean(b["_times"])), 1) if b["_times"] else 0.0
        difficulty_bands.append({"band": b["band"], "attempts": b["attempts"], "correct": b["correct"], "accuracy": acc_b, "avg_time_seconds": avg_t})

    # Simple rolling linear regression forecast with explicit residual uncertainty when n >= 5
    forecast: dict[str, Any]
    if len(attempts) >= 5:
        y = np.array([100.0 if a.is_correct else 0.0 for a in attempts], dtype=float)
        # Compute cumulative running accuracy for smooth trend estimation
        running = np.cumsum(y) / np.arange(1, len(y) + 1)
        x = np.arange(len(running), dtype=float)
        slope, intercept = np.polyfit(x, running, 1)
        preds = slope * x + intercept
        residual_std = float(np.std(running - preds))
        projected = float(np.clip(slope * (len(running) + 4) + intercept, 0.0, 100.0))
        uncertainty = round(max(residual_std * 1.96, 5.0), 1)
        forecast = {
            "available": True,
            "projected_accuracy_next_5": round(projected, 1),
            "lower_bound": round(max(0.0, projected - uncertainty), 1),
            "upper_bound": round(min(100.0, projected + uncertainty), 1),
            "trend_slope_per_attempt": round(float(slope), 2),
            "sample_size": len(attempts),
            "method": "ordinary_least_squares_running_accuracy",
            "disclaimer": (
                "Statistical trend estimate only (±95% residual band). Small sample sizes carry wide uncertainty. "
                "This platform does NOT claim official JEE rank predictions."
            ),
        }
    else:
        forecast = {
            "available": False,
            "reason": f"Currently {len(attempts)}/5 recorded attempts. Solve {5 - len(attempts)} more question(s) to unlock trend estimation.",
            "disclaimer": "This platform does NOT claim official JEE rank predictions without large validated exam datasets.",
        }

    return {
        "has_data": True,
        "total_attempts": len(attempts),
        "accuracy": accuracy,
        "difficulty_adjusted_score": diff_adj_score,
        "consistency_index": consistency_idx,
        "avg_time_seconds": avg_time,
        "difficulty_bands": difficulty_bands,
        "forecast": forecast,
    }


def build_mentor_context(db: Session, user_id: str) -> dict[str, Any]:
    """Assemble grounded student records dict for Personal AI Mentor RAG."""
    dash = build_dashboard_payload(db, user_id)
    dna = build_mistake_dna_payload(db, user_id)
    top_mistakes = []
    for item in dna.get("error_distribution", [])[:5]:
        top_ch = next(
            (r["chapter_name"] for r in dna.get("repeated_mistakes", []) if r["error_category"] == item["category"]),
            None,
        )
        top_mistakes.append({"category": item["category"], "count": item["count"], "top_chapter": top_ch})
    return {
        "total_attempts": dash["summary"]["total_attempts"],
        "overall_accuracy": dash["summary"]["accuracy"],
        "avg_time_seconds": dash["summary"]["avg_time_seconds"],
        "subject_stats": [
            {"subject_name": s["name"], "attempts": s["attempts"], "correct": s["correct"], "accuracy": s["accuracy"]}
            for s in dash["subject_performance"]
        ],
        "weak_chapters": dash["weakest_concepts"],
        "strong_chapters": dash["strongest_concepts"],
        "top_mistakes": top_mistakes,
        "recent_tests": [
            {"title": t["title"], "score": t["score_awarded"], "max_score": t["max_score"], "accuracy": t["accuracy"]}
            for t in dash["recent_tests"]
        ],
    }

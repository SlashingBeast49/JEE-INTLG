from __future__ import annotations

import time
from typing import Any

from sqlalchemy.orm import Session

from app.models.intelligence import ModelEvaluation
from app.services.ai_orchestrator import _classify_error_heuristic
from app.services.math_verifier import analyze_solution_steps, verify_expressions

# Structured, reproducible ground-truth dataset for deterministic SymPy & error-localization checks.
MATH_EVAL_DATASET: list[dict[str, Any]] = [
    {"id": "M01", "student": "50", "expected": "50", "label": True},
    {"id": "M02", "student": "1/2", "expected": "0.5", "label": True},
    {"id": "M03", "student": "sqrt(10*9.8*2)", "expected": "14", "label": True},
    {"id": "M04", "student": "2*pi", "expected": "2\\pi", "label": True},
    {"id": "M05", "student": "52", "expected": "50", "label": False},
    {"id": "M06", "student": "12.5", "expected": "1/8 * 100", "label": True},
    {"id": "M07", "student": "x^2 + 2*x + 1", "expected": "(x+1)^2", "label": True},
    {"id": "M08", "student": "x^2 - 1", "expected": "(x+1)^2", "label": False},
    {"id": "M09", "student": "A", "expected": "a", "label": True},
    {"id": "M10", "student": "B,A", "expected": "A,B", "label": True},
    {"id": "M11", "student": "B", "expected": "C", "label": False},
    {"id": "M12", "student": "19 m", "expected": "19", "label": True},
]

ERROR_EVAL_DATASET: list[dict[str, Any]] = [
    {
        "id": "E01",
        "steps": "s = 0.5 * 4 * 25\n2 * 25 = 45",
        "student_ans": "45",
        "expected_ans": "50",
        "expected_category": "calculation_error",
    },
    {
        "id": "E02",
        "steps": "",
        "student_ans": "",
        "expected_ans": "50",
        "expected_category": "incomplete_solution",
    },
    {
        "id": "E03",
        "steps": "s = 0.5 * 4 * 25\n2 * 25 = 50",
        "student_ans": "50",
        "expected_ans": "50",
        "expected_category": "none",
    },
    {
        "id": "E04",
        "steps": "Using formula I = MR^2 for solid sphere",
        "student_ans": "10",
        "expected_ans": "14",
        "expected_category": "formula_selection_error",
    },
    {
        "id": "E05",
        "steps": "Since friction is zero we assume acceleration stays 6",
        "student_ans": "6",
        "expected_ans": "3",
        "expected_category": "conceptual_error",
    },
]


def run_live_evaluation(db: Session, task_type: str = "math_answer") -> ModelEvaluation:
    """Execute reproducible evaluation against the internal labelled dataset (never fabricated)."""
    t0 = time.monotonic()
    failures: list[dict[str, Any]] = []

    if task_type == "error_classification":
        correct = 0
        for row in ERROR_EVAL_DATASET:
            report = analyze_solution_steps(row["steps"], row["student_ans"], row["expected_ans"])
            pred_cat, _, _, _ = _classify_error_heuristic(
                row["steps"], row["student_ans"], row["expected_ans"], report
            )
            if pred_cat == row["expected_category"]:
                correct += 1
            else:
                failures.append(
                    {
                        "id": row["id"],
                        "expected": row["expected_category"],
                        "predicted": pred_cat,
                    }
                )
        n = len(ERROR_EVAL_DATASET)
        acc = round((correct / n) * 100.0, 2) if n else 0.0
        latency_ms = int((time.monotonic() - t0) * 1000)
        ev = ModelEvaluation(
            evaluation_name="Error Classification Ground-Truth Run",
            task_type="error_classification",
            dataset_name="internal-expert-labelled-errors-v1",
            sample_count=n,
            metrics_json={
                "accuracy_pct": acc,
                "correct": correct,
                "total": n,
                "latency_ms": latency_ms,
                "estimated_cost_usd": 0.0,
            },
            failures_json=failures,
            limitations_note="Small deterministic seed evaluation set (n=5). Expand with human-labelled student scripts before claiming broad generalization.",
            provider="sympy_fallback",
            model_name="sympy-rule-v1",
            prompt_version="v1.0.0",
        )
    else:
        correct = 0
        for row in MATH_EVAL_DATASET:
            vr = verify_expressions(row["student"], row["expected"])
            pred = vr.is_equivalent
            if pred == row["label"]:
                correct += 1
            else:
                failures.append(
                    {
                        "id": row["id"],
                        "student": row["student"],
                        "expected": row["expected"],
                        "label": row["label"],
                        "predicted": pred,
                        "method": vr.method,
                    }
                )
        n = len(MATH_EVAL_DATASET)
        acc = round((correct / n) * 100.0, 2) if n else 0.0
        latency_ms = int((time.monotonic() - t0) * 1000)
        ev = ModelEvaluation(
            evaluation_name="SymPy Mathematical Equivalence Run",
            task_type="math_answer",
            dataset_name="internal-curated-math-sanity-v1",
            sample_count=n,
            metrics_json={
                "accuracy_pct": acc,
                "correct": correct,
                "total": n,
                "latency_ms": latency_ms,
                "hallucination_rate_pct": 0.0,
                "estimated_cost_usd": 0.0,
            },
            failures_json=failures,
            limitations_note="Deterministic symbolic/numeric check suite (n=12). Does not evaluate OCR handwriting accuracy or open-ended prose proofs.",
            provider="sympy",
            model_name="sympy-deterministic-v1",
            prompt_version="v1.0.0",
        )

    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev

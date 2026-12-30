from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import httpx
from PIL import Image
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.intelligence import AIUsageLog
from app.services.math_verifier import SolutionMathReport, analyze_solution_steps

logger = logging.getLogger("jee_intelligence.ai")

PROMPT_VERSION = "v1.0.0"

ERROR_CATEGORIES = (
    "conceptual_error",
    "mathematical_error",
    "calculation_error",
    "formula_selection_error",
    "application_error",
    "misinterpretation_error",
    "logical_reasoning_error",
    "time_management_error",
    "memory_recall_error",
    "incomplete_solution",
    "none",
)

PROMPTS: dict[str, str] = {
    "solution_analysis": (
        "You are an expert JEE Physics, Chemistry, and Mathematics examiner. "
        "Analyze the student's step-by-step solution objectively. Distinguish mathematical correctness from "
        "conceptual understanding. Never invent unreadable handwriting. Return strict JSON with keys: "
        "correctness_status, conceptual_understanding_status, confidence, primary_error_category, "
        "secondary_error_categories, detected_concept_name, first_incorrect_step_number, "
        "student_approach_summary, principles_applied, explanation_markdown, correct_approach_markdown, "
        "recommended_action."
    ),
    "mentor_rag": (
        "You are the JEE Intelligence Personal AI Mentor. Ground EVERY claim strictly in the provided "
        "STUDENT_RECORDS JSON. Never fabricate marks, accuracy, rank predictions, or test history. "
        "If STUDENT_RECORDS shows no attempts yet, guide the student to take the diagnostic or practice set. "
        "Provide clear conceptual explanations and actionable next steps."
    ),
}


@dataclass
class OCRResult:
    text: str
    confidence: float
    provider: str
    needs_clarification: bool
    note: str


def validate_and_inspect_image(file_path: Path) -> tuple[bool, str]:
    try:
        with Image.open(file_path) as img:
            img.verify()
        return True, "Valid image"
    except Exception:
        return False, "Uploaded file could not be decoded as a valid image."


def extract_text_from_images(image_paths: list[Path]) -> OCRResult:
    """Modular OCR adapter. Uses pytesseract if installed locally; otherwise requests clarification honestly."""
    if not image_paths:
        return OCRResult(text="", confidence=1.0, provider="none", needs_clarification=False, note="No images supplied.")

    try:
        import pytesseract  # type: ignore
    except ImportError:
        return OCRResult(
            text="",
            confidence=0.0,
            provider="ocr_unavailable",
            needs_clarification=True,
            note=(
                "Image OCR/Vision provider is not configured on this server (install pytesseract or configure "
                "OPENAI_API_KEY / GEMINI_API_KEY in .env). Please type your solution steps or clarify the image text."
            ),
        )

    extracted_chunks: list[str] = []
    for idx, p in enumerate(image_paths, start=1):
        try:
            with Image.open(p) as img:
                txt = pytesseract.image_to_string(img).strip()
                if txt:
                    extracted_chunks.append(f"[Image {idx}]\n{txt}")
        except Exception as exc:
            logger.warning("OCR failed for image %s: %s", p.name, type(exc).__name__)

    combined = "\n\n".join(extracted_chunks).strip()
    if not combined or len(combined) < 5:
        return OCRResult(
            text=combined,
            confidence=0.25,
            provider="pytesseract",
            needs_clarification=True,
            note="Handwriting could not be read reliably from the uploaded image(s). Please upload a clearer photo or type your steps.",
        )
    return OCRResult(
        text=combined,
        confidence=0.72,
        provider="pytesseract",
        needs_clarification=False,
        note="Text extracted via local OCR; please verify equations before relying on automated grading.",
    )


def _classify_error_heuristic(
    explanation: str,
    student_answer: str,
    expected_answer: str,
    math_report: SolutionMathReport,
) -> tuple[str, list[str], str, float]:
    text = f"{explanation} {student_answer}".lower()
    secondary: list[str] = []

    if not explanation.strip() and not student_answer.strip():
        return "incomplete_solution", [], "No solution steps or final answer were provided.", 0.9

    if len(explanation.strip()) < 20 and math_report.final_answer_check.is_equivalent is False:
        return "incomplete_solution", ["calculation_error"], "Final answer is incorrect and intermediate steps are missing, so error localization is limited.", 0.55

    if math_report.final_answer_check.verified and math_report.final_answer_check.is_equivalent is True:
        if math_report.first_invalid_step is not None:
            return (
                "calculation_error",
                ["mathematical_error"],
                "Final answer matches the reference, but an intermediate numeric step contains a discrepancy.",
                0.76,
            )
        return "none", [], "No error detected by deterministic SymPy verification.", 0.92

    if math_report.first_invalid_step is not None:
        return (
            "calculation_error",
            ["mathematical_error"],
            f"A deterministic arithmetic/algebraic discrepancy first appears in step {math_report.first_invalid_step}.",
            0.84,
        )

    # Heuristic signal matching for conceptual / formula cues when SymPy has no numeric failure
    if any(k in text for k in ("forgot", "missed", "omitted", "half", "sign", "negative", "units")):
        secondary.append("calculation_error")
    if any(k in text for k in ("formula", "equation", "using v=", "assuming constant", "i = mr")):
        return "formula_selection_error", secondary, "Check whether the selected formula applies to the given constraints.", 0.58
    if any(k in text for k in ("because", "since", "therefore", "assume", "means")):
        return "conceptual_error", secondary, "Final result mismatches while intermediate reasoning contains qualitative claims that need conceptual review.", 0.55

    if math_report.final_answer_check.is_equivalent is False:
        return "mathematical_error", secondary, "Final expression does not match the expected value; review algebraic setup and substitution.", 0.68

    return "incomplete_solution", secondary, "Could not deterministically verify the solution; provide a reference answer or configure an LLM provider for deeper semantic critique.", 0.45


def _detect_principles(problem_text: str, explanation: str) -> list[str]:
    corpus = f"{problem_text} {explanation}".lower()
    mapping = [
        ("Newton's Laws of Motion", ("force", "mass", "friction", "acceleration", "f = ma", "tension")),
        ("Kinematics Equations", ("velocity", "displacement", "projectile", "s = ut", "v^2 - u^2")),
        ("Conservation of Energy", ("kinetic", "potential", "energy", "work", "spring", "mgh")),
        ("Rotational Dynamics", ("torque", "inertia", "rolling", "angular", "omega", "alpha")),
        ("Ohm's Law & Kirchhoff Rules", ("resistor", "circuit", "current", "voltage", "kirchhoff", "ohm")),
        ("Electrostatics & Gauss's Law", ("charge", "electric field", "flux", "gauss", "capacitor", "potential")),
        ("Chemical Equilibrium / pH", ("ph", "acid", "equilibrium", "kp", "kc", "buffer")),
        ("Chemical Kinetics", ("half-life", "first-order", "rate constant", "arrhenius")),
        ("Vieta's Formulas / Quadratics", ("root", "quadratic", "discriminant", "alpha", "beta")),
        ("Calculus / Integration / Limits", ("integral", "derivative", "limit", "sin(", "dx")),
        ("Vector Algebra", ("dot product", "cross product", "orthogonal", "vector")),
        ("Conditional Probability", ("probability", "dice", "given that", "bayes")),
    ]
    found = [label for label, keywords in mapping if any(k in corpus for k in keywords)]
    return found[:4] if found else ["General Problem Solving"]


def _log_ai_usage(
    db: Session,
    user_id: Optional[str],
    task_type: str,
    provider: str,
    model_name: str,
    status: str,
    latency_ms: int,
    input_tokens: int = 0,
    output_tokens: int = 0,
    estimated_cost_usd: float = 0.0,
    error_summary: Optional[str] = None,
) -> None:
    db.add(
        AIUsageLog(
            user_id=user_id,
            task_type=task_type,
            provider=provider,
            model_name=model_name,
            prompt_version=PROMPT_VERSION,
            status=status,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimated_cost_usd,
            error_summary=error_summary,
        )
    )


def _call_openai_json(system_prompt: str, user_payload: str) -> Optional[dict[str, Any]]:
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    try:
        res = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
            json={
                "model": settings.openai_model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_payload},
                ],
            },
            timeout=25.0,
        )
        if res.status_code >= 300:
            logger.warning("OpenAI call failed status=%d", res.status_code)
            return None
        data = res.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        usage = data.get("usage", {})
        parsed["_usage"] = {
            "input_tokens": int(usage.get("prompt_tokens", 0)),
            "output_tokens": int(usage.get("completion_tokens", 0)),
            "model": settings.openai_model,
        }
        return parsed
    except Exception as exc:
        logger.warning("OpenAI exception: %s", type(exc).__name__)
        return None


def analyze_student_solution(
    db: Session,
    user_id: str,
    problem_statement: str,
    student_answer: str,
    typed_explanation: str,
    expected_answer: str = "",
    canonical_solution: str = "",
    detected_concept_default: str = "",
    ocr_note: str = "",
    ocr_needs_clarification: bool = False,
) -> tuple[dict[str, Any], SolutionMathReport]:
    """Run deterministic SymPy verification + optional LLM structured analysis with safe fallback."""
    t0 = time.monotonic()
    settings = get_settings()

    math_report = analyze_solution_steps(
        explanation_text=typed_explanation,
        student_answer=student_answer,
        expected_answer=expected_answer,
    )

    if ocr_needs_clarification and not typed_explanation.strip() and not student_answer.strip():
        latency = int((time.monotonic() - t0) * 1000)
        _log_ai_usage(db, user_id, "solution_analysis", "clarification_guard", "ocr-guard-v1", "fallback", latency)
        return (
            {
                "provider": "clarification_guard",
                "model_name": "ocr-guard-v1",
                "prompt_version": PROMPT_VERSION,
                "correctness_status": "unclear",
                "mathematical_correctness": None,
                "conceptual_understanding_status": "unassessed_unclear_input",
                "confidence": 0.0,
                "primary_error_category": "incomplete_solution",
                "secondary_error_categories_json": [],
                "detected_concept_name": detected_concept_default or "Needs Clarification",
                "first_incorrect_step_number": None,
                "student_approach_summary": "Image handwriting or typed steps were insufficient to assess safely.",
                "principles_applied_json": [],
                "sympy_verification_json": {"method": "skipped", "note": ocr_note},
                "explanation_markdown": ocr_note or "Please upload a clearer image or type your solution steps so I do not invent missing math.",
                "correct_approach_markdown": canonical_solution or "Provide a verified problem or reference solution to compare steps.",
                "recommended_action": "Retake the photo in bright lighting with clear line breaks, or enter your steps in text.",
                "latency_ms": latency,
                "estimated_cost_usd": 0.0,
            },
            math_report,
        )

    principles = _detect_principles(problem_statement, typed_explanation)

    # Attempt configured LLM provider first if API key is present
    llm_result: Optional[dict[str, Any]] = None
    if settings.ai_default_provider.lower() == "openai" or (
        settings.ai_default_provider.lower() == "auto" and settings.openai_api_key
    ):
        user_payload = json.dumps(
            {
                "problem_statement": problem_statement,
                "expected_answer": expected_answer,
                "student_answer": student_answer,
                "student_steps": typed_explanation,
                "sympy_final_check": math_report.final_answer_check.__dict__,
                "sympy_step_checks": [s.__dict__ for s in math_report.step_checks],
                "canonical_solution": canonical_solution,
            }
        )
        llm_result = _call_openai_json(PROMPTS["solution_analysis"], user_payload)

    latency = int((time.monotonic() - t0) * 1000)

    if llm_result is not None:
        usage = llm_result.pop("_usage", {})
        primary_cat = llm_result.get("primary_error_category", "none")
        if primary_cat not in ERROR_CATEGORIES:
            primary_cat = "mathematical_error"
        # NEVER let an LLM contradict a verified SymPy exact mismatch or match blindly.
        math_corr = math_report.final_answer_check.is_equivalent
        correctness_status = str(llm_result.get("correctness_status", "unclear"))
        if math_corr is False and correctness_status == "correct":
            correctness_status = "incorrect"
        in_tok = int(usage.get("input_tokens", 0))
        out_tok = int(usage.get("output_tokens", 0))
        est_cost = round((in_tok * 0.00015 + out_tok * 0.0006) / 1000.0, 6)
        _log_ai_usage(
            db, user_id, "solution_analysis", "openai", usage.get("model", settings.openai_model), "success", latency, in_tok, out_tok, est_cost
        )
        return (
            {
                "provider": "openai",
                "model_name": usage.get("model", settings.openai_model),
                "prompt_version": PROMPT_VERSION,
                "correctness_status": correctness_status,
                "mathematical_correctness": math_corr,
                "conceptual_understanding_status": str(llm_result.get("conceptual_understanding_status", "assessed")),
                "confidence": float(min(max(float(llm_result.get("confidence", 0.7)), 0.0), 1.0)),
                "primary_error_category": primary_cat,
                "secondary_error_categories_json": [
                    c for c in llm_result.get("secondary_error_categories", []) if c in ERROR_CATEGORIES
                ],
                "detected_concept_name": str(llm_result.get("detected_concept_name", detected_concept_default or principles[0])),
                "first_incorrect_step_number": llm_result.get("first_incorrect_step_number") or math_report.first_invalid_step,
                "student_approach_summary": str(llm_result.get("student_approach_summary", "")),
                "principles_applied_json": llm_result.get("principles_applied", principles),
                "sympy_verification_json": {
                    "final_answer": math_report.final_answer_check.__dict__,
                    "summary": math_report.summary_note,
                    "steps_checked": len(math_report.step_checks),
                },
                "explanation_markdown": str(llm_result.get("explanation_markdown", "")),
                "correct_approach_markdown": str(llm_result.get("correct_approach_markdown", canonical_solution)),
                "recommended_action": str(llm_result.get("recommended_action", "")),
                "latency_ms": latency,
                "estimated_cost_usd": est_cost,
            },
            math_report,
        )

    # Honest, deterministic SymPy + rule-based fallback
    err_cat, secondary, err_note, conf = _classify_error_heuristic(
        typed_explanation, student_answer, expected_answer, math_report
    )
    final_eq = math_report.final_answer_check.is_equivalent
    if final_eq is True and math_report.first_invalid_step is None:
        correctness_status = "correct"
        concept_status = "consistent_with_answer"
    elif final_eq is True and math_report.first_invalid_step is not None:
        correctness_status = "partially_correct"
        concept_status = "right_final_answer_check_intermediate_step"
    elif final_eq is False:
        correctness_status = "incorrect"
        concept_status = "needs_conceptual_and_step_review"
    else:
        correctness_status = "unclear"
        concept_status = "partial_assessment_no_llm_key"

    explanation_parts = [
        f"**Deterministic Analysis (SymPy + Structural Parser):** {math_report.summary_note}",
        f"**Error Classification:** `{err_cat.replace('_', ' ').title()}` — {err_note}",
    ]
    if final_eq is True and math_report.first_invalid_step is not None:
        explanation_parts.append(
            "Note the distinction: your **final answer** is mathematically correct, yet an intermediate equation failed verification. Check for a canceling error or typo."
        )
    if not expected_answer:
        explanation_parts.append(
            "Provide an expected answer (or link this submission to a Question Bank item) for exact SymPy equivalence grading."
        )
    if not settings.openai_api_key:
        explanation_parts.append(
            "_Development Fallback Notice:_ No external LLM API key is configured, so deeper prose feedback uses deterministic SymPy verification and heuristic classification."
        )

    rec_action = (
        "Attempt 2 similar problems from the same topic to reinforce accuracy."
        if correctness_status == "correct"
        else f"Review {detected_concept_default or principles[0]} fundamentals, re-derive step {math_report.first_invalid_step or 1}, and retry a targeted practice problem."
    )

    _log_ai_usage(db, user_id, "solution_analysis", "sympy_fallback", "sympy-rule-v1", "fallback", latency)

    return (
        {
            "provider": "sympy_fallback",
            "model_name": "sympy-rule-v1",
            "prompt_version": PROMPT_VERSION,
            "correctness_status": correctness_status,
            "mathematical_correctness": final_eq,
            "conceptual_understanding_status": concept_status,
            "confidence": conf,
            "primary_error_category": err_cat,
            "secondary_error_categories_json": secondary,
            "detected_concept_name": detected_concept_default or principles[0],
            "first_incorrect_step_number": math_report.first_invalid_step,
            "student_approach_summary": (
                f"Parsed {len(math_report.step_checks)} step(s) referencing {', '.join(principles)}."
                if math_report.step_checks
                else "Final answer submitted without step-by-step derivation."
            ),
            "principles_applied_json": principles,
            "sympy_verification_json": {
                "final_answer": math_report.final_answer_check.__dict__,
                "summary": math_report.summary_note,
                "steps_checked": len(math_report.step_checks),
            },
            "explanation_markdown": "\n\n".join(explanation_parts),
            "correct_approach_markdown": canonical_solution
            or (
                f"Target reference value: `{expected_answer}`."
                if expected_answer
                else "Link a verified question from Practice Arena to display its canonical derivation."
            ),
            "recommended_action": rec_action,
            "latency_ms": latency,
            "estimated_cost_usd": 0.0,
        },
        math_report,
    )


def generate_mentor_reply(
    db: Session,
    user_id: str,
    question_text: str,
    student_context: dict[str, Any],
) -> dict[str, Any]:
    """Generate a RAG-grounded Personal AI Mentor reply using ONLY real student database records."""
    t0 = time.monotonic()
    settings = get_settings()
    q_low = question_text.lower()

    total_attempts = student_context.get("total_attempts", 0)
    accuracy = student_context.get("overall_accuracy", 0.0)
    weak_chapters = student_context.get("weak_chapters", [])
    strong_chapters = student_context.get("strong_chapters", [])
    top_mistakes = student_context.get("top_mistakes", [])
    subject_stats = student_context.get("subject_stats", [])
    recent_tests = student_context.get("recent_tests", [])
    cited: list[dict[str, Any]] = []

    if settings.openai_api_key:
        try:
            res = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
                json={
                    "model": settings.openai_model,
                    "temperature": 0.25,
                    "messages": [
                        {"role": "system", "content": PROMPTS["mentor_rag"]},
                        {
                            "role": "user",
                            "content": f"STUDENT_RECORDS:\n{json.dumps(student_context)}\n\nQUESTION:\n{question_text}",
                        },
                    ],
                },
                timeout=25.0,
            )
            if res.status_code < 300:
                data = res.json()
                reply = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                in_tok = int(usage.get("prompt_tokens", 0))
                out_tok = int(usage.get("completion_tokens", 0))
                latency = int((time.monotonic() - t0) * 1000)
                _log_ai_usage(
                    db,
                    user_id,
                    "mentor_chat",
                    "openai",
                    settings.openai_model,
                    "success",
                    latency,
                    in_tok,
                    out_tok,
                    round((in_tok * 0.00015 + out_tok * 0.0006) / 1000.0, 6),
                )
                return {
                    "content_markdown": reply,
                    "cited_records_json": [
                        {"type": "attempts_summary", "count": total_attempts, "accuracy": accuracy}
                    ],
                    "provider": "openai",
                    "model_name": settings.openai_model,
                }
        except Exception as exc:
            logger.warning("Mentor OpenAI fallback: %s", type(exc).__name__)

    # Honest Retrieval-Augmented deterministic mentor (zero fabricated data)
    if total_attempts == 0:
        content = (
            "I checked your real learning history, and you have **0 recorded question attempts** so far.\n\n"
            "Because JEE Intelligence never fabricates performance statistics, I cannot yet diagnose chapter-specific "
            "weaknesses or mock-test trends.\n\n"
            "### Recommended First Steps\n"
            "1. Open the **Practice Arena** and solve 5–8 questions across Physics, Chemistry, and Mathematics.\n"
            "2. Submit a step-by-step derivation in **Solution Intelligence** so SymPy can inspect your intermediate steps.\n"
            "3. Ask me again — I will ground every insight in your actual attempts, mistakes, and mastery scores."
        )
        cited.append({"type": "student_history", "total_attempts": 0})
    else:
        sections: list[str] = [
            f"Based on your **{total_attempts} recorded attempt(s)** (overall accuracy: **{accuracy:.1f}%**):"
        ]
        cited.append({"type": "attempts_summary", "count": total_attempts, "accuracy": accuracy})

        if any(w in q_low for w in ("mistake", "error", "why", "repeated", "wrong", "rotational", "integration")):
            if top_mistakes:
                lines = [
                    f"- **{m['category'].replace('_', ' ').title()}**: {m['count']} recorded occurrence(s)"
                    + (f" (most frequent in *{m['top_chapter']}*)" if m.get("top_chapter") else "")
                    for m in top_mistakes[:4]
                ]
                sections.append("### Most Frequent Error Patterns\n" + "\n".join(lines))
                cited.append({"type": "mistake_dna", "items": top_mistakes[:4]})
            else:
                sections.append("You currently have **no logged mistakes** in Mistake DNA yet.")

        if any(w in q_low for w in ("revise", "today", "practise", "practice", "weak", "chapter", "next", "study")):
            if weak_chapters:
                lines = [
                    f"- **{c['chapter_name']}** ({c['subject_name']}): {c['accuracy']:.0f}% accuracy across {c['attempts']} attempt(s) — mastery score {c['mastery_score']:.1f}/100"
                    for c in weak_chapters[:4]
                ]
                sections.append("### Priority Chapters to Revise\n" + "\n".join(lines))
                cited.append({"type": "weak_chapters", "items": weak_chapters[:4]})
            if strong_chapters:
                top = strong_chapters[0]
                sections.append(
                    f"**Strongest area so far:** {top['chapter_name']} ({top['accuracy']:.0f}% accuracy across {top['attempts']} attempt(s))."
                )

        if any(w in q_low for w in ("mock", "test", "decline", "score", "trend", "improved", "progress")):
            if recent_tests:
                t_lines = [
                    f"- **{t['title']}**: {t['score']:.1f}/{t['max_score']:.1f} ({t['accuracy']:.1f}% accuracy)"
                    for t in recent_tests[:3]
                ]
                sections.append("### Recorded Mock Test Trend\n" + "\n".join(t_lines))
                cited.append({"type": "mock_tests", "items": recent_tests[:3]})
            else:
                sections.append(
                    "You have not completed a recorded Mock Test yet, so I cannot analyze a mock-test decline. Try the **Foundation Diagnostic Test (PCM)** in Practice Arena."
                )

        if len(sections) == 1:
            if subject_stats:
                s_lines = [
                    f"- **{s['subject_name']}**: {s['accuracy']:.1f}% accuracy ({s['correct']}/{s['attempts']} correct)"
                    for s in subject_stats
                ]
                sections.append("### Subject Breakdown\n" + "\n".join(s_lines))
            if weak_chapters:
                sections.append(
                    f"**Suggested next action:** Practice 3 adaptive questions in **{weak_chapters[0]['chapter_name']}** and submit your steps in Solution Intelligence."
                )

        sections.append(
            "_Development Fallback Notice:_ Generated by the deterministic RAG mentor using your live PostgreSQL/SQLite records (configure `OPENAI_API_KEY` for conversational LLM synthesis)."
        )
        content = "\n\n".join(sections)

    latency = int((time.monotonic() - t0) * 1000)
    _log_ai_usage(db, user_id, "mentor_chat", "retrieval_fallback", "deterministic-rag-v1", "fallback", latency)
    return {
        "content_markdown": content,
        "cited_records_json": cited,
        "provider": "retrieval_fallback",
        "model_name": "deterministic-rag-v1",
    }

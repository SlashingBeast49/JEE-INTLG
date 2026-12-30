from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

logger = logging.getLogger("jee_intelligence.math_verifier")

SAFE_TRANSFORMATIONS = standard_transformations + (implicit_multiplication_application, convert_xor)

_ALLOWED_SYMPY_LOCALS: dict[str, Any] = {
    "x": sp.Symbol("x"),
    "y": sp.Symbol("y"),
    "z": sp.Symbol("z"),
    "t": sp.Symbol("t"),
    "v": sp.Symbol("v"),
    "u": sp.Symbol("u"),
    "a": sp.Symbol("a"),
    "m": sp.Symbol("m"),
    "g": sp.Symbol("g"),
    "r": sp.Symbol("r"),
    "R": sp.Symbol("R"),
    "k": sp.Symbol("k"),
    "n": sp.Symbol("n"),
    "c": sp.Symbol("c"),
    "theta": sp.Symbol("theta"),
    "omega": sp.Symbol("omega"),
    "alpha": sp.Symbol("alpha"),
    "pi": sp.pi,
    "e": sp.E,
    "sqrt": sp.sqrt,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "sec": sp.sec,
    "csc": sp.csc,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "log": sp.log,
    "ln": sp.log,
    "exp": sp.exp,
    "Abs": sp.Abs,
    "abs": sp.Abs,
    "Rational": sp.Rational,
    "factorial": sp.factorial,
    "oo": sp.oo,
}

# Reject dangerous tokens before parsing
_FORBIDDEN_PATTERN = re.compile(r"(__|import|exec|eval|open|lambda|globals|locals|getattr|setattr|class|def|;)")


def normalize_math_text(raw: str) -> str:
    """Convert common LaTeX / human math notation into safe SymPy-friendly syntax."""
    s = (raw or "").strip()
    if not s:
        return ""
    s = s.replace("$", "").replace("\\left", "").replace("\\right", "")
    s = s.replace("\\times", "*").replace("×", "*").replace("·", "*").replace("\\cdot", "*")
    s = s.replace("\\div", "/").replace("÷", "/")
    s = s.replace("−", "-").replace("–", "-").replace("^", "**")
    s = s.replace("\\pi", "pi").replace("π", "pi")
    s = s.replace("\\theta", "theta").replace("\\omega", "omega").replace("\\alpha", "alpha")
    s = re.sub(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"((\1)/(\2))", s)
    s = re.sub(r"\\sqrt\s*\{([^{}]+)\}", r"sqrt(\1)", s)
    s = re.sub(r"\\(sin|cos|tan|cot|sec|csc|ln|log|exp)\b", r"\1", s)
    # Remove simple trailing unit tokens like "m/s", "J", "N", "kg", "deg" only after a number
    s = re.sub(r"\s+(m/s\^?2|m/s|km/h|N\.?m|J|N|W|Pa|Hz|eV|mol|K|rad/s|rad|deg|Ω|ohm|V|A|C|F|T|H|m|cm|kg|g|s)\s*$", "", s, flags=re.IGNORECASE)
    return s.strip()


def safe_parse_expr(raw: str) -> Optional[sp.Expr]:
    cleaned = normalize_math_text(raw)
    if not cleaned or len(cleaned) > 240:
        return None
    if _FORBIDDEN_PATTERN.search(cleaned):
        return None
    try:
        return parse_expr(cleaned, local_dict=_ALLOWED_SYMPY_LOCALS, transformations=SAFE_TRANSFORMATIONS, evaluate=True)
    except Exception:
        return None


def safe_parse_numeric(raw: str) -> Optional[float]:
    expr = safe_parse_expr(raw)
    if expr is None:
        return None
    try:
        val = complex(expr.evalf())
        if abs(val.imag) < 1e-9 and math.isfinite(val.real):
            return float(val.real)
    except Exception:
        return None
    return None


@dataclass
class VerificationResult:
    verified: bool
    is_equivalent: Optional[bool]
    method: str
    student_parsed: Optional[str] = None
    expected_parsed: Optional[str] = None
    numeric_diff: Optional[float] = None
    note: str = ""


@dataclass
class StepCheckResult:
    step_number: int
    raw_text: str
    parsed_expr: Optional[str]
    is_valid: Optional[bool]
    note: str
    error_category: Optional[str] = None
    is_first_error: bool = False


@dataclass
class SolutionMathReport:
    final_answer_check: VerificationResult
    step_checks: list[StepCheckResult] = field(default_factory=list)
    first_invalid_step: Optional[int] = None
    summary_note: str = ""


def verify_expressions(
    student_raw: str,
    expected_raw: str,
    tolerance: float = 1e-3,
) -> VerificationResult:
    """Deterministically verify if a student's answer equals the expected answer via SymPy."""
    if not (student_raw or "").strip() or not (expected_raw or "").strip():
        return VerificationResult(
            verified=False,
            is_equivalent=None,
            method="skipped",
            note="Insufficient answer text for deterministic verification.",
        )

    # Exact case-insensitive normalized string match for options like A, B, A,C
    s_clean = student_raw.strip().upper().replace(" ", "")
    e_clean = expected_raw.strip().upper().replace(" ", "")
    if re.fullmatch(r"[A-D](,[A-D])*", e_clean) and re.fullmatch(r"[A-D](,[A-D])*", s_clean):
        match = sorted(s_clean.split(",")) == sorted(e_clean.split(","))
        return VerificationResult(
            verified=True,
            is_equivalent=match,
            method="option_exact_match",
            student_parsed=s_clean,
            expected_parsed=e_clean,
            note="Option label matched exactly." if match else "Selected option does not match the verified key.",
        )

    # Strip leading "x=" or "ans=" if present
    def _rhs(val: str) -> str:
        if "=" in val and val.count("=") == 1:
            left, right = val.split("=", 1)
            if len(left.strip()) <= 6:
                return right.strip()
        return val

    s_expr = safe_parse_expr(_rhs(student_raw))
    e_expr = safe_parse_expr(_rhs(expected_raw))
    if s_expr is None or e_expr is None:
        return VerificationResult(
            verified=False,
            is_equivalent=None,
            method="parse_failed",
            student_parsed=str(s_expr) if s_expr is not None else None,
            expected_parsed=str(e_expr) if e_expr is not None else None,
            note="Could not safely parse expression into SymPy. Falling back to reasoning review.",
        )

    # Try symbolic equivalence
    try:
        diff_expr = sp.simplify(s_expr - e_expr)
        if diff_expr == 0:
            return VerificationResult(
                verified=True,
                is_equivalent=True,
                method="sympy_symbolic",
                student_parsed=str(s_expr),
                expected_parsed=str(e_expr),
                numeric_diff=0.0,
                note="Symbolically identical via SymPy simplification.",
            )
        if diff_expr.is_number:
            val_diff = abs(complex(diff_expr.evalf()))
            if val_diff <= tolerance:
                return VerificationResult(
                    verified=True,
                    is_equivalent=True,
                    method="sympy_numeric_tolerance",
                    student_parsed=str(s_expr),
                    expected_parsed=str(e_expr),
                    numeric_diff=round(float(val_diff), 6),
                    note=f"Numerically equivalent within tolerance (±{tolerance}).",
                )
            return VerificationResult(
                verified=True,
                is_equivalent=False,
                method="sympy_numeric_mismatch",
                student_parsed=str(s_expr),
                expected_parsed=str(e_expr),
                numeric_diff=round(float(val_diff), 6),
                note=f"Value differs from verified answer by {val_diff:.4g}.",
            )
        # Non-zero symbolic expression with free symbols
        return VerificationResult(
            verified=True,
            is_equivalent=False,
            method="sympy_symbolic_mismatch",
            student_parsed=str(s_expr),
            expected_parsed=str(e_expr),
            note=f"Algebraic difference simplifies to {diff_expr} (non-zero).",
        )
    except Exception as exc:
        logger.debug("SymPy simplification failed: %s", exc)
        return VerificationResult(
            verified=False,
            is_equivalent=None,
            method="sympy_error",
            student_parsed=str(s_expr),
            expected_parsed=str(e_expr),
            note="Expression parsed, but symbolic equivalence check was inconclusive.",
        )


def analyze_solution_steps(
    explanation_text: str,
    student_answer: str = "",
    expected_answer: str = "",
    tolerance: float = 1e-2,
) -> SolutionMathReport:
    """Split a student's explanation into lines and verify algebraic equalities deterministically."""
    lines = [
        ln.strip()
        for ln in re.split(r"[\n;]+", explanation_text or "")
        if ln.strip()
    ]
    step_checks: list[StepCheckResult] = []
    first_invalid: Optional[int] = None

    for idx, line in enumerate(lines, start=1):
        # Clean leading "Step 1:" / "1." markers
        stripped = re.sub(r"^(step\s*\d+\s*[:.)\-]|\d+\s*[.)\-])\s*", "", line, flags=re.IGNORECASE).strip()

        if "=" in stripped:
            parts = [p.strip() for p in stripped.split("=") if p.strip()]
            if len(parts) >= 2:
                # Check adjacent pairs if all are pure numeric or simple symbolic expressions
                lhs_expr = safe_parse_expr(parts[0])
                rhs_expr = safe_parse_expr(parts[-1])
                if lhs_expr is not None and rhs_expr is not None:
                    # Single-variable declaration like "u = 0" or "v = 10" should be marked neutral/given
                    is_assignment = len(parts[0]) <= 6 and lhs_expr.is_Symbol and rhs_expr.is_number
                    if is_assignment:
                        step_checks.append(
                            StepCheckResult(
                                step_number=idx,
                                raw_text=line,
                                parsed_expr=f"{lhs_expr} = {rhs_expr}",
                                is_valid=True,
                                note="Variable assignment or substituted value recorded.",
                            )
                        )
                        continue

                    try:
                        # Only flag definite mismatch when both sides evaluate to pure numbers or share identical symbols
                        diff = sp.simplify(lhs_expr - rhs_expr)
                        both_numeric = lhs_expr.is_number and rhs_expr.is_number
                        if diff == 0:
                            step_checks.append(
                                StepCheckResult(
                                    step_number=idx,
                                    raw_text=line,
                                    parsed_expr=f"{lhs_expr} == {rhs_expr}",
                                    is_valid=True,
                                    note="Equality verified by SymPy.",
                                )
                            )
                            continue
                        if both_numeric:
                            val_diff = abs(float(diff.evalf()))
                            if val_diff <= max(tolerance, 1e-2):
                                step_checks.append(
                                    StepCheckResult(
                                        step_number=idx,
                                        raw_text=line,
                                        parsed_expr=f"{lhs_expr} ≈ {rhs_expr}",
                                        is_valid=True,
                                        note="Numerical equality holds within rounding tolerance.",
                                    )
                                )
                                continue
                            # Check sign-flip error heuristic
                            err_cat = "calculation_error"
                            try:
                                if abs(float(lhs_expr.evalf()) + float(rhs_expr.evalf())) <= max(tolerance, 1e-2):
                                    err_cat = "calculation_error"
                            except Exception:
                                pass
                            is_first = first_invalid is None
                            if is_first:
                                first_invalid = idx
                            step_checks.append(
                                StepCheckResult(
                                    step_number=idx,
                                    raw_text=line,
                                    parsed_expr=f"{lhs_expr} != {rhs_expr}",
                                    is_valid=False,
                                    note=f"Deterministic check failed: LHS evaluates to {float(lhs_expr.evalf()):.4g}, RHS evaluates to {float(rhs_expr.evalf()):.4g}.",
                                    error_category=err_cat,
                                    is_first_error=is_first,
                                )
                            )
                            continue
                        # Symbolic equation (e.g., 2x + 3 = 7) is a constraint/equation to solve, not an error!
                        step_checks.append(
                            StepCheckResult(
                                step_number=idx,
                                raw_text=line,
                                parsed_expr=f"{lhs_expr} = {rhs_expr}",
                                is_valid=None,
                                note="Symbolic equation noted (requires problem context to validate).",
                            )
                        )
                        continue
                    except Exception:
                        pass

        step_checks.append(
            StepCheckResult(
                step_number=idx,
                raw_text=line,
                parsed_expr=None,
                is_valid=None,
                note="Prose or contextual reasoning step captured for conceptual analysis.",
            )
        )

    final_check = verify_expressions(student_answer, expected_answer, tolerance=tolerance)
    if first_invalid is not None:
        summary = f"SymPy detected a numeric discrepancy starting at step {first_invalid}."
    elif final_check.verified and final_check.is_equivalent is True:
        summary = "Final answer matches the verified reference via SymPy."
    elif final_check.verified and final_check.is_equivalent is False:
        summary = "Final answer does not match the verified reference; check intermediate steps."
    else:
        summary = "Deterministic step parsing completed; full semantic verification may require an LLM provider."

    return SolutionMathReport(
        final_answer_check=final_check,
        step_checks=step_checks,
        first_invalid_step=first_invalid,
        summary_note=summary,
    )

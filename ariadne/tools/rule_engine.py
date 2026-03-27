"""Deterministic rule engine for Ariadne.

Evaluates structured rules against a PatientState object.
Every decision is made in code — never by LLM.
"""

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)


def evaluate_rules_against_patient(
    criteria_with_rules: list[dict],
    patient_state: dict,
) -> dict[str, Any]:
    """Evaluate all criteria and rules against a patient.

    Args:
        criteria_with_rules: List of criterion dicts, each containing
            structured_rules, category, text, criterion_index.
        patient_state: The patient's structured data.

    Returns:
        dict with verdicts, overall result, and counts.
    """
    verdicts = []

    for criterion in criteria_with_rules:
        category = criterion.get("category", "INCLUSION")
        criterion_index = criterion.get("criterion_index", 0)
        criterion_text = criterion.get("text", "")
        rules = criterion.get("structured_rules", [])

        for rule_index, rule in enumerate(rules):
            verdict = _evaluate_single_rule(
                rule=rule,
                patient_state=patient_state,
                rule_index=rule_index,
                criterion_index=criterion_index,
                criterion_text=criterion_text,
                category=category,
            )
            verdicts.append(verdict)

    # Aggregate
    pass_count = sum(1 for v in verdicts if v["result"] == "PASS")
    fail_count = sum(1 for v in verdicts if v["result"] == "FAIL")
    review_count = sum(1 for v in verdicts if v["result"] == "HUMAN_REVIEW")

    # Determine overall verdict
    # Check if any EXCLUSION criteria failed (patient matches exclusion)
    exclusion_failures = [
        v for v in verdicts
        if v["result"] == "FAIL" and v.get("category") == "EXCLUSION"
    ]

    if exclusion_failures:
        overall = "LIKELY_INELIGIBLE"
    elif fail_count > 0:
        # Inclusion criteria failed
        overall = "LIKELY_INELIGIBLE"
    elif review_count > 0:
        overall = "NEEDS_REVIEW"
    else:
        overall = "LIKELY_ELIGIBLE"

    return {
        "verdicts": verdicts,
        "overall": overall,
        "pass_count": pass_count,
        "fail_count": fail_count,
        "review_count": review_count,
        "total_rules": len(verdicts),
    }


def _evaluate_single_rule(
    rule: dict,
    patient_state: dict,
    rule_index: int,
    criterion_index: int,
    criterion_text: str,
    category: str,
) -> dict:
    """Evaluate one rule against the patient state.

    Returns a verdict dict with result, evidence, and explanation.
    """
    field_path = rule.get("field", "")
    operator = rule.get("operator", "exists")
    value = rule.get("value")
    negated = rule.get("negated", False)

    # Resolve the field value from patient state
    actual_value = _resolve_field(patient_state, field_path)

    if actual_value is None and operator not in ("exists", "not_exists"):
        return {
            "rule_index": rule_index,
            "criterion_index": criterion_index,
            "category": category,
            "criterion_text": criterion_text,
            "result": "HUMAN_REVIEW",
            "evidence": [],
            "explanation": f"Field '{field_path}' not available in patient data. Cannot evaluate rule.",
            "rule": rule,
        }

    # Apply operator
    try:
        passed = _apply_operator(actual_value, operator, value)
        if negated:
            passed = not passed
    except Exception as exc:
        return {
            "rule_index": rule_index,
            "criterion_index": criterion_index,
            "category": category,
            "criterion_text": criterion_text,
            "result": "HUMAN_REVIEW",
            "evidence": [{"field": field_path, "value": str(actual_value), "rule": str(rule)}],
            "explanation": f"Could not evaluate rule: {exc}",
            "rule": rule,
        }

    result = "PASS" if passed else "FAIL"
    evidence = [{"field": field_path, "value": actual_value, "rule": _rule_to_string(rule)}]

    # Log individual rule result
    logger.info("rule_eval_%s field=%s op=%s value=%s actual=%s",
                result, field_path, operator, value, actual_value)

    return {
        "rule_index": rule_index,
        "criterion_index": criterion_index,
        "category": category,
        "criterion_text": criterion_text,
        "result": result,
        "evidence": evidence,
        "explanation": _build_explanation(field_path, operator, value, actual_value, passed, negated),
        "rule": rule,
    }


def _resolve_field(patient_state: dict, field_path: str) -> Any:
    """Resolve a field path against the patient state.

    Supports:
    - Simple fields: "age", "sex", "ecog_score"
    - Array search: "conditions[?].code" (returns list of all condition codes)
    - Nested: "observations[?].value" (returns list of all observation values)
    """
    if not field_path:
        return None

    # Handle array search pattern: field[?].subfield
    if "[?]." in field_path:
        parts = field_path.split("[?].")
        array_field = parts[0]
        sub_field = parts[1] if len(parts) > 1 else None

        array_value = patient_state.get(array_field, [])
        if not isinstance(array_value, list):
            return None

        if sub_field:
            results = []
            for item in array_value:
                val = _resolve_field(item, sub_field)
                if val is not None:
                    results.append(val)
            return results if results else None
        return array_value

    # Simple field access
    return patient_state.get(field_path)


def _apply_operator(actual: Any, operator: str, expected: Any) -> bool:
    """Apply a comparison operator."""

    if operator == "exists":
        return actual is not None

    if operator == "not_exists":
        return actual is None

    if operator == "eq":
        return _normalize(actual) == _normalize(expected)

    if operator == "neq":
        return _normalize(actual) != _normalize(expected)

    if operator == "gte":
        return _to_number(actual) >= _to_number(expected)

    if operator == "lte":
        return _to_number(actual) <= _to_number(expected)

    if operator == "gt":
        return _to_number(actual) > _to_number(expected)

    if operator == "lt":
        return _to_number(actual) < _to_number(expected)

    if operator == "in":
        if isinstance(actual, list):
            # Check if any element of actual is in expected
            expected_list = expected if isinstance(expected, list) else [expected]
            return any(_normalize(a) in [_normalize(e) for e in expected_list] for a in actual)
        expected_list = expected if isinstance(expected, list) else [expected]
        return _normalize(actual) in [_normalize(e) for e in expected_list]

    if operator == "not_in":
        if isinstance(actual, list):
            expected_list = expected if isinstance(expected, list) else [expected]
            return all(_normalize(a) not in [_normalize(e) for e in expected_list] for a in actual)
        expected_list = expected if isinstance(expected, list) else [expected]
        return _normalize(actual) not in [_normalize(e) for e in expected_list]

    raise ValueError(f"Unknown operator: {operator}")


def _normalize(value: Any) -> Any:
    """Normalize a value for comparison (lowercase strings, pass through numbers)."""
    if isinstance(value, str):
        return value.lower().strip()
    return value


def _to_number(value: Any) -> float:
    """Convert a value to a number for numeric comparisons."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        # Handle age strings like "62 Years"
        match = re.search(r'(\d+(?:\.\d+)?)', value)
        if match:
            return float(match.group(1))
    raise ValueError(f"Cannot convert {value!r} to number")


def _rule_to_string(rule: dict) -> str:
    """Convert a rule dict to a human-readable string."""
    neg = "NOT " if rule.get("negated") else ""
    return f"{neg}{rule.get('field', '?')} {rule.get('operator', '?')} {rule.get('value', '?')}"


def _build_explanation(field: str, operator: str, expected: Any, actual: Any,
                       passed: bool, negated: bool) -> str:
    """Build a plain-English explanation of the rule evaluation."""
    neg_text = " (negated)" if negated else ""
    result_text = "PASS" if passed else "FAIL"

    if operator == "exists":
        return f"Field '{field}' {'exists' if actual is not None else 'does not exist'} → {result_text}{neg_text}"
    if operator == "not_exists":
        return f"Field '{field}' {'does not exist' if actual is None else 'exists'} → {result_text}{neg_text}"

    return f"{field} {operator} {expected}: actual={actual} → {result_text}{neg_text}"


# ---------------------------------------------------------------------------
# Standalone criteria parsing (used by eligibility tool)
# ---------------------------------------------------------------------------

def parse_rules_from_criteria(criteria_text: str) -> list[dict]:
    """Parse criteria text into structured rules. This is a synchronous
    fallback — the main path uses the LLM via the eligibility tool.
    
    This function handles simple patterns without LLM:
    - Age >= X
    - ECOG 0-2
    - Male/Female only
    """
    rules = []
    lines = criteria_text.strip().split("\n")

    for i, line in enumerate(lines):
        line = line.strip().lstrip("-•*").strip()
        if not line:
            continue

        # Age >= X
        age_match = re.search(r'[Aa]ge\s*(?:must be\s*)?(?:>=|≥|greater than or equal to|at least)\s*(\d+)', line)
        if age_match:
            rules.append({
                "criterion_index": i,
                "category": "INCLUSION",
                "text": line,
                "structured_rules": [{"field": "age", "operator": "gte", "value": int(age_match.group(1)), "negated": False}]
            })
            continue

        # Age <= X
        age_max_match = re.search(r'[Aa]ge\s*(?:must be\s*)?(?:<=|≤|less than or equal to|no more than|up to)\s*(\d+)', line)
        if age_max_match:
            rules.append({
                "criterion_index": i,
                "category": "INCLUSION",
                "text": line,
                "structured_rules": [{"field": "age", "operator": "lte", "value": int(age_max_match.group(1)), "negated": False}]
            })
            continue

        # ECOG 0-2 or ECOG <= 2
        ecog_match = re.search(r'ECOG\s+(?:performance\s+status\s+)?(?:of\s+)?(\d+)(?:\s*[-–to]+\s*(\d+))?', line, re.IGNORECASE)
        if ecog_match:
            low = int(ecog_match.group(1))
            high = int(ecog_match.group(2)) if ecog_match.group(2) else low
            rules.append({
                "criterion_index": i,
                "category": "INCLUSION",
                "text": line,
                "structured_rules": [{"field": "ecog_score", "operator": "in", "value": list(range(low, high + 1)), "negated": False}]
            })
            continue

    return rules

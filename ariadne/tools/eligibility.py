"""Tool: evaluate_eligibility

Evaluates a patient against a trial's eligibility criteria.

Pipeline:
1. LLM converts free-text criteria → structured Rule[] (one-time per trial, cached)
2. Deterministic rule engine evaluates each Rule against PatientState
3. Returns verdicts with evidence
"""

import json
import logging
from typing import Any

from google.adk.tools import ToolContext
from google import genai

from ariadne.tools.rule_engine import evaluate_rules_against_patient, parse_rules_from_criteria

logger = logging.getLogger(__name__)

CRITERIA_PARSING_PROMPT = """You are a clinical trial eligibility criteria parser.

Given free-text inclusion and exclusion criteria for a clinical trial,
convert each criterion line into one or more structured Rule objects.

Each Rule must have:
- field: a path into PatientState (e.g. "age", "conditions[?].code",
  "observations[?].code", "medications[?].code", "ecog_score",
  "prior_therapies")
- operator: one of gte, lte, gt, lt, eq, neq, in, not_in, exists, not_exists
- value: the comparison value (number, string, or array)
- negated: true if the criterion says "no", "without", "absence of", etc.

RULES:
- Be conservative. If a criterion cannot be cleanly mapped to a
  PatientState field, set operator to "exists" with a comment.
- Do NOT hallucinate fields that don't exist in PatientState.
- age maps to PatientState.age (integer).
- Diagnosis references map to conditions[?].code or conditions[?].display.
- Lab values map to observations[?].code (LOINC) and observations[?].value.
- Medication references map to medications[?].code or medications[?].display.
- Prior therapy references map to prior_therapies.
- ECOG references map to ecog_score.
- Use "in" for lists (e.g. "ECOG 0 or 1" -> field="ecog_score", operator="in", value=[0,1]).
- Use "not_in" for exclusions (e.g. "no prior immunotherapy" -> field="prior_therapies", operator="not_in", value=["immunotherapy"], negated=false... actually use negated=true with operator="in").
- For "no prior X" use field="prior_therapies", operator="exists", negated=true
  OR field="prior_therapies", operator="in", value=["X"], negated=true.
- Minimum age requirements: field="age", operator="gte", value=<number>
- Maximum age requirements: field="age", operator="lte", value=<number>
- Sex requirements: field="sex", operator="eq", value="<male|female>"

Return a JSON array of objects, each with:
{
  "criterion_index": <int>,
  "category": "INCLUSION" or "EXCLUSION",
  "text": "<original text>",
  "structured_rules": [
    {
      "field": "<path>",
      "operator": "<op>",
      "value": <value or null>,
      "negated": <bool>
    }
  ]
}

Return ONLY the JSON array. No explanation, no markdown fences.

Criteria text:
"""


async def evaluate_eligibility(
    trial_criteria_text: str,
    patient_state_json: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Evaluate a patient against a trial's eligibility criteria.

    Args:
        trial_criteria_text: Free-text eligibility criteria from ClinicalTrials.gov.
        patient_state_json: JSON string of the patient's PatientState.
        tool_context: ADK tool context.

    Returns:
        dict with status, evaluation results (verdicts, overall verdict, evidence).
    """
    logger.info("tool_evaluate_eligibility")

    try:
        # Step 1: Parse criteria into structured rules using LLM
        criteria_with_rules = await _parse_criteria_to_rules(trial_criteria_text)

        if not criteria_with_rules:
            return {
                "status": "error",
                "error": {
                    "code": "CRITERIA_PARSING_FAILED",
                    "message": "Could not parse eligibility criteria into structured rules.",
                },
            }

        # Step 2: Parse patient state
        patient_state = json.loads(patient_state_json)

        # Step 3: Evaluate rules deterministically
        result = evaluate_rules_against_patient(criteria_with_rules, patient_state)

        logger.info(
            "tool_evaluate_eligibility overall=%s pass=%d fail=%d review=%d",
            result["overall"],
            result["pass_count"],
            result["fail_count"],
            result["review_count"],
        )

        return {
            "status": "success",
            **result,
        }

    except json.JSONDecodeError:
        return {
            "status": "error",
            "error": {
                "code": "INVALID_PATIENT_STATE",
                "message": "patient_state_json is not valid JSON.",
            },
        }
    except Exception as exc:
        logger.error("evaluate_eligibility failed: %s", exc)
        return {
            "status": "error",
            "error": {
                "code": "RULE_EVALUATION_ERROR",
                "message": str(exc),
            },
        }


# Cache for parsed criteria (trial_nct_id -> parsed rules)
_criteria_cache: dict[str, list] = {}


async def _parse_criteria_to_rules(criteria_text: str) -> list[dict]:
    """Use Gemini to convert free-text criteria into structured rules."""

    # Check cache
    cache_key = criteria_text[:200]  # simple cache key
    if cache_key in _criteria_cache:
        logger.info("criteria_cache_hit")
        return _criteria_cache[cache_key]

    client = genai.Client()

    prompt = CRITERIA_PARSING_PROMPT + criteria_text

    try:
        response = client.models.generate_content(
            model="gemini-3-flash-preview",
            contents=prompt,
            config={"temperature": 0.0},
        )

        text = response.text.strip()

        # Clean up markdown fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text[:-3]
        if text.startswith("json"):
            text = text[4:]

        text = text.strip()
        parsed = json.loads(text)

        if isinstance(parsed, list):
            _criteria_cache[cache_key] = parsed
            return parsed

        logger.warning("criteria_parser returned non-list: %s", type(parsed))
        return []

    except json.JSONDecodeError as exc:
        logger.error("criteria_parser JSON decode failed: %s", exc)
        return []
    except Exception as exc:
        logger.error("criteria_parser failed: %s", exc)
        return []

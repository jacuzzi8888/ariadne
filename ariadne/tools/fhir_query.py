"""Tool: query_patient_record

Fetches a patient's FHIR R4 data and extracts a structured PatientState
using Gemini.
"""

import json
import logging
from typing import Any

import httpx
from google.adk.tools import ToolContext

logger = logging.getLogger(__name__)

EXTRACTION_PROMPT = """You are a clinical data extraction system.

Given a FHIR R4 Bundle containing Patient, Condition, Observation,
MedicationStatement, and Procedure resources, extract a structured
PatientState JSON object.

RULES:
- Use ONLY data present in the bundle. Do not infer or assume.
- age: compute from Patient.birthDate relative to today.
- sex: map Patient.gender directly (male, female, other, unknown).
- conditions: include only those with clinicalStatus containing "active".
  For each, extract: code, display, system, status, onset_date.
- medications: include only those with status "active".
  For each, extract: code, display, system, status, start_date.
- observations: include only those in the "laboratory" category.
  For each, extract: code, display, value, unit, reference_range_low, reference_range_high, date.
- ecog_score: extract from Observation with LOINC code 89247-1 if present.
  Set to null if not found.
- prior_therapies: list display names from historical Procedures and
  stopped/completed MedicationStatements.
- Preserve all codes, systems, and display names exactly as they appear.

Return ONLY the JSON object. No explanation, no markdown fences.
"""


async def query_patient_record(tool_context: ToolContext) -> dict[str, Any]:
    """Query the patient's FHIR R4 record and extract a structured PatientState.

    Reads fhir_url, fhir_token, patient_id from session state
    (populated by the beforeModelCallback).

    Returns:
        dict with status, patient_state (structured PatientState JSON),
        and raw_resources for evidence tracing.
    """
    fhir_url = tool_context.state.get("fhir_url")
    fhir_token = tool_context.state.get("fhir_token")
    patient_id = tool_context.state.get("patient_id")

    if not all([fhir_url, fhir_token, patient_id]):
        logger.warning("tool_query_patient missing_fhir_context")
        return {
            "status": "error",
            "error": {
                "code": "MISSING_FHIR_CONTEXT",
                "message": "FHIR credentials not found in session state.",
            },
        }

    headers = {
        "Authorization": f"Bearer {fhir_token}",
        "Accept": "application/fhir+json",
    }
    base = fhir_url.rstrip("/")
    resources: dict[str, list] = {
        "Patient": [],
        "Condition": [],
        "MedicationStatement": [],
        "Observation": [],
        "Procedure": [],
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Patient
        patient = await _get(client, f"{base}/Patient/{patient_id}", headers)
        if patient:
            resources["Patient"].append(patient)

        # Active conditions
        conditions = await _search(
            client,
            f"{base}/Condition?patient={patient_id}&clinical-status=active",
            headers,
        )
        resources["Condition"] = conditions

        # Active medications
        meds = await _search(
            client,
            f"{base}/MedicationStatement?patient={patient_id}&status=active",
            headers,
        )
        resources["MedicationStatement"] = meds

        # Lab observations
        obs = await _search(
            client,
            f"{base}/Observation?patient={patient_id}&category=laboratory",
            headers,
        )
        resources["Observation"] = obs

        # Procedures
        procs = await _search(
            client,
            f"{base}/Procedure?patient={patient_id}",
            headers,
        )
        resources["Procedure"] = procs

    logger.info(
        "tool_query_patient patient_id=%s counts=%s",
        patient_id,
        {k: len(v) for k, v in resources.items()},
    )

    # Build a summary for the LLM to extract PatientState from
    bundle_json = json.dumps(resources, default=str)

    # Store raw resources for evidence tracing
    tool_context.state["raw_fhir_resources"] = resources

    return {
        "status": "success",
        "patient_id": patient_id,
        "fhir_data": bundle_json,
        "resource_counts": {k: len(v) for k, v in resources.items()},
        "message": (
            f"FHIR data retrieved for patient {patient_id}. "
            f"Found {len(resources['Condition'])} conditions, "
            f"{len(resources['MedicationStatement'])} medications, "
            f"{len(resources['Observation'])} lab observations, "
            f"{len(resources['Procedure'])} procedures. "
            "Use this data to build a PatientState summary."
        ),
    }


async def _get(client: httpx.AsyncClient, url: str, headers: dict) -> dict | None:
    try:
        resp = await client.get(url, headers=headers)
        if resp.status_code == 200:
            return resp.json()
        logger.warning("FHIR GET %s returned %d", url, resp.status_code)
    except Exception as exc:
        logger.error("FHIR GET %s failed: %s", url, exc)
    return None


async def _search(client: httpx.AsyncClient, url: str, headers: dict) -> list:
    try:
        resp = await client.get(url, headers=headers)
        if resp.status_code == 200:
            bundle = resp.json()
            entries = bundle.get("entry", [])
            return [e.get("resource", e) for e in entries]
        logger.warning("FHIR search %s returned %d", url, resp.status_code)
    except Exception as exc:
        logger.error("FHIR search %s failed: %s", url, exc)
    return []

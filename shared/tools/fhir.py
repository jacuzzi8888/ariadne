"""FHIR R4 query tools for Ariadne agents.

These tools read FHIR credentials from session state (populated by
extract_fhir_context) and call the FHIR R4 API to fetch patient data.
"""

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# FHIR resource types to fetch
FHIR_RESOURCES = ["Patient", "Condition", "MedicationStatement", "Observation", "Procedure"]


async def fetch_patient_bundle(tool_context) -> dict[str, Any]:
    """Fetch the patient's FHIR R4 data from the configured server.

    Reads fhir_url, fhir_token, patient_id from session state.
    Returns a dict with the FHIR Bundle and individual resource lists.
    """
    fhir_url = tool_context.state.get("fhir_url")
    fhir_token = tool_context.state.get("fhir_token")
    patient_id = tool_context.state.get("patient_id")

    if not all([fhir_url, fhir_token, patient_id]):
        return {
            "status": "error",
            "error": {
                "code": "MISSING_FHIR_CONTEXT",
                "message": "FHIR credentials not found in session state. "
                           "Ensure the A2A message includes FHIR metadata.",
            },
        }

    headers = {"Authorization": f"Bearer {fhir_token}", "Accept": "application/fhir+json"}
    base = fhir_url.rstrip("/")

    bundle: dict[str, Any] = {"resourceType": "Bundle", "entry": []}
    resources: dict[str, list] = {r: [] for r in FHIR_RESOURCES}

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Fetch Patient
        patient_data = await _fetch_resource(client, base, "Patient", patient_id, headers)
        if patient_data:
            resources["Patient"].append(patient_data)
            bundle["entry"].append({"resource": patient_data})

        # Fetch related resources by patient reference
        for resource_type in ["Condition", "MedicationStatement", "Observation", "Procedure"]:
            url = f"{base}/{resource_type}?patient={patient_id}"
            if resource_type == "Condition":
                url += "&clinical-status=active"
            elif resource_type == "Observation":
                url += "&category=laboratory"

            data = await _search_resources(client, url, headers)
            resources[resource_type] = data
            for r in data:
                bundle["entry"].append({"resource": r})

    logger.info(
        "tool_query_patient patient_id=%s resources=%s",
        patient_id,
        {k: len(v) for k, v in resources.items()},
    )

    return {
        "status": "success",
        "patient_id": patient_id,
        "resources": resources,
        "bundle": bundle,
    }


async def _fetch_resource(client: httpx.AsyncClient, base: str, resource_type: str,
                          resource_id: str, headers: dict) -> dict | None:
    """Fetch a single FHIR resource by type and ID."""
    url = f"{base}/{resource_type}/{resource_id}"
    try:
        resp = await client.get(url, headers=headers)
        if resp.status_code == 200:
            return resp.json()
        logger.warning("FHIR %s/%s returned %d", resource_type, resource_id, resp.status_code)
    except Exception as exc:
        logger.error("FHIR fetch failed for %s/%s: %s", resource_type, resource_id, exc)
    return None


async def _search_resources(client: httpx.AsyncClient, url: str, headers: dict) -> list:
    """Search for FHIR resources and return the entries."""
    try:
        resp = await client.get(url, headers=headers)
        if resp.status_code == 200:
            bundle = resp.json()
            entries = bundle.get("entry", [])
            return [e.get("resource", e) for e in entries]
        logger.warning("FHIR search %s returned %d", url, resp.status_code)
    except Exception as exc:
        logger.error("FHIR search failed for %s: %s", url, exc)
    return []

"""Tool: match_clinical_trials

Searches ClinicalTrials.gov API v2 for recruiting trials matching
the patient's conditions.
"""

import logging
from typing import Any

import httpx
from google.adk.tools import ToolContext

logger = logging.getLogger(__name__)

# Fields to request from ClinicalTrials.gov API v2
CT_FIELDS = (
    "NCTId,BriefTitle,OfficialTitle,OverallStatus,Phase,"
    "Condition,InterventionName,LeadSponsorName,"
    "EligibilityCriteria,MinimumAge,MaximumAge,Sex"
)


async def match_clinical_trials(
    patient_summary: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Search ClinicalTrials.gov for recruiting trials matching the patient.

    Args:
        patient_summary: A natural-language summary of the patient's key
            clinical features (e.g. "62-year-old female with non-small cell
            lung cancer, ECOG 1").

    Returns:
        dict with status and a list of candidate trials including
        eligibility criteria text.
    """
    # Extract condition names from the patient summary for search
    # Simple approach: use the summary as-is for a broad search
    search_query = _extract_search_terms(patient_summary)

    logger.info("tool_match_trials query=%s", search_query)

    url = "https://clinicaltrials.gov/api/v2/studies"
    params = {
        "query.cond": search_query,
        "filter.overallStatus": "RECRUITING",
        "pageSize": 10,
        "fields": CT_FIELDS,
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, params=params)

        if resp.status_code != 200:
            logger.warning("ClinicalTrials.gov returned %d", resp.status_code)
            return {
                "status": "error",
                "error": {
                    "code": "CLINICALTRIALS_API_ERROR",
                    "message": f"API returned status {resp.status_code}",
                },
            }

        data = resp.json()
        studies = data.get("studies", [])

        trials = []
        for study in studies:
            trial = _parse_study(study)
            if trial:
                trials.append(trial)

        logger.info("tool_match_trials found=%d trials", len(trials))

        # Store trials for later use
        tool_context.state["candidate_trials"] = trials

        return {
            "status": "success",
            "query": search_query,
            "trial_count": len(trials),
            "trials": trials,
            "message": f"Found {len(trials)} recruiting trials matching '{search_query}'.",
        }

    except Exception as exc:
        logger.error("ClinicalTrials.gov search failed: %s", exc)
        return {
            "status": "error",
            "error": {
                "code": "CLINICALTRIALS_API_ERROR",
                "message": str(exc),
            },
        }


def _extract_search_terms(patient_summary: str) -> str:
    """Extract condition-focused search terms from patient summary.

    Simple heuristic: take the summary and use it as the search query.
    ClinicalTrials.gov's search is flexible enough to handle natural language.
    """
    # Remove age/sex details that don't help with condition search
    # Keep it simple for now — the API handles broad queries well
    return patient_summary


def _parse_study(study: dict) -> dict | None:
    """Parse a ClinicalTrials.gov study into our Trial format."""
    try:
        protocol = study.get("protocolSection", {})
        id_mod = protocol.get("identificationModule", {})
        status_mod = protocol.get("statusModule", {})
        design_mod = protocol.get("designModule", {})
        cond_mod = protocol.get("conditionsModule", {})
        int_mod = protocol.get("armsInterventionsModule", {})
        elig_mod = protocol.get("eligibilityModule", {})
        sponsor_mod = protocol.get("sponsorCollaboratorsModule", {})

        nct_id = id_mod.get("nctId", "")
        title = id_mod.get("briefTitle", id_mod.get("officialTitle", ""))
        status = status_mod.get("overallStatus", "UNKNOWN")

        # Phase
        phases = design_mod.get("phases", [])
        phase = phases[0] if phases else "NA"

        # Conditions
        conditions = cond_mod.get("conditions", [])

        # Interventions
        interventions_list = int_mod.get("interventions", [])
        interventions = [i.get("name", "") for i in interventions_list]

        # Sponsor
        lead = sponsor_mod.get("leadSponsor", {})
        sponsor = lead.get("name", "")

        # Eligibility criteria (free-text)
        criteria_text = elig_mod.get("eligibilityCriteria", "")
        min_age = elig_mod.get("minimumAge", "")
        max_age = elig_mod.get("maximumAge", "")
        sex = elig_mod.get("sex", "ALL")

        # Split criteria into inclusion/exclusion
        inclusion_text, exclusion_text = _split_criteria(criteria_text)

        return {
            "nct_id": nct_id,
            "title": title,
            "status": status,
            "phase": phase,
            "conditions": conditions,
            "interventions": interventions,
            "sponsor": sponsor,
            "url": f"https://clinicaltrials.gov/study/{nct_id}",
            "inclusion_text": inclusion_text,
            "exclusion_text": exclusion_text,
            "raw_criteria_text": criteria_text,
            "min_age": min_age,
            "max_age": max_age,
            "sex": sex,
        }
    except Exception as exc:
        logger.warning("Failed to parse study: %s", exc)
        return None


def _split_criteria(criteria_text: str) -> tuple[str, str]:
    """Split eligibility criteria into inclusion and exclusion sections."""
    text = criteria_text.strip()

    # Common markers for exclusion section
    exclusion_markers = [
        "\nExclusion Criteria:",
        "\nEXCLUSION CRITERIA:",
        "\nExclusion criteria:",
        "\nExclusion:",
    ]

    inclusion_text = text
    exclusion_text = ""

    for marker in exclusion_markers:
        if marker in text:
            parts = text.split(marker, 1)
            inclusion_text = parts[0].strip()
            exclusion_text = parts[1].strip() if len(parts) > 1 else ""
            break

    # Clean up inclusion header if present
    for header in ["Inclusion Criteria:", "INCLUSION CRITERIA:", "Inclusion criteria:", "Inclusion:"]:
        inclusion_text = inclusion_text.replace(header, "").strip()

    return inclusion_text, exclusion_text

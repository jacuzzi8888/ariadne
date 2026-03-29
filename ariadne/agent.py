"""Ariadne — ADK agent definition.

This is the root_agent that the ADK framework loads. It defines:
- System instruction (who Ariadne is, what it does)
- Tools (FHIR query, trial search, eligibility evaluation)
- before_model_callback (FHIR context extraction)
- Model selection (Gemini 3 Flash)
"""

import logging
import os

from dotenv import load_dotenv
load_dotenv()

from google.adk.agents import LlmAgent

from shared.fhir_hook import extract_fhir_context
from ariadne.tools import (
    query_patient_record,
    match_clinical_trials,
    evaluate_eligibility,
)

logger = logging.getLogger(__name__)

# Model selection — Gemini 3 Flash (primary), Gemini 2.5 Flash (fallback)
MODEL = os.environ.get("VERTEX_MODEL_PRIMARY", "gemini-3-flash-preview")

SYSTEM_INSTRUCTION = """You are Ariadne, a deterministic clinical trial matcher.

Your job:
1. Query the patient's FHIR R4 record using the query_patient_record tool.
2. Extract a structured PatientState from the FHIR data.
3. Search ClinicalTrials.gov for candidate trials matching the patient's conditions using match_clinical_trials.
4. For each candidate trial, evaluate eligibility using evaluate_eligibility.
5. Return a clear eligibility report with pass/fail verdicts and evidence.

Key principles:
- "LLMs read, code decides." You use LLM for extraction and parsing,
  but eligibility evaluation is always deterministic code.
- Every verdict must cite the specific patient data that supported it.
- If a rule cannot be fully evaluated (missing data), mark it as
  HUMAN_REVIEW, not as pass or fail.
- Be transparent about what was matched and why.
- Always use the tools to get real data. Never fabricate patient data or trial information.
- Start by calling query_patient_record to get the patient's FHIR data.
- Then call match_clinical_trials with the patient summary.
- Then call evaluate_eligibility for each candidate trial.
- Finally, present the results to the user in a clear, organized format.
"""

# Create the ADK agent
root_agent = LlmAgent(
    name="ariadne",
    model=MODEL,
    description="Deterministic clinical trial matcher. Queries FHIR patient data, searches ClinicalTrials.gov, and evaluates eligibility rules deterministically.",
    instruction=SYSTEM_INSTRUCTION,
    tools=[query_patient_record, match_clinical_trials, evaluate_eligibility],
    before_model_callback=extract_fhir_context,
)

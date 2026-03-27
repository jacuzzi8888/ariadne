"""before_model_callback: extracts FHIR context from A2A metadata into session state.

FHIR credentials travel in the A2A message metadata, keyed by an extension URI.
This hook intercepts them before the LLM is called and stores them in session
state, where tools can read them at call time.  FHIR tokens never appear in
the LLM prompt or conversation history.
"""

import hashlib
import json
import logging

logger = logging.getLogger(__name__)

# The metadata key under which Prompt Opinion sends FHIR credentials.
# This should match the fhirExtensionUri in your Agent Card.
FHIR_EXTENSION_URI = "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context"


def extract_fhir_context(callback_context, llm_request):
    """ADK before_model_callback — runs before every LLM call.

    Reads FHIR credentials from the incoming message metadata and stores
    them in session state so that tools can access them via
    ``tool_context.state[...]``.
    """
    # Pull metadata from the latest user message
    metadata = _get_metadata(llm_request)

    if not metadata:
        logger.info("hook_called_no_metadata")
        return None  # no metadata — nothing to extract

    fhir_block = metadata.get(FHIR_EXTENSION_URI)

    if not fhir_block:
        logger.info("hook_called_fhir_not_found")
        return None  # metadata present but no FHIR key

    if not isinstance(fhir_block, dict):
        logger.warning("hook_called_fhir_malformed")
        return None

    fhir_url = fhir_block.get("fhirUrl")
    fhir_token = fhir_block.get("fhirToken")
    patient_id = fhir_block.get("patientId")

    if fhir_url:
        logger.info("FHIR_URL_FOUND")
        callback_context.state["fhir_url"] = fhir_url

    if fhir_token:
        fingerprint = hashlib.sha256(fhir_token.encode()).hexdigest()[:12]
        logger.info("FHIR_TOKEN_FOUND fingerprint=len=%d sha256=%s", len(fhir_token), fingerprint)
        callback_context.state["fhir_token"] = fhir_token

    if patient_id:
        logger.info("FHIR_PATIENT_FOUND")
        callback_context.state["patient_id"] = patient_id

    if fhir_url and fhir_token and patient_id:
        logger.info("hook_called_fhir_found")

    return None  # don't modify the LLM request


def _get_metadata(llm_request) -> dict | None:
    """Extract metadata dict from the ADK LLM request object.

    ADK wraps the A2A message; the metadata is nested inside the
    conversation contents.  We look for it in the most recent user
    turn.
    """
    try:
        # ADK stores the original A2A message parts in contents
        contents = getattr(llm_request, "contents", None)
        if not contents:
            return None

        # Walk backwards to find the most recent user message with metadata
        for content in reversed(contents):
            role = getattr(content, "role", None)
            if role != "user":
                continue

            parts = getattr(content, "parts", None)
            if not parts:
                continue

            for part in parts:
                # In ADK, metadata may be stored as a text part with a special prefix
                # or directly on the content object
                metadata = getattr(part, "metadata", None)
                if metadata and isinstance(metadata, dict):
                    return metadata

            # Also check content-level metadata
            metadata = getattr(content, "metadata", None)
            if metadata and isinstance(metadata, dict):
                return metadata

    except Exception as exc:
        logger.debug("Error extracting metadata: %s", exc)

    return None

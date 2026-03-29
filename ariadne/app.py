"""Ariadne — A2A ASGI app.

Entry point for the ADK A2A server.  Import this module's `a2a_app`
and serve it with uvicorn:

    uvicorn ariadne.app:a2a_app --host 0.0.0.0 --port 8001
"""

import json
import os
import logging
import uuid

from dotenv import load_dotenv
load_dotenv()

import google.genai.errors as genai_errors
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from google.adk.runners import InMemoryRunner
from google.genai import types as genai_types

from shared.middleware import ApiKeyMiddleware
from ariadne.agent import root_agent

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Agent Card
# ---------------------------------------------------------------------------
AGENT_CARD = {
    "name": "Ariadne",
    "description": (
        "Deterministic clinical trial matcher. Queries a patient's FHIR R4 record, "
        "searches ClinicalTrials.gov for candidate trials, converts free-text "
        "eligibility criteria into structured rules via LLM, and evaluates every "
        "rule in code — never by LLM."
    ),
    "url": os.environ.get("ARIADNE_AGENT_URL", "http://localhost:8001"),
    "version": "1.0.0",
    "protocolVersion": "1.0.0",
    "defaultInputModes": ["text"],
    "defaultOutputModes": ["text"],
    "preferredTransport": "http",
    "capabilities": {
        "streaming": False,
        "pushNotifications": False,
    },
    "skills": [
        {
            "id": "trial-matching",
            "name": "Clinical Trial Matching",
            "description": (
                "Match a patient to eligible clinical trials using FHIR R4 data "
                "and deterministic rule evaluation."
            ),
            "tags": ["healthcare", "fhir", "clinical-trials", "eligibility"],
            "examples": [
                "What clinical trials is this patient eligible for?",
                "Find matching trials for this patient.",
                "Evaluate trial eligibility for the current patient.",
            ],
        }
    ],
    "securitySchemes": {
        "apiKey": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
        }
    },
    "security": [{"apiKey": []}],
    "fhirExtensionUri": "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context",
}

FHIR_EXTENSION_URI = AGENT_CARD["fhirExtensionUri"]

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
a2a_app = FastAPI(title="Ariadne")

# CORS
a2a_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API key middleware
a2a_app.add_middleware(ApiKeyMiddleware)

# ADK runner (in-memory sessions)
_runner = InMemoryRunner(agent=root_agent, app_name="ariadne")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@a2a_app.get("/.well-known/agent-card.json")
async def agent_card():
    """Serve the Agent Card for A2A discovery."""
    live_url = os.environ.get("ARIADNE_AGENT_URL")
    if live_url:
        AGENT_CARD["url"] = live_url
    return JSONResponse(AGENT_CARD)


@a2a_app.get("/health")
async def health():
    return {"status": "ok"}


@a2a_app.post("/")
async def a2a_endpoint(request: Request):
    """Handle A2A JSON-RPC requests (message/send)."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
            status_code=400,
        )

    request_id = body.get("id", str(uuid.uuid4()))
    method = body.get("method", "")
    params = body.get("params", {})

    if method != "message/send":
        return JSONResponse(
            {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": f"Method not found: {method}"}},
            status_code=400,
        )

    # Extract message parts
    message = params.get("message", {})
    user_text = _extract_text(message)
    metadata = message.get("metadata", {})

    # Extract FHIR context from metadata
    fhir_context = metadata.get(FHIR_EXTENSION_URI, {})

    # Build session state with FHIR context
    session_state = {}
    if fhir_context:
        session_state["fhir_url"] = fhir_context.get("fhirUrl", "")
        session_state["fhir_token"] = fhir_context.get("fhirToken", "")
        session_state["patient_id"] = fhir_context.get("patientId", "")
        logger.info("FHIR context received: patient_id=%s", session_state.get("patient_id"))

    # Create or get session
    user_id = "prompt-opinion-user"
    session_id = f"session-{request_id}"

    try:
        session = await _runner.session_service.create_session(
            app_name="ariadne",
            user_id=user_id,
            session_id=session_id,
            state=session_state,
        )
    except Exception:
        session = await _runner.session_service.get_session(
            app_name="ariadne",
            user_id=user_id,
            session_id=session_id,
        )

    # Build the content for ADK
    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=user_text)],
    )

    # Run the agent
    response_text = ""
    try:
        async for event in _runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        ):
            # Collect text from agent responses
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        response_text += part.text
    except genai_errors.ClientError as exc:
        logger.error("Gemini API error: %s", exc)
        response_text = f"LLM error: {exc.message}. Please ensure GOOGLE_API_KEY is set."
    except Exception as exc:
        logger.error("Agent execution error: %s", exc)
        response_text = f"Agent error: {str(exc)}"

    if not response_text:
        response_text = "No response generated. Please try again."

    # Return A2A response
    return JSONResponse({
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "role": "agent",
            "parts": [{"kind": "text", "text": response_text}],
            "metadata": {},
        },
    })


def _extract_text(message: dict) -> str:
    """Extract text from A2A message parts."""
    parts = message.get("parts", [])
    texts = []
    for part in parts:
        if part.get("kind") == "text":
            texts.append(part.get("text", ""))
    return "\n".join(texts) if texts else ""

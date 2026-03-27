"""ASGI app factory for Ariadne A2A agents.

Creates a FastAPI-based A2A application with:
- Agent Card serving at /.well-known/agent-card.json
- Health check at /health
- API key middleware (optional)
- CORS for web clients
"""

import json
import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from shared.middleware import ApiKeyMiddleware

logger = logging.getLogger(__name__)


def create_a2a_app(
    agent_card: dict,
    root_agent,
    require_api_key: bool = True,
    fhir_extension_uri: str = "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context",
) -> FastAPI:
    """Create an A2A-compatible ASGI app for the given ADK agent.

    Args:
        agent_card: The Agent Card dict served at /.well-known/agent-card.json
        root_agent: The ADK root_agent (LlmAgent or Agent)
        require_api_key: Whether to enforce X-API-Key validation
        fhir_extension_uri: The FHIR context metadata key

    Returns:
        A FastAPI app ready to serve via uvicorn.
    """
    app = FastAPI(title=agent_card.get("name", "Ariadne"))

    # CORS — allow Prompt Opinion to call from browser
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # API key middleware
    if require_api_key:
        app.add_middleware(ApiKeyMiddleware)

    # ---- Endpoints ----

    @app.get("/.well-known/agent-card.json")
    async def agent_card_endpoint():
        """Serve the Agent Card for A2A discovery."""
        # Inject the live URL from env var if available
        live_url = os.environ.get("ARIADNE_AGENT_URL")
        if live_url:
            agent_card["url"] = live_url
        return JSONResponse(agent_card)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    # Store the root_agent for A2A protocol handling
    app.state.root_agent = root_agent
    app.state.fhir_extension_uri = fhir_extension_uri

    return app

"""API key middleware for A2A agents.

Validates X-API-Key header on incoming requests. Optionally bridges
FHIR metadata from the A2A message into request params for the
before_model_callback to consume.
"""

import json
import logging
from typing import Any, Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Allowed keys — replace with your own in production.
# In production, load from env vars or a secrets manager.
# ---------------------------------------------------------------------------
VALID_API_KEYS: set = {
    "ariadne-dev-key-2026",  # default dev key
}


class ApiKeyMiddleware(BaseHTTPMiddleware):
    """Enforces X-API-Key on every request except the agent-card endpoint."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Any]]
    ):
        # Agent card is always public
        if request.url.path == "/.well-known/agent-card.json":
            return await call_next(request)

        # Health check is always public
        if request.url.path == "/health":
            return JSONResponse({"status": "ok"})

        # All other endpoints require a valid API key
        api_key = request.headers.get("x-api-key")
        if not api_key:
            logger.warning("security_rejected_missing_api_key")
            return JSONResponse(
                {"error": "Missing X-API-Key header"},
                status_code=401,
            )

        if api_key not in VALID_API_KEYS:
            logger.warning("security_rejected_invalid_api_key")
            return JSONResponse(
                {"error": "Invalid X-API-Key"},
                status_code=403,
            )

        return await call_next(request)

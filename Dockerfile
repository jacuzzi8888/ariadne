FROM python:3.11-slim

WORKDIR /app

# Install dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY shared/ shared/
COPY ariadne/ ariadne/

# Copy environment template (actual values come from Cloud Run env vars)
COPY .env.example .env

# Expose port (Cloud Run uses PORT env var)
ENV PORT=8001
EXPOSE ${PORT}

# Health check
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:${PORT}/health || exit 1

# Run the A2A server
CMD uvicorn ariadne.app:a2a_app --host 0.0.0.0 --port ${PORT}

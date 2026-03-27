# Ariadne — Runbook

---

## Prerequisites

| Tool | Version | Install |
|---|---|---|
| Python | 3.11+ | `python.org` or `pyenv` |
| Git | any | `git-scm.com` |
| Google Cloud CLI | latest | `cloud.google.com/sdk/docs/install` |
| Docker Desktop | latest | `docker.com/products/docker-desktop` (optional) |

You also need:
- A [Google AI Studio](https://aistudio.google.com/app/apikey) API key (free)
- A [Prompt Opinion](https://app.promptopinion.ai) account (free)

---

## Quick Start (Local)

### 1. Clone and install

```bash
# Clone the Prompt Opinion ADK reference (use as starting template)
git clone https://github.com/prompt-opinion/po-adk-python.git ariadne
cd ariadne

# Create virtual environment
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure environment

```bash
# Copy the example env file
cp .env.example .env

# Edit .env — set your Google API key
GOOGLE_API_KEY=your-google-api-key-here
GOOGLE_GENAI_USE_VERTEXAI=FALSE
```

### 3. Run with ADK web UI (fastest for development)

```bash
adk web .
```

Open `http://localhost:8000`. Select the Ariadne agent from the dropdown.

> **Note:** `adk web` bypasses A2A middleware — no API key validation, no FHIR metadata. Use this for developing and testing agent logic before wiring to Prompt Opinion.

### 4. Run as A2A server (required for Prompt Opinion)

```bash
uvicorn ariadne.app:a2a_app --host 0.0.0.0 --port 8001 --log-level info
```

Verify the agent card:

```bash
curl http://localhost:8001/.well-known/agent-card.json
```

Test with a mock A2A request (using HAPI FHIR test server):

```bash
curl -X POST http://localhost:8001/ \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "jsonrpc": "2.0",
    "id": "test-1",
    "method": "message/send",
    "params": {
      "message": {
        "role": "user",
        "parts": [{"kind": "text", "text": "What clinical trials is this patient eligible for?"}],
        "metadata": {
          "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context": {
            "fhirUrl": "http://hapi.fhir.org/baseR4",
            "fhirToken": "not-needed",
            "patientId": "12345"
          }
        }
      }
    }
  }'
```

### 5. Run with Docker (all services)

```bash
docker compose up --build
```

Agent available at `http://localhost:8001`.

---

## Deploy to Cloud Run

### 1. One-time GCP setup

```bash
# Authenticate
gcloud auth login
gcloud config set project YOUR_PROJECT_ID

# Enable required APIs
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com

# Store API key in Secret Manager
echo -n "your-google-api-key-here" | \
  gcloud secrets create google-api-key --data-file=-
```

### 2. Deploy

```bash
gcloud run deploy ariadne-agent \
  --source . \
  --region us-central1 \
  --set-env-vars "GOOGLE_GENAI_USE_VERTEXAI=FALSE" \
  --set-secrets "GOOGLE_API_KEY=google-api-key:latest" \
  --allow-unauthenticated \
  --min-instances 0 \
  --max-instances 3
```

Save the service URL printed by gcloud.

### 3. Set the public URL

```bash
ARIADNE_URL=https://ariadne-agent-abc123-uc.a.run.app

gcloud run services update ariadne-agent \
  --region us-central1 \
  --update-env-vars "ARIADNE_AGENT_URL=${ARIADNE_URL}"
```

### 4. Verify

```bash
curl ${ARIADNE_URL}/.well-known/agent-card.json
```

---

## Register in Prompt Opinion

See `marketplace_integration.md` for the full guide.

Quick steps:
1. Go to `app.promptopinion.ai`
2. Register your agent with:
   - Agent Card URL: `https://ariadne-agent-abc123-uc.a.run.app/.well-known/agent-card.json`
   - API Key: your `ARIADNE_API_KEY` value
3. Test by selecting a patient in Prompt Opinion and asking Ariadne to find trials

---

## Troubleshooting

### Agent not starting

```
ModuleNotFoundError: No module named 'google.adk'
```

→ Run `pip install google-adk` or check `requirements.txt`.

### FHIR context not received

Log shows `hook_called_no_metadata` or `hook_called_fhir_not_found`.

→ When using `adk web`, no metadata is sent. Use the A2A server (uvicorn) with a mock request or connect through Prompt Opinion.

→ When using curl, verify the metadata key matches `fhirExtensionUri` in your `app.py`.

### ClinicalTrials.gov returns empty results

→ Check the search query is using a valid condition name (e.g. "Non-Small Cell Lung Cancer" not "NSCLC").

→ Try `GET https://clinicaltrials.gov/api/v2/studies?query.cond=lung+cancer&filter.overallStatus=RECRUITING&pageSize=5` directly in a browser.

### Gemini rate limiting

→ Switch to `gemini-2.5-flash` as fallback. Set `VERTEX_MODEL_FALLBACK=gemini-2.5-flash` in `.env`.

→ Reduce the number of trials evaluated per request (limit to 3-5).

### Cloud Run cold start (slow first request)

→ Set `--min-instances 1` during demo day. Revert to `0` after.

### Rules evaluation returns HUMAN_REVIEW for everything

→ The LLM may be generating rules with field paths that don't match PatientState. Check the prompt output and validate against the PatientState schema.

→ Add field path validation in the criteria parser prompt.

---

## Auth Notes

### Google Gen AI SDK

Ariadne uses the **Google Gen AI SDK** (`google-genai`), not the legacy Vertex AI SDK.

```python
from google import genai

client = genai.Client()
response = client.models.generate_content(
    model="gemini-3-flash-preview",
    contents=prompt,
    config=genai.types.GenerateContentConfig(temperature=0.0)
)
```

With `GOOGLE_GENAI_USE_VERTEXAI=FALSE`, the SDK connects to AI Studio using your `GOOGLE_API_KEY`. This gives you the Gemini free quota and avoids Vertex AI billing.

> **Important:** Google is migrating from Vertex AI SDK to Gen AI SDK. Vertex AI SDK releases after June 2026 won't support Gemini, and new Gemini features are only available in the Gen AI SDK. Always use `google-genai`.

### FHIR Auth

FHIR bearer tokens are provided by Prompt Opinion in the A2A message metadata. The agent never handles FHIR authentication itself — it reads the token from `tool_context.state["fhir_token"]` and passes it as a Bearer header.

For local testing against HAPI FHIR, any string works as the token (the server doesn't validate it).

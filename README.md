# Ariadne

A deterministic clinical trial matching agent built for the [Agents Assemble](https://agents-assemble.devpost.com) hackathon.

## Overview

Ariadne is an A2A-compliant AI agent that matches patients to clinical trials using FHIR R4 data. It queries a patient's medical record, searches ClinicalTrials.gov for recruiting trials, and evaluates eligibility criteria deterministically — never by LLM guessing.

**Key Philosophy:** LLMs read, code decides. The LLM handles extraction and parsing, but eligibility decisions are always made by deterministic Python code.

## Features

- **FHIR R4 Integration** — Queries patient data from any FHIR R4 server (EHR, HAPI test server, etc.)
- **ClinicalTrials.gov Search** — Live search of recruiting trials via API v2
- **Deterministic Eligibility** — Every criterion evaluated by code, not LLM
- **A2A Protocol** — Native integration with Prompt Opinion platform
- **Evidence Tracing** — Every verdict backed by specific patient data
- **Cloud Run Ready** — One-command deployment to Google Cloud Run

## Tech Stack

| Layer | Technology |
|-------|------------|
| Agent Framework | Google ADK |
| LLM | Gemini 3 Flash (via Google Gen AI SDK) |
| Protocol | A2A JSON-RPC v1.0.0 |
| API Server | FastAPI + Uvicorn |
| Deployment | Google Cloud Run |
| FHIR | R4 (HL7) |

## Prerequisites

- Python 3.11+
- Google AI Studio API key (free at [aistudio.google.com](https://aistudio.google.com/app/apikey))
- Google Cloud account (for deployment)

## Quick Start

### 1. Clone and Install

```bash
git clone https://github.com/your-org/ariadne.git
cd ariadne
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment

Create a `.env` file:

```env
GOOGLE_API_KEY=your-api-key-here
GOOGLE_GENAI_USE_VERTEXAI=FALSE
ARIADNE_API_KEY=ariadne-dev-key-2026
```

### 3. Run Locally

```bash
uvicorn ariadne.app:a2a_app --host 127.0.0.1 --port 8001
```

### 4. Test Endpoints

```bash
# Health check
curl http://localhost:8001/health

# Agent Card (A2A discovery)
curl http://localhost:8001/.well-known/agent-card.json

# A2A message
curl -X POST http://localhost:8001/ \
  -H "Content-Type: application/json" \
  -H "X-API-Key: ariadne-dev-key-2026" \
  -d '{"jsonrpc":"2.0","id":"1","method":"message/send","params":{"message":{"role":"user","parts":[{"kind":"text","text":"What clinical trials is this patient eligible for?"}]}}}'
```

## Project Structure

```
ariadne/
├── agent.py              # ADK agent definition
├── app.py                # FastAPI A2A server
└── tools/
    ├── fhir_query.py     # FHIR R4 data fetching
    ├── trial_search.py   # ClinicalTrials.gov API
    ├── eligibility.py    # Criteria → rules conversion
    └── rule_engine.py    # Deterministic evaluation

shared/
├── middleware.py         # API key authentication
├── fhir_hook.py          # FHIR context extraction
└── logging_utils.py      # Colored logging

scripts/
└── test_agent_card.sh    # Smoke tests

spec.md                   # Full engineering specification
architecture.md           # System architecture
api.md                    # A2A tool definitions
runbook.md               # Deployment guide
```

## Deployment

### Deploy to Cloud Run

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

See `runbook.md` for detailed deployment instructions.

## Documentation

| File | Description |
|------|-------------|
| `spec.md` | Full engineering specification |
| `architecture.md` | System architecture and data flow |
| `api.md` | A2A protocol and tool definitions |
| `data_dictionary.md` | Data models and FHIR mappings |
| `prompts.md` | LLM prompt library |
| `runbook.md` | Operations and deployment guide |
| `demo_script.md` | Demo walkthrough script |
| `marketplace_integration.md` | Prompt Opinion registration |

## License

MIT

# Ariadne — Architecture

## System Overview

Ariadne is a **Google ADK agent** that participates in the A2A protocol. It is deployed on Google Cloud Run and registered in the Prompt Opinion marketplace. When a clinician selects a patient in Prompt Opinion, the platform invokes Ariadne via A2A with FHIR credentials in the message metadata.

---

## Components

| Component | Technology | Purpose |
|---|---|---|
| **ADK Agent** | Google ADK + Python 3.11 | A2A-compliant agent server, tool routing, session state |
| **FHIR Query Tool** | `httpx` + FHIR R4 API | Fetches Patient, Condition, Observation, MedicationStatement from the FHIR server |
| **PatientState Extraction** | Gemini 3 Flash (via Gen AI SDK) | Converts FHIR resources into structured `PatientState` JSON |
| **Trial Search Tool** | ClinicalTrials.gov API v2 | Finds candidate trials matching patient conditions |
| **Criteria Parser** | Gemini 3 Flash (via Gen AI SDK) | Converts free-text eligibility criteria into structured `Rule` objects |
| **Rule Engine** | Python (deterministic) | Evaluates every rule against PatientState in code — never by LLM |
| **A2A Gateway** | Built into ADK | Agent Card serving, JSON-RPC handling, `X-API-Key` validation |
| **FHIR Context Hook** | ADK `beforeModelCallback` | Extracts FHIR credentials from A2A metadata into session state |

---

## Data Flow

```
1. Prompt Opinion
   │  Clinician selects patient, clicks "Ask Ariadne"
   │
   ▼
2. A2A Request
   │  POST / with JSON-RPC payload
   │  X-API-Key header
   │  FHIR context in params.message.metadata
   │
   ▼
3. FHIR Context Extraction [beforeModelCallback]
   │  extract_fhir_context() reads metadata
   │  → stores fhir_url, fhir_token, patient_id in session state
   │  (credentials never reach the LLM prompt)
   │
   ▼
4. query_patient_record (tool)
   │  Calls FHIR R4 API:
   │    GET Patient/{id}
   │    GET Condition?patient={id}&clinical-status=active
   │    GET Observation?patient={id}&category=laboratory
   │    GET MedicationStatement?patient={id}&status=active
   │    GET Procedure?patient={id}
   │  LLM extracts PatientState from the FHIR Bundle
   │
   ▼
5. match_clinical_trials (tool)
   │  Builds search query from PatientState conditions
   │  GET clinicaltrials.gov/api/v2/studies?query.cond={condition}&filter.overallStatus=RECRUITING
   │  Returns top-K candidate trials with eligibility criteria
   │
   ▼
6. evaluate_eligibility (tool)
   │  For each candidate trial:
   │    a. LLM converts free-text criteria → structured Rule[]
   │    b. Deterministic engine evaluates each Rule against PatientState
   │    c. Produces Verdicts with evidence
   │
   ▼
7. A2A Response
   │  Eligibility report returned to Prompt Opinion
   │  Clinician sees results in platform UI
```

---

## FHIR Context Pattern

FHIR credentials travel in the A2A message `metadata`, keyed by an extension URI. The `beforeModelCallback` intercepts them before any LLM call and stores them in session state. Tools read from `tool_context.state` at call time.

```
A2A request metadata
  └── "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context"
        ├── fhirUrl:   "https://fhir.example.org/r4"
        ├── fhirToken: "<short-lived-bearer-token>"
        └── patientId: "patient-uuid"
              │
              ▼  extract_fhir_context() — beforeModelCallback
              │
              ▼
        ADK session state
              ├── fhir_url   → tool_context.state["fhir_url"]
              ├── fhir_token → tool_context.state["fhir_token"]
              └── patient_id → tool_context.state["patient_id"]
```

**Why this matters:** FHIR bearer tokens never appear in the LLM prompt, conversation history, or logs. This is critical for HIPAA compliance.

---

## Deployment

```
Google Cloud Run (single service)
  │
  ├── Container: Python 3.11 + Google ADK
  ├── Server: uvicorn → A2A ASGI app (via create_a2a_app)
  ├── Port: 8001
  ├── Auth: X-API-Key via ApiKeyMiddleware
  ├── Scaling: min 0, max 3 (free tier)
  └── Secrets: GOOGLE_API_KEY (via Secret Manager)
```

**Why Cloud Run:**
- Free tier covers hackathon usage
- Auto-scaling to zero when idle
- HTTPS endpoint provided automatically
- Same Dockerfile works locally (docker compose) and in cloud

---

## Agent Card

Served at `GET /.well-known/agent-card.json` by the ADK framework. Declares:
- Agent name, description, skills
- A2A protocol version
- Security requirements (`X-API-Key`)
- FHIR extension URI

See `agent_card.md` for the full JSON schema.

---

## Architecture Diagram (Mermaid)

```mermaid
graph TB
    subgraph PO[Prompt Opinion Platform]
        UI[Clinician selects patient]
    end

    subgraph ARI[Ariadne Agent — Cloud Run]
        AGW[A2A Gateway<br/>JSON-RPC + X-API-Key]
        HOOK[FHIR Context Hook<br/>beforeModelCallback]
        T1[query_patient_record]
        T2[match_clinical_trials]
        T3[evaluate_eligibility]
        LLM[Gemini 3 Flash<br/>extraction + parsing]
        ENGINE[Deterministic<br/>Rule Engine]
    end

    subgraph EXT[External Services]
        FHIR[FHIR R4 Server]
        CT[ClinicalTrials.gov<br/>API v2]
    end

    UI -->|A2A JSON-RPC<br/>+ FHIR metadata| AGW
    AGW --> HOOK
    HOOK -->|stores credentials<br/>in session state| T1
    T1 -->|GET Patient, Condition,<br/>Observation, MedicationStatement| FHIR
    T1 -->|FHIR Bundle| LLM
    LLM -->|PatientState JSON| T2
    T2 -->|query.cond| CT
    T2 -->|candidate trials| T3
    T3 -->|free-text criteria| LLM
    LLM -->|structured Rules| ENGINE
    ENGINE -->|verdicts + evidence| AGW
    AGW -->|A2A response| UI
```

---

## Why "LLMs Read, Code Decides"

| Task | Who Does It | Why |
|---|---|---|
| FHIR → PatientState extraction | LLM (Gemini) | Unstructured data → structured data. LLMs excel at this. |
| Criteria → Rule parsing | LLM (Gemini) | Free-text → structured objects. One-time, cacheable. |
| Eligibility evaluation | Code (Python) | Deterministic. Reproducible. Auditable. No hallucination risk. |
| Tool selection / routing | LLM (Gemini via ADK) | ADK uses Gemini to decide which tool to call next. |

The LLM is never trusted with eligibility decisions. It handles extraction and parsing only. The rule engine is plain Python — if the patient data and rules are the same, the result is always the same.

---

## Design Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Framework | Google ADK | Reference implementation matches exactly; handles A2A protocol |
| LLM Provider | Google AI Studio (free) | `GOOGLE_GENAI_USE_VERTEXAI=FALSE` — free Gemini quota |
| FHIR Server (demo) | HAPI FHIR public R4 | No auth, thousands of patients, standard R4 |
| Trial Data Source | ClinicalTrials.gov API v2 live | Always current; no database to maintain |
| Criteria Parsing | LLM at query time | Free-text → rules; cached per trial |
| Rule Evaluation | Deterministic Python | Reproducible, auditable, no LLM in the decision loop |
| Deployment | Cloud Run | Free tier, auto-scaling, same Dockerfile local + cloud |
| UI | None (Prompt Opinion native) | Hackathon requires agent to work inside the platform |

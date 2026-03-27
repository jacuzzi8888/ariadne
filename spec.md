# Ariadne — Engineering Spec (Single Source of Truth)

_Last updated: 2026-03-25. This document is the authoritative engineering specification for the Ariadne agent._

---

## 0. Hackathon Compliance

| Rule | Status | Notes |
|---|---|---|
| Built during submission window (4 Mar – 11 May 2026) | ☐ | "New & existing" clause allows starting now |
| Original, unlicensed work | ☐ | No third-party code with restrictive licences |
| No Prompt Opinion sponsorship prior to submission | ☐ | Confirmed |
| Uses A2A protocol | ☐ | Path B — A2A agent via Google ADK |
| FHIR data integration | ☐ | Queries FHIR R4 server via tool; demo uses HAPI FHIR public server |
| Uses SHARP Extension Specs for FHIR context | ☐ | FHIR credentials travel in A2A message metadata |
| Published to Prompt Opinion Marketplace | ☐ | Stage 1 pass/fail gate |
| Demo shows agent in Prompt Opinion | ☐ | Required for Stage 2 judging |
| No discrimination, bias, or harm | ☐ | Synthetic / public test data only; no PII |
| AI agent judges new category | ☐ | Separate track with unique rubric |

---

## 1. Overview

Ariadne is a **deterministic clinical trial matchmaker** built as an A2A agent for the Prompt Opinion platform.

**What it does:** Given a patient's FHIR R4 record, Ariadne searches ClinicalTrials.gov for candidate trials, converts each trial's free-text eligibility criteria into structured rules, and evaluates every rule **in code** — never by LLM. It returns an eligibility report with pass/fail verdicts and evidence.

**Key philosophy:** _"LLMs read, code decides."_ The LLM handles extraction (FHIR → structured data) and parsing (free-text → rules). Eligibility evaluation is always deterministic Python.

**Why it matters:** Clinical trial matching is manual, slow, and error-prone. Ariadne automates the process while keeping decisions auditable and reproducible — critical for healthcare.

---

## 2. Scope

### In-Scope

| Area | Detail |
|---|---|
| FHIR R4 querying | Patient, Condition, Observation, MedicationStatement, Procedure |
| PatientState extraction | LLM converts FHIR resources → structured JSON |
| Trial search | ClinicalTrials.gov API v2, live queries |
| Criteria parsing | LLM converts free-text criteria → structured rules |
| Eligibility evaluation | Deterministic rule engine in Python |
| A2A protocol | Full JSON-RPC compliance via Google ADK |
| Prompt Opinion integration | Marketplace publishing, FHIR context handling |
| Agent Card | Discovery document at `/.well-known/agent-card.json` |

### Out-of-Scope

| Item | Reason |
|---|---|
| Custom React UI | Agent lives entirely in Prompt Opinion |
| PDF upload | Pure FHIR workflow |
| Patient-consent workflow | Out of scope for hackathon demo |
| FHIR Write-back | Not required; we read patient data only |
| Multi-agent orchestration | Standalone agent; composable but not composed |
| Production deployment | Hackathon demo only |

---

## 3. Architecture

### Components

| Component | Technology | Purpose |
|---|---|---|
| ADK Agent | Google ADK + Python 3.11 | A2A-compliant agent, tool routing, session state |
| FHIR Query Tool | `httpx` + FHIR R4 API | Fetches patient resources from FHIR server |
| PatientState Extraction | Gemini 3 Flash | Converts FHIR resources to structured PatientState |
| Trial Search Tool | ClinicalTrials.gov API v2 | Finds candidate trials by condition |
| Criteria Parser | Gemini 3 Flash | Converts free-text criteria → structured Rule[] |
| Rule Engine | Python (deterministic) | Evaluates rules against PatientState |
| A2A Gateway | Built into ADK | JSON-RPC handling, Agent Card, auth |
| FHIR Context Hook | ADK beforeModelCallback | Extracts FHIR metadata into session state |

### Data Flow

```
1. Prompt Opinion sends A2A request with FHIR context in metadata
2. beforeModelCallback extracts fhir_url, fhir_token, patient_id → session state
3. query_patient_record tool calls FHIR R4 API → LLM extracts PatientState
4. match_clinical_trials tool searches ClinicalTrials.gov → candidate trials
5. evaluate_eligibility tool:
   a. LLM converts criteria text → structured rules
   b. Rule engine evaluates each rule in code
   c. Produces verdicts with evidence
6. A2A response returns eligibility report to Prompt Opinion
```

See `architecture.md` for the full Mermaid diagram and design decisions.

---

## 4. Data Models

### PatientState

| Field | Type | Required | Source |
|---|---|---|---|
| `age` | integer | yes | `Patient.birthDate` |
| `sex` | enum | yes | `Patient.gender` |
| `conditions` | Condition[] | yes | `Condition` (active) |
| `medications` | Medication[] | yes | `MedicationStatement` (active) |
| `observations` | Observation[] | yes | `Observation` (laboratory) |
| `ecog_score` | integer 0-5 | no | Observation LOINC 89247-1 |
| `prior_therapies` | string[] | no | Procedure + historical MedicationStatement |

### Trial

| Field | Type | Required | Source |
|---|---|---|---|
| `nct_id` | string | yes | ClinicalTrials.gov |
| `title` | string | yes | ClinicalTrials.gov |
| `status` | enum | yes | ClinicalTrials.gov |
| `phase` | string | no | ClinicalTrials.gov |
| `conditions` | string[] | yes | ClinicalTrials.gov |
| `inclusion_criteria` | Criterion[] | yes | Parsed from eligibility |
| `exclusion_criteria` | Criterion[] | yes | Parsed from eligibility |
| `raw_criteria_text` | string | yes | Original free-text |

### Rule

| Field | Type | Required | Notes |
|---|---|---|---|
| `field` | string | yes | Path into PatientState |
| `operator` | enum | yes | `gte`,`lte`,`gt`,`lt`,`eq`,`neq`,`in`,`not_in`,`exists`,`not_exists` |
| `value` | any | no | Comparison value |
| `negated` | boolean | no | True if criterion inverts |

### Verdict

| Field | Type | Required | Notes |
|---|---|---|---|
| `result` | enum | yes | `PASS`, `FAIL`, `HUMAN_REVIEW` |
| `evidence` | EvidenceSpan[] | yes | Patient data that supported the verdict |
| `explanation` | string | yes | Plain-English explanation |

See `data_dictionary.md` for the complete schema definitions.

---

## 5. Rules

### Rule Engine Logic

The rule engine is a deterministic Python function. For each `Rule`:

1. Resolve the `field` path against the `PatientState` object
2. If field is missing → return `HUMAN_REVIEW`
3. Apply the `operator` against the actual value and the rule's `value`
4. If `negated` is true, invert the result
5. Collect `EvidenceSpan` showing what data was matched
6. Return a `Verdict`

Supported operators:

| Operator | Behaviour |
|---|---|
| `gte` | actual >= value |
| `lte` | actual <= value |
| `gt` | actual > value |
| `lt` | actual < value |
| `eq` | actual == value |
| `neq` | actual != value |
| `in` | actual in value (list) |
| `not_in` | actual not in value (list) |
| `exists` | field is present and non-null |
| `not_exists` | field is null or absent |

### Aggregation Logic

For a complete trial evaluation:

- **LIKELY_ELIGIBLE** — all rules pass, zero failures, zero reviews
- **LIKELY_INELIGIBLE** — at least one mandatory rule fails
- **NEEDS_REVIEW** — no failures but some rules returned `HUMAN_REVIEW`

---

## 6. API

Ariadne does not expose a REST API. It is an A2A agent with tool-based architecture.

### Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/.well-known/agent-card.json` | GET | Agent discovery |
| `/` | POST | A2A JSON-RPC (message/send) |

### Tools (Internal)

| Tool | Purpose | Input | Output |
|---|---|---|---|
| `query_patient_record` | Fetch + extract patient data | None (reads session state) | PatientState |
| `match_clinical_trials` | Search for candidate trials | PatientState summary | Trial[] |
| `evaluate_eligibility` | Evaluate rules against patient | PatientState + Trial | EvaluationResult |

See `api.md` for full request/response schemas and tool definitions.

---

## 7. Integration

### A2A Protocol

- **Protocol version:** 1.0.0
- **Method:** `message/send` (single-turn; no streaming)
- **Transport:** JSON-RPC 2.0 over HTTPS
- **Auth:** `X-API-Key` header

### FHIR Context (SHARP Extension)

FHIR credentials travel in the A2A message `metadata` field:

```json
{
  "metadata": {
    "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context": {
      "fhirUrl": "https://fhir.example.org/r4",
      "fhirToken": "<bearer-token>",
      "patientId": "patient-uuid"
    }
  }
}
```

The `beforeModelCallback` extracts these into ADK session state. Tools read from `tool_context.state`. FHIR tokens never appear in prompts or logs.

### Agent Card

Served at `/.well-known/agent-card.json`. Declares capabilities, skills, security requirements, and the FHIR extension URI.

See `agent_card.md` for the full JSON.

### Prompt Opinion Registration

1. Deploy to Cloud Run → get HTTPS URL
2. Register at `app.promptopinion.ai` with Agent Card URL + API key
3. Prompt Opinion discovers the agent and begins routing requests

See `marketplace_integration.md` for step-by-step instructions.

---

## 8. Prompting

All LLM calls use **Gemini 3 Flash** with `temperature=0.0` for deterministic extraction and parsing.

### Prompts

1. **PatientState Extraction** — converts FHIR Bundle → structured PatientState JSON
2. **Criteria → Rules** — converts free-text eligibility criteria → structured Rule[] array
3. **System Instruction** — agent-level identity and behavior definition

See `prompts.md` for the full prompt text and model settings.

---

## 9. Deployment

### Target Platform

Google Cloud Run — single container running the ADK A2A agent.

### Environment Variables

| Variable | Required | Description |
|---|---|---|
| `GOOGLE_API_KEY` | yes | Google AI Studio API key for Gemini |
| `GOOGLE_GENAI_USE_VERTEXAI` | yes | Set to `FALSE` for AI Studio free quota |
| `FHIR_BASE_URL` | no | Default FHIR server for local testing |
| `ARIADNE_API_KEY` | yes | API key for caller authentication |
| `ARIADNE_AGENT_URL` | no | Public URL (set after Cloud Run deploy) |
| `LOG_LEVEL` | no | `info` (default), `debug` |
| `LOG_FULL_PAYLOAD` | no | Log full JSON-RPC body on each request |

### Cloud Run Configuration

```
Region: us-central1
Min instances: 0 (free tier)
Max instances: 3
Memory: 512Mi
CPU: 1
Timeout: 120s
Secrets: GOOGLE_API_KEY via Secret Manager
Auth: --allow-unauthenticated (app-level X-API-Key handles security)
```

### Local Development

```bash
# ADK web UI (no A2A, no auth — for agent logic testing)
adk web .

# A2A server (full protocol, requires API key)
uvicorn ariadne.app:a2a_app --host 0.0.0.0 --port 8001

# Docker (all services)
docker compose up --build
```

---

## 10. Observability

See `observability.md`. All structured logs go to stdout → Cloud Logging.

Key log markers:

| Marker | Meaning |
|---|---|
| `FHIR_URL_FOUND` | FHIR server URL received from metadata |
| `FHIR_TOKEN_FOUND` | Bearer token received (value never logged) |
| `FHIR_PATIENT_FOUND` | Patient ID received |
| `hook_called_fhir_found` | All three FHIR credentials stored |
| `hook_called_no_metadata` | Request had no metadata |
| `hook_called_fhir_not_found` | Metadata present but FHIR key missing |
| `tool_query_patient` | FHIR query tool invoked |
| `tool_match_trials` | ClinicalTrials.gov search invoked |
| `tool_evaluate_eligibility` | Rule evaluation invoked |
| `rule_eval_PASS` | Individual rule passed |
| `rule_eval_FAIL` | Individual rule failed |
| `rule_eval_HUMAN_REVIEW` | Rule needs human review |

---

## 11. Data Sources

| Source | Format | Auth | Use |
|---|---|---|---|
| FHIR R4 Server | JSON FHIR resources | Bearer token (from Prompt Opinion) | Patient data |
| ClinicalTrials.gov API v2 | JSON | None (public API) | Trial search |
| HAPI FHIR R4 (test) | JSON | None (public server) | Local dev / demo |

### ClinicalTrials.gov API v2

```
GET https://clinicaltrials.gov/api/v2/studies
  ?query.cond={condition_name}
  &filter.overallStatus=RECRUITING
  &pageSize=10
  &fields=NCTId,BriefTitle,OfficialTitle,OverallStatus,Phase,
          Condition,InterventionName,LeadSponsorName,
          EligibilityCriteria
```

No API key required. Rate limits are generous for hackathon use.

### HAPI FHIR R4 (Test Server)

```
Base URL: http://hapi.fhir.org/baseR4
Auth: None
Patients: Thousands of synthetic patients
Resources: Patient, Condition, Observation, MedicationStatement, Procedure
```

---

## 12. Limits & Quotas

| Resource | Limit | Notes |
|---|---|---|
| Gemini 3 Flash (AI Studio) | Free tier quota | `GOOGLE_GENAI_USE_VERTEXAI=FALSE` |
| Cloud Run | Free tier: 2M requests/month | Sufficient for hackathon |
| ClinicalTrials.gov | No published rate limit | Be reasonable; ~10 requests per patient |
| FHIR test server (HAPI) | No published rate limit | Public service; cache where possible |
| Gemini output tokens | 65,536 per request | Sufficient for PatientState and rules |

---

## 13. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| ADK learning curve slows build | medium | high | Start from `po-adk-python` template; study `healthcare_agent` example |
| ClinicalTrials.gov API down or slow | low | medium | Retry with backoff; cache results per session |
| Criteria parsing produces bad rules | medium | high | Use `temperature=0.0`; validate Rule schema; add `HUMAN_REVIEW` fallback |
| HAPI FHIR test server has limited data | low | low | Test with multiple patient IDs; pre-verify data availability |
| Gemini rate limiting during demo | low | high | Use Gemini 2.5 Flash as fallback; keep prompts short |
| FHIR context not injected by Prompt Opinion | low | high | Return clear `MISSING_FHIR_CONTEXT` error; test with mock metadata locally |
| Cloud Run cold start delays demo | low | medium | Set `--min-instances 1` during demo day (small cost) |

---

## 14. Milestones (Weekend Build)

| # | Date | Deliverable | Hours |
|---|---|---|---|
| 1 | Day 1 AM | ADK agent skeleton + Agent Card serving; local `adk web .` running | 3h |
| 2 | Day 1 Mid | FHIR query tool working against HAPI test server; PatientState extraction | 3h |
| 3 | Day 1 PM | ClinicalTrials.gov search tool; criteria → rules conversion | 3h |
| 4 | Day 1 Eve | Rule engine + eligibility evaluation; full pipeline working locally | 2h |
| 5 | Day 2 AM | Cloud Run deployment; Prompt Opinion registration | 3h |
| 6 | Day 2 PM | Integration testing in Prompt Opinion; polish agent responses | 3h |
| 7 | Day 2 Eve | Demo video recording + Devpost submission | 2h |
| **Total** | | | **~19h** |

---

## 15. Demo Script

See `demo_script.md` for the 3-minute walkthrough.

---

## 16. Hackathon Scoring Alignment

| Criterion | Weight | How Ariadne Scores |
|---|---|---|
| AI Factor | 33% | LLM extraction from FHIR + criteria parsing; "LLMs read, code decides" is a novel approach to clinical AI safety |
| Potential Impact | 33% | Every oncology patient needs trial matching; deterministic evaluation addresses the trust barrier that blocks clinical AI adoption |
| Quality & Feasibility | 33% | Clean A2A/ADK architecture; working prototype on live FHIR data; transparent verdicts with evidence |

---

## 17. Security

See `threat_model.md` for the full analysis.

| Control | Implementation |
|---|---|
| Caller auth | `X-API-Key` via `ApiKeyMiddleware` |
| FHIR credential isolation | `beforeModelCallback` → session state; never in prompts |
| Secrets | Google Secret Manager for `GOOGLE_API_KEY` on Cloud Run |
| No PII in logs | FHIR token value never logged; only fingerprint |
| HTTPS | Cloud Run provides TLS automatically |

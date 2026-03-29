# Ariadne — API Contract

Ariadne is an A2A-compliant agent. It does not expose a traditional REST API. Instead, it participates in the A2A JSON-RPC protocol and exposes tools that the ADK framework routes to.

---

## Transport

All communication follows the [A2A protocol v1.0.0](https://a2a-protocol.org).

- **Endpoint:** `POST /`
- **Content-Type:** `application/json`
- **Protocol:** JSON-RPC 2.0
- **Auth:** `X-API-Key` header (declared in Agent Card)

---

## Discovery

### GET /.well-known/agent-card.json

Returns the Agent Card describing Ariadne's capabilities, skills, and security requirements.

**Response:**
```json
{
  "name": "Ariadne",
  "description": "Deterministic clinical trial matcher...",
  "url": "https://ariadne-agent-[hash]-uc.a.run.app",
  "version": "1.0.0",
  "protocolVersion": "1.0.0",
  "defaultInputModes": ["text"],
  "defaultOutputModes": ["text"],
  "preferredTransport": "http",
  "capabilities": {
    "streaming": false,
    "pushNotifications": false
  },
  "skills": [
    {
      "id": "trial-matching",
      "name": "Clinical Trial Matching",
      "description": "Match patients to eligible clinical trials...",
      "tags": ["healthcare", "fhir", "clinical-trials"]
    }
  ],
  "securitySchemes": {
    "apiKey": {
      "type": "apiKey",
      "in": "header",
      "name": "X-API-Key"
    }
  },
  "security": [
    { "apiKey": [] }
  ]
}
```

---

## A2A Message

### POST /

Invoked by Prompt Opinion (or any A2A caller) to run a clinical trial match.

**Request:**
```json
{
  "jsonrpc": "2.0",
  "id": "req-001",
  "method": "message/send",
  "params": {
    "message": {
      "role": "user",
      "parts": [
        {
          "kind": "text",
          "text": "What clinical trials is this patient eligible for?"
        }
      ],
      "metadata": {
        "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context": {
          "fhirUrl": "https://fhir.example.org/r4",
          "fhirToken": "<short-lived-bearer-token>",
          "patientId": "patient-uuid-123"
        }
      }
    }
  }
}
```

**Headers:**
```
Content-Type: application/json
X-API-Key: <your-api-key>
```

**Response:**
```json
{
  "jsonrpc": "2.0",
  "id": "req-001",
  "result": {
    "role": "agent",
    "parts": [
      {
        "kind": "text",
        "text": "Based on the patient's FHIR record, I found 3 candidate clinical trials. Here are the eligibility results:\n\n..."
      }
    ],
    "metadata": {}
  }
}
```

---

## Tools (Internal)

The ADK agent exposes the following tools. These are invoked by the Gemini model during conversation — they are not directly callable HTTP endpoints.

### Tool 1: `query_patient_record`

Queries the FHIR R4 server for the patient's clinical data.

**Input:** None (reads `fhir_url`, `fhir_token`, `patient_id` from session state)

**Output:**
```json
{
  "status": "success",
  "patient_state": {
    "age": 62,
    "sex": "female",
    "conditions": [...],
    "medications": [...],
    "observations": [...],
    "ecog_score": 1,
    "prior_therapies": ["Carboplatin", "Paclitaxel"]
  }
}
```

**FHIR queries made:**
```
GET {fhir_url}/Patient/{patient_id}
GET {fhir_url}/Condition?patient={patient_id}&clinical-status=active
GET {fhir_url}/MedicationStatement?patient={patient_id}&status=active
GET {fhir_url}/Observation?patient={patient_id}&category=laboratory
GET {fhir_url}/Procedure?patient={patient_id}
```

**Auth:** Bearer token from `tool_context.state["fhir_token"]`

---

### Tool 2: `match_clinical_trials`

Searches ClinicalTrials.gov API v2 for trials matching the patient's conditions.

**Input:**
```json
{
  "patient_summary": "62-year-old female with non-small cell lung cancer, ECOG 1, on Carboplatin/Paclitaxel"
}
```

**Output:**
```json
{
  "status": "success",
  "trials": [
    {
      "nct_id": "NCT01234567",
      "title": "Phase III Study of Pembrolizumab vs Standard Chemotherapy...",
      "status": "RECRUITING",
      "phase": "PHASE3",
      "conditions": ["Non-Small Cell Lung Cancer"],
      "inclusion_criteria": [...],
      "exclusion_criteria": [...]
    }
  ]
}
```

**API calls made:**
```
GET https://clinicaltrials.gov/api/v2/studies?query.cond={condition}&filter.overallStatus=RECRUITING&pageSize=10
```

---

### Tool 3: `evaluate_eligibility`

Evaluates a patient against a trial's eligibility criteria.

**Input:**
```json
{
  "patient_state": { "...PatientState..." },
  "trial": {
    "nct_id": "NCT01234567",
    "raw_criteria_text": "Inclusion: Age >= 18, ECOG 0-2..."
  }
}
```

**Processing:**
1. LLM converts `raw_criteria_text` → structured `Criterion[]` with `Rule[]` (once per trial, cached)
2. Deterministic rule engine evaluates each `Rule` against `PatientState`
3. Returns `EvaluationResult` with verdicts and evidence

**Output:**
```json
{
  "status": "success",
  "evaluation": {
    "trial": { "nct_id": "NCT01234567", "title": "..." },
    "overall": "LIKELY_ELIGIBLE",
    "pass_count": 8,
    "fail_count": 0,
    "review_count": 1,
    "verdicts": [
      {
        "rule_index": 0,
        "criterion_index": 0,
        "result": "PASS",
        "evidence": [
          {
            "source": "Patient",
            "field": "age",
            "value": 62,
            "rule": "age >= 18"
          }
        ],
        "explanation": "Patient age 62 meets minimum age requirement of 18."
      }
    ]
  }
}
```

---

## Error Handling

All tool errors return a structured response — the agent never crashes silently.

```json
{
  "status": "error",
  "error": {
    "code": "FHIR_CONNECTION_FAILED",
    "message": "Could not connect to FHIR server at https://fhir.example.org/r4",
    "details": "Connection timed out after 10s"
  }
}
```

**Error codes:**

| Code | Meaning |
|---|---|
| `FHIR_CONNECTION_FAILED` | Cannot reach FHIR server |
| `FHIR_AUTH_FAILED` | Bearer token expired or invalid |
| `FHIR_RESOURCE_NOT_FOUND` | Patient ID does not exist |
| `CLINICALTRIALS_API_ERROR` | ClinicalTrials.gov API returned an error |
| `CRITERIA_PARSING_FAILED` | LLM could not parse criteria into valid rules |
| `RULE_EVALUATION_ERROR` | Rule engine encountered an unsupported operator or field |
| `MISSING_FHIR_CONTEXT` | A2A message did not contain FHIR metadata |

---

## Streaming

Ariadne does not use A2A streaming (`capabilities.streaming: false`). The agent returns a complete response after all tools finish. This simplifies implementation and matches the single-turn evaluation workflow.

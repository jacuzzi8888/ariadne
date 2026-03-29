# Ariadne — Agent Card

The Agent Card is the discovery document that tells Prompt Opinion (and any A2A caller) what Ariadne is, what it can do, and how to call it.

Served at: `GET /.well-known/agent-card.json`

---

## Agent Card JSON

```json
{
  "name": "Ariadne",
  "description": "Deterministic clinical trial matcher. Queries a patient's FHIR R4 record, searches ClinicalTrials.gov for candidate trials, converts free-text eligibility criteria into structured rules via LLM, and evaluates every rule in code — never by LLM.",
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
      "description": "Match a patient to eligible clinical trials using FHIR R4 data and deterministic rule evaluation.",
      "tags": ["healthcare", "fhir", "clinical-trials", "eligibility"],
      "examples": [
        "What clinical trials is this patient eligible for?",
        "Find matching trials for this patient.",
        "Evaluate trial eligibility for the current patient."
      ]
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
  ],
  "fhirExtensionUri": "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context"
}
```

---

## Field Reference

| Field | Purpose |
|---|---|
| `name` | Display name shown in Prompt Opinion marketplace |
| `description` | What the agent does — shown in marketplace listing and discovery |
| `url` | Public Cloud Run URL assigned after deployment |
| `protocolVersion` | A2A protocol version — `1.0.0` matches the current spec |
| `capabilities.streaming` | `false` — Ariadne returns a complete response, not a stream |
| `capabilities.pushNotifications` | `false` — no webhook callbacks |
| `skills` | List of capabilities — Prompt Opinion uses these for routing and display |
| `securitySchemes` | Declares `X-API-Key` header is required |
| `security` | Links to the `apiKey` scheme — Prompt Opinion reads this to know it must send a key |
| `fhirExtensionUri` | The metadata key under which Prompt Opinion sends FHIR credentials |

---

## How Prompt Opinion Uses This Card

1. **Discovery:** User browses the Prompt Opinion marketplace → sees Ariadne's name, description, and skills.
2. **Registration:** Admin provides Ariadne's Agent Card URL (`/.well-known/agent-card.json`) and the `X-API-Key` value.
3. **Invocation:** When a clinician selects Ariadne for a patient, Prompt Opinion:
   - Fetches the agent card to confirm capabilities and security requirements
   - Constructs an A2A `message/send` request
   - Injects FHIR context into `params.message.metadata[fhirExtensionUri]`
   - Sends the `X-API-Key` header
4. **Response:** Ariadne evaluates and returns the eligibility report as an A2A response.

---

## Local Testing

When running locally with `adk web .`, the agent card is available at:

```
http://localhost:8000/.well-known/agent-card.json
```

When running as an A2A server with uvicorn:

```
http://localhost:8001/.well-known/agent-card.json
```

Verify it's serving correctly:

```bash
curl http://localhost:8001/.well-known/agent-card.json
```

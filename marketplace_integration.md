# Ariadne — Marketplace Integration Guide

Step-by-step instructions for publishing Ariadne to the Prompt Opinion marketplace.

---

## Prerequisites

- Ariadne agent deployed to Cloud Run (see `runbook.md`)
- Agent Card serving at `/.well-known/agent-card.json`
- A [Prompt Opinion](https://app.promptopinion.ai) account

---

## Step 1: Verify Agent Card

Before registering, confirm the agent card is accessible:

```bash
curl https://ariadne-agent-abc123-uc.a.run.app/.well-known/agent-card.json
```

Expected response:
```json
{
  "name": "Ariadne",
  "description": "Deterministic clinical trial matcher...",
  "url": "https://ariadne-agent-abc123-uc.a.run.app",
  "version": "1.0.0",
  "protocolVersion": "1.0.0",
  "capabilities": {
    "streaming": false,
    "pushNotifications": false
  },
  "skills": [...],
  "securitySchemes": {...},
  "security": [{"apiKey": []}]
}
```

---

## Step 2: Register at Prompt Opinion

1. Go to **https://app.promptopinion.ai**
2. Sign in or create an account
3. Navigate to **Agents** or **Marketplace** section
4. Click **Register Agent** or **Add Agent**
5. Provide:
   - **Agent Card URL:** `https://ariadne-agent-abc123-uc.a.run.app/.well-known/agent-card.json`
   - **API Key:** The value of your `ARIADNE_API_KEY` environment variable
6. Submit

Prompt Opinion will:
- Fetch your agent card to discover capabilities and security requirements
- Verify the agent is reachable by sending a test request
- Add Ariadne to the marketplace registry

---

## Step 3: Test in Prompt Opinion

1. In Prompt Opinion, navigate to a patient encounter (use a FHIR-connected workspace)
2. Select Ariadne from the agent list in the marketplace
3. Send a message: "What clinical trials is this patient eligible for?"
4. Verify:
   - The agent responds (no auth errors)
   - FHIR context is received (check logs for `FHIR_URL_FOUND`, `FHIR_TOKEN_FOUND`, `FHIR_PATIENT_FOUND`)
   - The agent queries the FHIR server successfully
   - Trials are returned with eligibility verdicts

---

## Step 4: Debug Common Issues

### "Agent not reachable"
- Verify Cloud Run service is running: `gcloud run services describe ariadne-agent --region us-central1`
- Check the agent card URL is correct (must be HTTPS)

### "Authentication failed"
- Verify the API key in Prompt Opinion matches `ARIADNE_API_KEY` in your `.env` or Cloud Run env vars
- Check `ApiKeyMiddleware` is loaded in `shared/middleware.py`
- Look for `security_rejected_missing_api_key` in logs

### "FHIR context not received"
- Verify the `fhirExtensionUri` in `app.py` matches what Prompt Opinion expects
- Default: `https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context`
- Check logs for `hook_called_fhir_not_found` — means metadata key doesn't match

### "FHIR queries fail"
- If using HAPI FHIR test server for local dev, the token value doesn't matter
- In Prompt Opinion, the FHIR token is a real bearer token injected by the platform
- Check `fhir_url` in session state matches a valid FHIR R4 endpoint

---

## Step 5: Submit for Judging

The hackathon submission requires:
1. **Published in Prompt Opinion Marketplace** — Stage 1 pass/fail
2. **Demo video** showing the agent working within Prompt Opinion — Stage 2 judging

Submit on Devpost:
1. Go to https://agents-assemble.devpost.com
2. Click "My projects" → "Start a submission"
3. Provide:
   - Project name: "Ariadne"
   - Description: Summarize the agent, link to GitHub repo
   - Video: Upload the demo video (see `demo_script.md`)
   - Prompt Opinion marketplace link: Link to Ariadne's listing

---

## Checklist

- [ ] Agent deployed to Cloud Run with HTTPS URL
- [ ] Agent Card accessible at `/.well-known/agent-card.json`
- [ ] `ARIADNE_API_KEY` set in Cloud Run environment
- [ ] Registered at `app.promptopinion.ai` with Agent Card URL + API key
- [ ] Tested in Prompt Opinion with a FHIR-connected patient
- [ ] Logs confirm `hook_called_fhir_found` on each request
- [ ] Eligibility report displays correctly in Prompt Opinion UI
- [ ] Demo video recorded showing agent inside Prompt Opinion
- [ ] Devpost submission completed

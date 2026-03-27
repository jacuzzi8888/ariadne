# Ariadne — Demo Script (3 Minutes)

---

## Video: "Ariadne — Deterministic Clinical Trial Matching"

### 0:00–0:20 — Opening

**Voiceover:**
"Finding clinical trials for patients is slow, manual, and error-prone. Ariadne automates it — and makes every eligibility decision deterministic, auditable, and transparent."

**Screen:** Show the Prompt Opinion marketplace with Ariadne listed.

---

### 0:20–1:00 — Patient Selection and FHIR Query

**Voiceover:**
"A clinician opens Prompt Opinion and selects a patient. Ariadne receives the patient's FHIR context automatically — no uploads, no manual entry."

**Screen:**
1. Prompt Opinion UI — clinician selects a patient from the encounter list
2. Clinician types: "What clinical trials is this patient eligible for?"
3. Ariadne starts working — show the agent card being fetched
4. Show the FHIR query happening (log output or progress indicator)

**Voiceover:**
"Ariadne queries the FHIR R4 server for conditions, labs, and medications — then extracts a structured patient profile using Gemini."

**Screen:** Show the extracted PatientState (age, conditions, ECOG, labs).

---

### 1:00–2:00 — Trial Search and Eligibility Evaluation

**Voiceover:**
"It searches ClinicalTrials.gov for recruiting trials matching the patient's conditions. For each candidate trial, it converts the eligibility criteria from free-text into structured rules — then evaluates every single rule in code."

**Screen:**
1. Show the candidate trials being returned (NCT IDs, titles)
2. Show criteria being parsed into structured rules
3. Show the rule engine evaluating each rule:
   - "Age >= 18 -> PASS (patient is 62)"
   - "ECOG 0-2 -> PASS (patient ECOG is 1)"
   - "No prior immunotherapy -> FAIL (patient received Pembrolizumab)"
   - "Adequate renal function -> HUMAN_REVIEW (creatinine data unavailable)"

**Voiceover:**
"LLMs read the data. Code decides eligibility. No hallucination, no guesswork."

---

### 2:00–2:40 — Results and Evidence

**Voiceover:**
"Ariadne returns a clear eligibility report with pass, fail, and needs-review verdicts — each backed by the specific patient data that determined the outcome."

**Screen:** Show the eligibility report in Prompt Opinion:
- Trial 1: LIKELY_ELIGIBLE (8/9 rules pass)
- Trial 2: LIKELY_INELIGIBLE (brain metastasis exclusion failed)
- Trial 3: NEEDS_REVIEW (missing ECOG data)

**Voiceover:**
"The clinician sees exactly why each trial matched or didn't — no black box."

---

### 2:40–3:00 — Closing

**Voiceover:**
"Ariadne. Deterministic trial matching. Built on FHIR, A2A, and the Prompt Opinion platform. LLMs read — code decides."

**Screen:** Show the Prompt Opinion marketplace listing for Ariadne, then the Devpost project page.

---

## Key Points to Hit

| Timestamp | Point |
|---|---|
| 0:10 | Prompt Opinion marketplace — agent is discoverable |
| 0:30 | FHIR context injected automatically — no manual data entry |
| 1:10 | Live ClinicalTrials.gov search — always current data |
| 1:30 | LLM converts free-text criteria to structured rules |
| 1:45 | Deterministic rule engine evaluates — never LLM |
| 2:10 | Every verdict has evidence from the patient record |
| 2:50 | Platform integration — works inside Prompt Opinion |

## Recording Tips

- Use a real patient ID from HAPI FHIR test server (e.g. `Patient/12345`)
- Pre-verify that the patient has interesting conditions and the trials are recruiting
- Keep the demo under 3:00 — judges review many videos
- Show the agent working inside Prompt Opinion, not a standalone terminal
- If Prompt Opinion integration isn't ready, record with mock A2A requests and note "integration in progress"

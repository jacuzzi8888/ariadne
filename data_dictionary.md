# Ariadne — Data Dictionary

All scalar values use SI units, UTC timestamps, and LOINC/SNOMED codes where applicable.

---

## 1. PatientState

Structured representation of a patient, extracted from FHIR R4 resources via LLM.

| Field | Type | Required | Source FHIR Resource | Notes |
|---|---|---|---|---|
| `age` | integer | yes | `Patient.birthDate` | Computed at extraction time |
| `sex` | enum(`male`,`female`,`other`,`unknown`) | yes | `Patient.gender` | |
| `conditions` | Condition[] | yes | `Condition` | Active conditions only |
| `medications` | Medication[] | yes | `MedicationStatement` | Current medications |
| `observations` | Observation[] | yes | `Observation` | Recent lab values |
| `ecog_score` | integer 0-5 | no | `Observation` (LOINC 89247-1) | If available |
| `prior_therapies` | string[] | no | `Procedure`, `MedicationStatement` | Historical treatments |
| `raw_fhir_bundle` | string | no | — | JSON string of the FHIR Bundle for evidence tracing |

---

## 2. Condition

Active diagnosis extracted from FHIR `Condition` resources.

| Field | Type | Required | Notes |
|---|---|---|---|
| `code` | string | yes | SNOMED or ICD-10 code |
| `display` | string | yes | Human-readable name |
| `system` | string | yes | Coding system URI (`http://snomed.info/sct` or `http://hl7.org/fhir/sid/icd-10`) |
| `status` | string | yes | `active`, `recurrence`, `relapse` |
| `onset_date` | string (date) | no | ISO-8601 date |

---

## 3. Medication

Current medication extracted from FHIR `MedicationStatement` resources.

| Field | Type | Required | Notes |
|---|---|---|---|
| `code` | string | yes | RxNorm or SNOMED code |
| `display` | string | yes | Medication name |
| `system` | string | yes | Coding system URI |
| `status` | string | yes | `active`, `completed`, `stopped` |
| `start_date` | string (date) | no | When medication started |

---

## 4. Observation

Lab value or clinical measurement extracted from FHIR `Observation` resources.

| Field | Type | Required | Notes |
|---|---|---|---|
| `code` | string | yes | LOINC code |
| `display` | string | yes | Test name |
| `value` | number | yes | Numeric value |
| `unit` | string | yes | UCUM unit |
| `reference_range_low` | number | no | Lower bound of normal |
| `reference_range_high` | number | no | Upper bound of normal |
| `date` | string (date) | yes | When measured |

**Key LOINC codes for trial matching:**

| LOINC | Display | Relevance |
|---|---|---|
| 6690-2 | White blood cell count | Hematologic eligibility |
| 2160-0 | Creatinine | Renal function |
| 1975-2 | Total bilirubin | Hepatic function |
| 718-7 | Hemoglobin | Anemia screening |
| 89247-1 | ECOG performance status | Functional status |

---

## 5. Trial

Clinical trial record fetched from ClinicalTrials.gov API v2.

| Field | Type | Required | Notes |
|---|---|---|---|
| `nct_id` | string | yes | NCT identifier (e.g. `NCT01234567`) |
| `title` | string | yes | Official study title |
| `status` | enum(`RECRUITING`,`ACTIVE_NOT_RECRUITING`,`COMPLETED`,…) | yes | Overall recruitment status |
| `phase` | string | no | `PHASE1`, `PHASE2`, `PHASE3`, `PHASE4`, `NA` |
| `conditions` | string[] | yes | Study conditions/indications |
| `interventions` | string[] | no | Study interventions |
| `sponsor` | string | no | Lead sponsor name |
| `url` | string | yes | `https://clinicaltrials.gov/study/{nct_id}` |
| `inclusion_criteria` | Criterion[] | yes | Parsed from `eligibility.criteria` |
| `exclusion_criteria` | Criterion[] | yes | Parsed from `eligibility.criteria` |
| `raw_criteria_text` | string | no | Original free-text eligibility criteria |

---

## 6. Criterion

One eligibility line from a trial's criteria, parsed from free-text by the LLM.

| Field | Type | Required | Notes |
|---|---|---|---|
| `index` | integer | yes | Original line number |
| `text` | string | yes | Free-text description |
| `structured_rules` | Rule[] | yes | Deterministic rules extracted by LLM |
| `category` | enum(`INCLUSION`,`EXCLUSION`) | yes | Criterion type |

---

## 7. Rule

Single deterministic test derived from a criterion by the LLM.

| Field | Type | Required | Notes |
|---|---|---|---|
| `field` | string | yes | Path into `PatientState` (e.g. `age`, `conditions[?].code`) |
| `operator` | enum(`gte`,`lte`,`gt`,`lt`,`eq`,`neq`,`in`,`not_in`,`exists`,`not_exists`) | yes | Comparison operator |
| `value` | any | no | Comparison value (omitted for `exists`/`not_exists`) |
| `negated` | boolean | no | `true` if the rule inverts (e.g. "no prior immunotherapy") |

---

## 8. Verdict

Result of evaluating one rule against the patient's data.

| Field | Type | Required | Notes |
|---|---|---|---|
| `rule_index` | integer | yes | Index within the criterion's `structured_rules` |
| `criterion_index` | integer | yes | Index within the trial's criteria list |
| `result` | enum(`PASS`,`FAIL`,`HUMAN_REVIEW`) | yes | Deterministic outcome |
| `evidence` | EvidenceSpan[] | yes | What in the patient record supported the verdict |
| `explanation` | string | yes | Plain-English explanation |

---

## 9. EvidenceSpan

A pointer to the piece of patient data that contributed to a verdict.

| Field | Type | Required | Notes |
|---|---|---|---|
| `source` | string | yes | `Patient`, `Condition`, `Observation`, `MedicationStatement` |
| `field` | string | yes | Field name within the source (e.g. `birthDate`, `valueQuantity.value`) |
| `value` | any | yes | Actual value found |
| `rule` | string | yes | The rule that matched against this value |

---

## 10. EvaluationResult

The final output returned by the agent for one trial.

| Field | Type | Required | Notes |
|---|---|---|---|
| `trial` | Trial | yes | The trial evaluated |
| `verdicts` | Verdict[] | yes | One verdict per rule |
| `overall` | enum(`LIKELY_ELIGIBLE`,`LIKELY_INELIGIBLE`,`NEEDS_REVIEW`) | yes | Aggregate result |
| `pass_count` | integer | yes | Number of rules passed |
| `fail_count` | integer | yes | Number of rules failed |
| `review_count` | integer | yes | Number of rules needing human review |

**Aggregation logic:**
- `LIKELY_ELIGIBLE` — all rules pass (no failures, no reviews)
- `LIKELY_INELIGIBLE` — any mandatory rule fails
- `NEEDS_REVIEW` — no failures but some rules could not be fully evaluated

---

## 11. AgentState (ADK Session State)

Internal state managed by the ADK `beforeModelCallback` and tools. Not exposed to the caller.

| Key | Type | Set By | Notes |
|---|---|---|---|
| `fhir_url` | string | `extract_fhir_context` | FHIR R4 base URL from A2A metadata |
| `fhir_token` | string | `extract_fhir_context` | Bearer token from A2A metadata |
| `patient_id` | string | `extract_fhir_context` | Patient ID from A2A metadata |
| `patient_state` | PatientState | `query_patient_record` | Extracted patient data |
| `candidate_trials` | Trial[] | `match_clinical_trials` | Trials from ClinicalTrials.gov |
| `evaluation_results` | EvaluationResult[] | `evaluate_eligibility` | Final verdicts |

---

## FHIR Resource → PatientState Mapping

| FHIR Resource | PatientState Field | Extraction Logic |
|---|---|---|
| `Patient.birthDate` | `age` | `current_year - birth_year` |
| `Patient.gender` | `sex` | Direct mapping |
| `Condition` (status=active) | `conditions[]` | Map `code.coding[0]` |
| `MedicationStatement` (status=active) | `medications[]` | Map `medication.codeableConcept.coding[0]` |
| `Observation` (category=laboratory) | `observations[]` | Map `code`, `valueQuantity`, `referenceRange` |
| `Observation` (code=89247-1) | `ecog_score` | Map `valueInteger` |
| `Procedure` + `MedicationStatement` (historical) | `prior_therapies[]` | Concatenate display names |

---

## Data Sources

| Source | Format | Auth | Notes |
|---|---|---|---|
| FHIR R4 Server | JSON FHIR resources | Bearer token (from Prompt Opinion) | Patient, Condition, Observation, MedicationStatement |
| ClinicalTrials.gov API v2 | JSON | None | `/v2/studies` endpoint with query parameters |
| Gemini 3 Flash | LLM extraction | Google API Key | PatientState extraction + criteria → rules conversion |

# Threat Model (Pragmatic)

## Assets
- Synthetic patient PDFs
- Extracted PatientState JSON
- Trial dataset
- Evaluation results

## Threats
- Prompt injection via PDF content
- Data leakage via logs
- Incorrect rule interpretation

## Mitigations
- Strip or ignore instructions embedded in PDFs.
- No raw text in logs.
- Deterministic rule evaluation only.

## Residual Risks
- Manual rule curation errors
- Missing data leading to false negatives

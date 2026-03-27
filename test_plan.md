# Ariadne Test Plan

## Unit Tests
- Rule operator evaluation (`>=`, `<=`, `between`, etc.).
- Unit normalization conversions.
- Synonym table matching.

## Integration Tests
- PDF ingestion to `PatientState`.
- Retrieval output formatting.
- Evaluation run + streaming lifecycle.

## End-to-End Tests
- Full demo flow for 3 synthetic patients.

## Demo Rehearsal Checklist
- Marketplace listing loads and agent launches.
- Upload -> extract -> retrieve -> evaluate completes.
- Streaming UI renders verdicts in order.
- Demo video recording matches live flow.

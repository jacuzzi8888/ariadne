#!/usr/bin/env bash
# Ariadne — Agent Card & A2A smoke test
#
# Usage:
#   1. Start the agent:  uvicorn ariadne.app:a2a_app --port 8001
#   2. Run this script:  bash scripts/test_agent_card.sh

set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8001}"
API_KEY="${API_KEY:-ariadne-dev-key-2026}"

echo "=== Ariadne Smoke Test ==="
echo ""

# --- Test 1: Health check ---
echo "[Test 1] Health check..."
curl -sf "${BASE_URL}/health" | python -m json.tool
echo "PASS"
echo ""

# --- Test 2: Agent Card ---
echo "[Test 2] Agent Card..."
curl -sf "${BASE_URL}/.well-known/agent-card.json" | python -m json.tool
echo "PASS"
echo ""

# --- Test 3: Missing API key (should return 401) ---
echo "[Test 3] Missing API key (expect 401)..."
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "${BASE_URL}/" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":"t3","method":"message/send","params":{"message":{"role":"user","parts":[{"kind":"text","text":"hello"}]}}}')
if [ "$HTTP_CODE" = "401" ]; then
  echo "PASS (got 401)"
else
  echo "FAIL (got ${HTTP_CODE}, expected 401)"
fi
echo ""

# --- Test 4: Invalid API key (should return 403) ---
echo "[Test 4] Invalid API key (expect 403)..."
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "${BASE_URL}/" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: wrong-key" \
  -d '{"jsonrpc":"2.0","id":"t4","method":"message/send","params":{"message":{"role":"user","parts":[{"kind":"text","text":"hello"}]}}}')
if [ "$HTTP_CODE" = "403" ]; then
  echo "PASS (got 403)"
else
  echo "FAIL (got ${HTTP_CODE}, expected 403)"
fi
echo ""

# --- Test 5: A2A message with FHIR context (HAPI test server) ---
echo "[Test 5] A2A message with mock FHIR context..."
curl -sf -X POST "${BASE_URL}/" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: ${API_KEY}" \
  -d '{
    "jsonrpc": "2.0",
    "id": "t5",
    "method": "message/send",
    "params": {
      "message": {
        "role": "user",
        "parts": [{"kind": "text", "text": "What clinical trials is this patient eligible for?"}],
        "metadata": {
          "https://ariadne.promptopinion.ai/schemas/a2a/v1/fhir-context": {
            "fhirUrl": "http://hapi.fhir.org/baseR4",
            "fhirToken": "test-token-not-validated",
            "patientId": "12345"
          }
        }
      }
    }
  }' | python -m json.tool
echo "=== Smoke test complete ==="

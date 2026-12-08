#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${HEILKOM_BASE_URL:-http://localhost:${HEILKOM_HTTP_PORT:-8000}}"
ISSUER="${HEILKOM_JWT_ISSUER:-heilkom}"
AUDIENCE="${HEILKOM_JWT_AUDIENCE:-heilkom-api}"
PRIVATE_JWK_PATH="${HEILKOM_PRIVATE_JWK_PATH:-}"

if [[ -z "$PRIVATE_JWK_PATH" ]]; then
  echo "HEILKOM_PRIVATE_JWK_PATH is required" >&2
  exit 1
fi

if [[ ! -f "$PRIVATE_JWK_PATH" ]]; then
  echo "Private JWK file not found: $PRIVATE_JWK_PATH" >&2
  exit 1
fi

HP_TOKEN=$(PYTHONPATH=src python3 -m heilkom.token_cli \
  --mode RS256 \
  --private-jwk-path "$PRIVATE_JWK_PATH" \
  --tenant tenantA \
  --actor hpA \
  --role PRACTITIONER \
  --purpose treatment \
  --issuer "$ISSUER" \
  --audience "$AUDIENCE")

ADMIN_TOKEN=$(PYTHONPATH=src python3 -m heilkom.token_cli \
  --mode RS256 \
  --private-jwk-path "$PRIVATE_JWK_PATH" \
  --tenant tenantA \
  --actor adminA \
  --role PRACTICE_ADMIN \
  --purpose compliance \
  --issuer "$ISSUER" \
  --audience "$AUDIENCE")

SUFFIX="$(date +%s)"
CONVERSATION_ID="conv-e2e-${SUFFIX}"
MESSAGE_ID="msg-e2e-${SUFFIX}"
PATIENT_ID="patient-e2e-${SUFFIX}"

echo "[1/5] health"
curl -fsS "${BASE_URL}/health" >/dev/null

echo "[2/5] create conversation"
CREATE_RESPONSE=$(curl -fsS -X POST "${BASE_URL}/v1/conversations" \
  -H "Authorization: Bearer ${HP_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d "{\"conversationId\":\"${CONVERSATION_ID}\",\"patientId\":\"${PATIENT_ID}\"}")
echo "$CREATE_RESPONSE"

echo "[3/5] add message"
MESSAGE_RESPONSE=$(curl -fsS -X POST "${BASE_URL}/v1/conversations/${CONVERSATION_ID}/messages" \
  -H "Authorization: Bearer ${HP_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d "{\"messageId\":\"${MESSAGE_ID}\",\"body\":\"e2e smoke message\"}")
echo "$MESSAGE_RESPONSE"

echo "[4/5] classify conversation"
CLASSIFY_RESPONSE=$(curl -fsS -X POST "${BASE_URL}/v1/conversations/${CONVERSATION_ID}/classify" \
  -H "Authorization: Bearer ${HP_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"classification":"NON_RECORD","reason":"smoke_test"}')
echo "$CLASSIFY_RESPONSE"

echo "[5/5] list retention tasks"
TASKS_RESPONSE=$(curl -fsS "${BASE_URL}/v1/retention/tasks" \
  -H "Authorization: Bearer ${ADMIN_TOKEN}")
echo "$TASKS_RESPONSE"

echo "E2E smoke test successful against ${BASE_URL}"

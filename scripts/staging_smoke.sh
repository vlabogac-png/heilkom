#!/usr/bin/env bash
set -euo pipefail

# Basic smoke checks against a deployed environment.
# Required env:
#   HEILKOM_SMOKE_BASE_URL (e.g. https://staging.heilkom.example)
# Optional env:
#   HEILKOM_SMOKE_BEARER
#   HEILKOM_SMOKE_EMAIL
#   HEILKOM_SMOKE_PASSWORD
#   HEILKOM_SMOKE_OTP

BASE_URL="${HEILKOM_SMOKE_BASE_URL:-}"
BEARER="${HEILKOM_SMOKE_BEARER:-}"
SMOKE_EMAIL="${HEILKOM_SMOKE_EMAIL:-}"
SMOKE_PASSWORD="${HEILKOM_SMOKE_PASSWORD:-}"
SMOKE_OTP="${HEILKOM_SMOKE_OTP:-}"
INSECURE_TLS="${HEILKOM_SMOKE_INSECURE_TLS:-false}"

if [[ -z "${BASE_URL}" ]]; then
  echo "error: HEILKOM_SMOKE_BASE_URL is required" >&2
  exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "error: curl is required" >&2
  exit 1
fi

CURL_ARGS=(-fsS)
if [[ "${INSECURE_TLS}" == "true" ]]; then
  CURL_ARGS=(-kfsS)
fi

echo "[smoke] GET /health"
HEALTH_JSON="$(curl "${CURL_ARGS[@]}" "${BASE_URL}/health")"
python3 - <<'PY' "${HEALTH_JSON}"
import json
import sys
payload = json.loads(sys.argv[1])
assert payload.get("data", {}).get("status") == "ok", payload
print("health ok")
PY

echo "[smoke] GET /metrics"
METRICS_TEXT="$(curl "${CURL_ARGS[@]}" "${BASE_URL}/metrics")"
if ! grep -q "heilkom_http_requests_total" <<<"${METRICS_TEXT}"; then
  echo "error: metrics payload missing heilkom_http_requests_total" >&2
  exit 1
fi

if [[ -n "${BEARER}" ]]; then
  echo "[smoke] GET /v1/conversations with bearer"
  curl "${CURL_ARGS[@]}" -H "Authorization: Bearer ${BEARER}" "${BASE_URL}/v1/conversations?limit=1" >/dev/null
fi

if [[ -n "${SMOKE_EMAIL}" && -n "${SMOKE_PASSWORD}" ]]; then
  echo "[smoke] POST /v1/auth/login"
  LOGIN_JSON="$(curl "${CURL_ARGS[@]}" -X POST "${BASE_URL}/v1/auth/login" -H "Content-Type: application/json" -d "{\"email\":\"${SMOKE_EMAIL}\",\"password\":\"${SMOKE_PASSWORD}\"}")"
  python3 - <<'PY' "${LOGIN_JSON}"
import json
import sys
payload = json.loads(sys.argv[1])
assert "data" in payload, payload
print("login start ok")
PY

  if [[ -n "${SMOKE_OTP}" ]]; then
    echo "[smoke] POST /v1/auth/verify-code"
    VERIFY_JSON="$(curl "${CURL_ARGS[@]}" -X POST "${BASE_URL}/v1/auth/verify-code" -H "Content-Type: application/json" -d "{\"email\":\"${SMOKE_EMAIL}\",\"code\":\"${SMOKE_OTP}\"}")"
    TOKEN="$(python3 - <<'PY' "${VERIFY_JSON}"
import json
import sys
payload = json.loads(sys.argv[1])
token = payload.get("data", {}).get("accessToken", "")
print(token)
PY
)"
    if [[ -z "${TOKEN}" ]]; then
      echo "error: verify-code did not return access token" >&2
      exit 1
    fi
    echo "[smoke] GET /v1/conversations with OTP token"
    curl "${CURL_ARGS[@]}" -H "Authorization: Bearer ${TOKEN}" "${BASE_URL}/v1/conversations?limit=1" >/dev/null
  fi
fi

echo "[smoke] OK"

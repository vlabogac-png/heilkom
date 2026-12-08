#!/usr/bin/env bash
set -euo pipefail

# Restores a gzipped SQL backup into a temporary database and runs a minimal sanity check.
# Required env:
#   RESTORE_ADMIN_URL   e.g. postgresql://heilkom:***@db.example:5432/postgres
#   BACKUP_FILE         e.g. /tmp/backup-20260218.sql.gz
# Optional:
#   RESTORE_TEST_PREFIX default: heilkom_restore_smoke

RESTORE_ADMIN_URL="${RESTORE_ADMIN_URL:-}"
BACKUP_FILE="${BACKUP_FILE:-}"
RESTORE_TEST_PREFIX="${RESTORE_TEST_PREFIX:-heilkom_restore_smoke}"

if [[ -z "${RESTORE_ADMIN_URL}" ]]; then
  echo "error: RESTORE_ADMIN_URL is required" >&2
  exit 1
fi

if [[ -z "${BACKUP_FILE}" || ! -f "${BACKUP_FILE}" ]]; then
  echo "error: BACKUP_FILE must point to an existing .sql.gz file" >&2
  exit 1
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "error: psql is required" >&2
  exit 1
fi

if ! command -v gunzip >/dev/null 2>&1; then
  echo "error: gunzip is required" >&2
  exit 1
fi

TEST_DB="${RESTORE_TEST_PREFIX}_$(date +%Y%m%d%H%M%S)"
echo "[restore-smoke] using temporary database: ${TEST_DB}"

cleanup() {
  psql "${RESTORE_ADMIN_URL}" -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS \"${TEST_DB}\";" >/dev/null 2>&1 || true
}
trap cleanup EXIT

psql "${RESTORE_ADMIN_URL}" -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${TEST_DB}\";"
gunzip -c "${BACKUP_FILE}" | psql "${RESTORE_ADMIN_URL}" -d "${TEST_DB}" -v ON_ERROR_STOP=1 >/dev/null

CHECK_COUNT="$(psql "${RESTORE_ADMIN_URL}" -d "${TEST_DB}" -t -A -c "SELECT COUNT(*) FROM schema_migrations;")"
if [[ -z "${CHECK_COUNT}" ]]; then
  echo "error: restore check failed; schema_migrations query returned empty result" >&2
  exit 1
fi

echo "[restore-smoke] schema_migrations rows: ${CHECK_COUNT}"
echo "[restore-smoke] OK"

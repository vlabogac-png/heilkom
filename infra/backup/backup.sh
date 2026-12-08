#!/bin/sh
set -eu

BACKUP_DIR="${HEILKOM_BACKUP_DIR:-/backups}"
INTERVAL_SECONDS="${HEILKOM_BACKUP_INTERVAL_SECONDS:-86400}"
RETENTION_DAYS="${HEILKOM_BACKUP_RETENTION_DAYS:-14}"
HEILKOM_ENV="${HEILKOM_ENV:-development}"
HEILKOM_DATA_AT_REST_MODE="${HEILKOM_DATA_AT_REST_MODE:-}"
HEILKOM_BACKUP_DIR_ENCRYPTED="${HEILKOM_BACKUP_DIR_ENCRYPTED:-false}"
POSTGRES_HOST="${POSTGRES_HOST:-db}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-heilkom}"
POSTGRES_USER="${POSTGRES_USER:-heilkom}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-heilkom_dev_only_change_me}"
S3_BUCKET="${HEILKOM_BACKUP_S3_BUCKET:-}"
S3_PREFIX="${HEILKOM_BACKUP_S3_PREFIX:-}"
S3_SSE="${HEILKOM_BACKUP_S3_SSE:-AES256}"

export PGPASSWORD="${POSTGRES_PASSWORD}"

mkdir -p "${BACKUP_DIR}"

log() {
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"
}

if [ "${HEILKOM_ENV}" = "production" ]; then
  case "${HEILKOM_DATA_AT_REST_MODE}" in
    volume_encrypted|managed_tde) ;;
    *)
      log "fatal: HEILKOM_DATA_AT_REST_MODE must be 'volume_encrypted' or 'managed_tde' in production"
      exit 1
      ;;
  esac

  if [ -z "${S3_BUCKET}" ] && [ "${HEILKOM_BACKUP_DIR_ENCRYPTED}" != "true" ]; then
    log "fatal: local backup dir must be encrypted in production (set HEILKOM_BACKUP_DIR_ENCRYPTED=true)"
    exit 1
  fi
fi

backup_once() {
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  filename="${POSTGRES_DB}_${stamp}.sql.gz"
  tmp_path="${BACKUP_DIR}/${filename}.tmp"
  final_path="${BACKUP_DIR}/${filename}"

  log "backup start db=${POSTGRES_DB} host=${POSTGRES_HOST}"
  pg_dump \
    --host="${POSTGRES_HOST}" \
    --port="${POSTGRES_PORT}" \
    --username="${POSTGRES_USER}" \
    --dbname="${POSTGRES_DB}" \
    | gzip -c > "${tmp_path}"

  gzip -t "${tmp_path}"
  mv "${tmp_path}" "${final_path}"
  log "backup written path=${final_path}"

  if [ -n "${S3_BUCKET}" ]; then
    key="${filename}"
    if [ -n "${S3_PREFIX}" ]; then
      key="${S3_PREFIX%/}/${filename}"
    fi
    log "backup upload start s3://$S3_BUCKET/$key"
    if [ -n "${S3_SSE}" ]; then
      aws s3 cp "${final_path}" "s3://${S3_BUCKET}/${key}" --sse "${S3_SSE}"
    else
      aws s3 cp "${final_path}" "s3://${S3_BUCKET}/${key}"
    fi
    log "backup upload complete s3://$S3_BUCKET/$key"
  fi

  if [ "${RETENTION_DAYS}" -ge 0 ] 2>/dev/null; then
    find "${BACKUP_DIR}" -type f -name '*.sql.gz' -mtime "+${RETENTION_DAYS}" -delete
  fi
}

while true; do
  if ! backup_once; then
    log "backup failed"
  fi
  log "sleeping seconds=${INTERVAL_SECONDS}"
  sleep "${INTERVAL_SECONDS}"
done

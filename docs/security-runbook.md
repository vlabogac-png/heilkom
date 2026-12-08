# Security Runbook (v1)

Hinweis: Fuer die aktuelle, ausfuehrlichere Dokumentation siehe:

- `docs/03_SICHERHEIT.md`
- `docs/04_DSGVO.md`

This repository implements application-level controls for tenant isolation, retention, legal hold, and auditable actions.

## Implemented in code

- Mandatory JWT bearer authentication for `/v1/*` endpoints.
- Two auth modes:
  - `HS256` using shared secret.
  - `RS256` using JWKS (`HEILKOM_JWKS_PATH` or `HEILKOM_JWKS_URL`) with `kid` selection.
- Required token claims: `tid`, `aid|sub`, `role`, `purpose`, `exp`.
- Optional issuer/audience enforcement via env (`HEILKOM_JWT_ISSUER`, `HEILKOM_JWT_AUDIENCE`).
- JWKS refresh support (`HEILKOM_JWKS_REFRESH_SECONDS`) and forced reload on unknown `kid` to support key rotation.
- Database runtime supports SQLite and PostgreSQL.
- Role-based and purpose-based access control checks before data access.
- Tenant-scoped SQL queries only.
- Read APIs for conversations/messages are cursor-paginated and tenant-scoped.
- Manual retention trigger (`POST /v1/retention/run`) is RBAC-protected and tenant-scoped.
- Attachment/object `storage_key` values are validated and must be prefixed with `<tenantId>/`.
- Best-effort in-memory rate limiting for DoS-vector endpoints (HTTP + WS handshake).
- Dedicated stricter rate limit for auth/public-auth endpoints (credential/OTP abuse mitigation).
- Proxy-aware client IP extraction for rate limiting (trusted proxy header parsing).
- WebSocket idle timeout to prevent stale connections.
- Production guard: API startup fails when `HEILKOM_ENV=production` and `HEILKOM_DEV_TOKEN_LOGIN=true`.
- Production guard: API startup fails when `HEILKOM_ENV=production` and `HEILKOM_ALLOW_HEADER_AUTH=true`.
- Production guard: API/Worker startup fails when data-at-rest mode is not explicitly declared.
- Optional HTTPS guard (`HEILKOM_REQUIRE_HTTPS`, in production default aktiv):
  - blocks insecure `/v1/*` requests with `https_required`.
  - rejects insecure WebSocket handshakes.
- Retention worker rules:
  - `UNCLASSIFIED` is never auto-deleted.
  - `NON_RECORD` deleted after configured retention period.
  - `LEGAL_HOLD` blocks deletion.
- Retention worker also cleans up used/expired WS tickets to avoid unbounded growth.
- Scheduled account deletions are executed by worker (anonymize + disable access), unless blocked by legal hold.
- Open retention reminder/breach tasks are closed automatically once a conversation is classified.
- Hash-chained append-only audit events.
- Audit metadata avoids plaintext patient email (stores a short hash instead).
- Same-origin web delivery via reverse proxy for UI + API under one origin.
- Branding logo upload accepts only PNG/WebP (SVG disabled to prevent stored script injection).

## Required infrastructure controls before production

- TLS 1.3 at edge and mTLS for internal service-to-service traffic.
- Encryption at rest for DB and object storage with managed key rotation.
- Egress allowlist policy (deny by default).
- Malware scanning service for uploaded objects.
- Secret manager for credentials and keys.
- SIEM forwarding and incident workflow for 72-hour breach reporting.

## Operational checks

- Daily (or better: continuous) retention worker schedule and monitoring.
- Weekly audit chain integrity verification.
- Quarterly restore drills and key rotation tests.
- JWT key rotation with overlapping key window in JWKS.
- PostgreSQL patching, backup verification, and least-privilege DB roles.

## Backup baseline for production readiness

Minimum (implemented in Compose):

- dedicated `backup` service running periodic `pg_dump` + gzip
- local retention cleanup
- optional S3 offsite upload

Recommended:

- daily restore smoke-test from latest backup
- monitoring/alerting for backup failures
- move from daily dump-only to WAL/PITR in a later hardening phase

## Managed SaaS controls (v1 launch)

For managed SaaS operation (DE market, AWS EU):

- Dedicated staging/prod environments with separate secrets.
- Edge TLS enforced (ACM + ALB) and app-side HTTPS guard active in production.
- Deployment pipeline requires CI quality gate and staging smoke gate before release publish.
- Operational metrics (`/metrics`) and structured logs are part of release readiness.
- Onboarding and support process is standardized via:
  - `docs/11_ONBOARDING_RUNBOOK.md`
  - `docs/12_SUPPORT_SLA.md`

# HeilKom v1 (Reference Implementation)

Security-focused backend reference for a DSGVO-compliant communication workflow:

- Unclassified communication is never auto-deleted.
- Mandatory conversation classification for retention handling.
- `RECORD_RELEVANT` keeps data for 10 years.
- `NON_RECORD` keeps data for 1095 days.
- `LEGAL_HOLD` blocks retention deletion.
- Per-tenant audit hash chain for tamper detection.

## Dokumentation (DE)

Start hier:

- `docs/README.md` (Index)
- `docs/01_SCHNELLSTART.md` (lokal testen)
- `docs/03_SICHERHEIT.md` (Security-Kontrollen)
- `docs/04_DSGVO.md` (Retention/DSAR/Datenschutz)
- `docs/09_RELEASE_RC.md` (RC-Gates und Release-Runbook)

## Projektstruktur

```text
HeilKom/
├─ src/heilkom/                 # Backend application code (API, ASGI/WS, service, auth, DB)
├─ tests/                       # Backend test suite (unit + integration)
├─ frontend/                    # React + TypeScript + Vite app
│  ├─ src/
│  │  ├─ api/                   # API client
│  │  ├─ app/                   # App shell/router/global styles
│  │  ├─ auth/                  # Auth/OIDC/session helpers
│  │  ├─ components/            # UI components (shadcn-style primitives + guards)
│  │  ├─ pages/                 # Page-level views
│  │  ├─ types/                 # Frontend domain types
│  │  ├─ utils/                 # Utility helpers + tests
│  │  └─ test/                  # Frontend test setup
│  └─ e2e/                      # Playwright E2E tests
├─ config/                      # Static config (e.g. JWKS)
├─ infra/nginx/                 # Nginx config for same-origin web/API/WS
├─ scripts/                     # Helper scripts (e2e smoke, etc.)
├─ docker-compose.yml           # Local stack (db, api, worker, web)
├─ Dockerfile                   # Backend image
├─ Dockerfile.web               # Frontend web image
└─ pyproject.toml               # Python project and dependencies
```

## API endpoints

- `GET /health`
- `GET /v1/auth/config` (public)
- `GET /v1/conversations?limit=50&cursor=...&patientId=...&classification=...`
- `GET /v1/conversations/{id}`
- `POST /v1/conversations`
- `GET /v1/conversations/{id}/messages?limit=100&cursor=...`
- `POST /v1/conversations/{id}/messages`
- `POST /v1/conversations/{id}/classify`
- `POST /v1/messages/{id}/promote-to-record`
- `POST /v1/conversations/{id}/legal-hold`
- `POST /v1/ws/session`
- `GET /ws?ticket=...`
- `POST /v1/invitations`
- `GET /v1/invitations?status=OPEN|EXPIRED|REVOKED`
- `POST /v1/invitations/{id}/revoke`
- `GET /v1/retention/tasks`
- `POST /v1/retention/run`
- `GET /v1/privacy/export?patientId=...`

Notes:

- `POST /v1/retention/run` requires role `PRACTICE_ADMIN` or `DPO_AUDITOR` with purpose `compliance`.
- Manual retention runs from API are tenant-scoped to the caller tenant.
- Global retention runs are intended for the internal worker process.
- `storageKeys` in message payloads must be tenant-scoped (`<tenantId>/...`).
- Read endpoints are tenant-isolated and support cursor-based pagination.

## Database backends

The runtime supports:

- SQLite (`HEILKOM_DB_PATH`, default `heilkom.db`)
- PostgreSQL (`HEILKOM_DATABASE_URL`, requires `psycopg[binary]`)

If `HEILKOM_DATABASE_URL` is set, it takes precedence over `HEILKOM_DB_PATH`.

## Authentication modes

All `/v1/*` endpoints require a Bearer JWT except `GET /v1/auth/config`.

### `HS256` mode (default)

Required env:

- `HEILKOM_AUTH_MODE=HS256`
- `HEILKOM_JWT_SECRET` (required, min 32 chars)

Optional env:

- `HEILKOM_JWT_ISSUER`
- `HEILKOM_JWT_AUDIENCE`
- `HEILKOM_AUTH_PROVIDER=local` (for local email/password + OTP login)
- `HEILKOM_BOOTSTRAP_EMAIL`, `HEILKOM_BOOTSTRAP_PASSWORD`
- `HEILKOM_BOOTSTRAP_TENANT_ID`, `HEILKOM_BOOTSTRAP_ACTOR_ID`
- `HEILKOM_BOOTSTRAP_ROLE`, `HEILKOM_BOOTSTRAP_PURPOSE`
- `HEILKOM_DEV_EXPOSE_OTP` (dev helper, exposes OTP in login response/UI)

### `RS256` mode (OIDC/JWKS style)

Required env:

- `HEILKOM_AUTH_MODE=RS256`
- One of: `HEILKOM_JWKS_PATH` or `HEILKOM_JWKS_URL`

Optional env:

- `HEILKOM_JWT_ISSUER`
- `HEILKOM_JWT_AUDIENCE`
- `HEILKOM_JWKS_REFRESH_SECONDS` (default `300`)
- `HEILKOM_AUTH_PROVIDER` (default `keycloak`)
- `HEILKOM_OIDC_ISSUER`
- `HEILKOM_OIDC_CLIENT_ID`
- `HEILKOM_OIDC_AUDIENCE`
- `HEILKOM_OIDC_SCOPES`
- `HEILKOM_OIDC_REDIRECT_URI`
- `HEILKOM_OIDC_LOGOUT_REDIRECT_URI`
- `HEILKOM_DEV_TOKEN_LOGIN` (dev fallback switch)

WebSocket sessions:

- Client calls `POST /v1/ws/session` with JWT.
- Server returns short-lived single-use ticket.
- Client opens `GET /ws?ticket=...` for realtime events.

Supported claim mapping:

- `tid` -> tenant id
- `aid` or `sub` -> actor id
- `role` -> actor role
- `purpose` -> access purpose
- `exp` -> expiration (required)

## Run tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Frontend MVP (React + TypeScript + Vite + Tailwind + shadcn/ui)

The repository includes a role-based frontend in `frontend/`:

- Local email/password login with OTP code verification
- Optional OIDC login (Keycloak) plus dev token login fallback
- Chat view with WebSocket realtime and polling fallback (10 seconds)
- Attachment upload/download (images + PDF)
- Conversation classification + promote-to-record + legal-hold controls
- Compliance views for retention tasks and DSAR export
- Practitioner invite management (`/app/patients`)

For local development without OIDC, configure a bootstrap user via
`HEILKOM_BOOTSTRAP_EMAIL` + `HEILKOM_BOOTSTRAP_PASSWORD` and use `/login`.
If needed, use the dev token flow at `http://localhost:8080/login-token`.

### Run frontend locally

```bash
cd frontend
npm install
npm run dev
```

Vite proxy forwards `/v1` and `/health` to `http://127.0.0.1:18000` by default.
Use `HEILKOM_DEV_API_URL` to override the backend target.
Vite proxy forwards `/ws` to the backend WebSocket endpoint.

### Frontend tests

```bash
cd frontend
npm run test:run
```

### Frontend E2E

```bash
cd frontend
npm run e2e
```

## CI/CD Workflows

- `.github/workflows/ci.yml`  
  Pflicht-Gates: backend-tests, backend-quality, security-smoke, frontend-typecheck, frontend-tests, frontend-build.
- `.github/workflows/e2e.yml`  
  Nightly + manual Playwright E2E.
- `.github/workflows/release.yml`  
  Tag (`v*`) erstellt Backend/Frontend Artifacts und publiziert GitHub Release.

## Run local server (SQLite + HS256)

```bash
export HEILKOM_DB_PATH='heilkom.db'
export HEILKOM_AUTH_MODE='HS256'
export HEILKOM_JWT_SECRET='replace-with-very-long-secret-at-least-32-chars'
export HEILKOM_JWT_ISSUER='heilkom'
export HEILKOM_JWT_AUDIENCE='heilkom-api'
PYTHONPATH=src python3 -m heilkom.server
```

## Run local server (PostgreSQL + RS256)

```bash
export HEILKOM_DATABASE_URL='postgresql://heilkom:heilkom_dev_only_change_me@localhost:5432/heilkom'
export HEILKOM_AUTH_MODE='RS256'
export HEILKOM_JWT_ISSUER='heilkom'
export HEILKOM_JWT_AUDIENCE='heilkom-api'
export HEILKOM_JWKS_PATH='/absolute/path/to/jwks.public.json'
PYTHONPATH=src python3 -m heilkom.server
```

## Mint a dev token

### HS256 token

```bash
export HEILKOM_JWT_SECRET='replace-with-very-long-secret-at-least-32-chars'
PYTHONPATH=src python3 -m heilkom.token_cli \
  --mode HS256 \
  --tenant tenantA \
  --actor hpA \
  --role PRACTITIONER \
  --purpose treatment
```

### RS256 token

```bash
PYTHONPATH=src python3 -m heilkom.token_cli \
  --mode RS256 \
  --private-jwk-path /absolute/path/to/private.rsa.jwk.json \
  --tenant tenantA \
  --actor hpA \
  --role PRACTITIONER \
  --purpose treatment
```

### RS256 quickstart token for `.env.e2e.rs256` (localhost)

Create a temporary private dev JWK that matches `config/jwks.public.json`:

```bash
cat >/tmp/heilkom_k1.private.jwk.json <<'EOF'
{"kty":"RSA","kid":"k1","n":"paO_571NMwFw85S2PEJ8a9Ta8M5q1ZeqvQey6nM_YjVeQWtS30PotlndqwdTVQe6tpG8EJXAGoe8UylurjnAMLjyX9glhc4qteTZL00QDjkO3nx1RnCGFV-gEcwUMBBLraahfjDZLU7aoauQXp7SrzhnVseuV1P1k-j6NnTm29E","e":"AQAB","d":"iK99ED3Nc9avn8HLNCTlSZKH7YlY7dNPaNfuk7vwxRknI7Lt2yHN6pRz8MuFv7g2IqxWVhVNRldWWAXruMgdSINXn5C-e4ZzXsaEGfAlpVbXtoG9FIW97lG4jtMyfu3ZdAd38bwCevysNOJIUt-Dfb6270q1MAzjC-ytWD4Bb7U"}
EOF
```

Generate tokens:

```bash
# Practitioner (chat/treatment)
PYTHONPATH=src python3 -m heilkom.token_cli \
  --mode RS256 \
  --private-jwk-path /tmp/heilkom_k1.private.jwk.json \
  --tenant tenantA \
  --actor hpA \
  --role PRACTITIONER \
  --purpose treatment \
  --issuer heilkom \
  --audience heilkom-api

# Practice admin (compliance)
PYTHONPATH=src python3 -m heilkom.token_cli \
  --mode RS256 \
  --private-jwk-path /tmp/heilkom_k1.private.jwk.json \
  --tenant tenantA \
  --actor adminA \
  --role PRACTICE_ADMIN \
  --purpose compliance \
  --issuer heilkom \
  --audience heilkom-api

# Patient (own conversation only)
PYTHONPATH=src python3 -m heilkom.token_cli \
  --mode RS256 \
  --private-jwk-path /tmp/heilkom_k1.private.jwk.json \
  --tenant tenantA \
  --actor patientA \
  --role PATIENT \
  --purpose treatment \
  --issuer heilkom \
  --audience heilkom-api
```

Paste the token value into `http://localhost:8080/login-token` without `Bearer ` prefix.

## Run Docker Compose

### SQLite + HS256

```bash
export HEILKOM_AUTH_MODE='HS256'
export HEILKOM_JWT_SECRET='replace-with-very-long-secret-at-least-32-chars'
export HEILKOM_HTTP_PORT='8000'
docker compose up --build
```

### PostgreSQL + RS256

```bash
export HEILKOM_DATABASE_URL='postgresql://heilkom:heilkom_dev_only_change_me@db:5432/heilkom'
export HEILKOM_AUTH_MODE='RS256'
export HEILKOM_JWKS_PATH='/config/jwks.public.json'
export HEILKOM_JWT_ISSUER='heilkom'
export HEILKOM_JWT_AUDIENCE='heilkom-api'
export HEILKOM_HTTP_PORT='8000'
docker compose up --build
```

Worker env vars:

- `HEILKOM_RETENTION_INTERVAL_SECONDS` (default `300`)

Web env vars:

- `HEILKOM_WEB_PORT` (default `8080`)

With compose, open the frontend at `http://localhost:${HEILKOM_WEB_PORT:-8080}`.
API is available at `http://localhost:${HEILKOM_HTTP_PORT:-8000}`.
Local Mailpit UIs are available at `http://localhost:${HEILKOM_MAILPIT_PRACTITIONER_UI_PORT:-8025}`
(Practitioner/HP) and `http://localhost:${HEILKOM_MAILPIT_PATIENT_UI_PORT:-8026}` (Patient).

### Localhost smoke run

```bash
docker compose --env-file .env.e2e.rs256 up -d --build
curl -sS http://localhost:18000/health
curl -sS http://localhost:18000/v1/auth/config
curl -sS -o /dev/null -w "%{http_code}\n" http://localhost:8080/
```

## Run RS256 E2E smoke test

After the stack is up, run:

```bash
export HEILKOM_PRIVATE_JWK_PATH='/absolute/path/to/private.rsa.jwk.json'
export HEILKOM_HTTP_PORT='8000'  # or your mapped host port
./scripts/e2e_smoke_rs256.sh
```

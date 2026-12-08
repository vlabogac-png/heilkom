# Tests (v1)

## Backend Tests (unittest)

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Abgedeckt:

- API Endpoint Verhalten (RBAC, tenant isolation, validation)
- Auth (HS256, RS256/JWKS, Key Rotation)
- WebSocket Runtime (Ticket, subscribe, mark_read)
- Retention Modell + Audit-Integritaet
- DSAR Export (tenant isolation + additive Felder)

## Frontend Tests (Vitest)

```bash
cd frontend
npm run test:run
```

Abgedeckt:

- Hooks (`useWebSocket`, `useConversations`, `useMessages`)
- Permission Matrix
- Integrationstests fuer Pages (Chat, Patients, Compliance, Settings)
- API Client Path-Encoding (defense-in-depth)

## E2E (Playwright)

```bash
cd frontend
npm run e2e
```

Voraussetzung:

- Backend + Frontend erreichbar (Compose empfohlen)
- Dev Token Login aktiv oder OIDC konfiguriert

## UI-Parität (RC Gate A)

Für den Frontend Contract Freeze werden zusätzlich visuelle Abnahmen gefahren:

- Login (`/login-token`)
- Chat Empty-State (`/app/chat` ohne Auswahl)
- Chat gefüllt (`/app/chat` mit Konversation)
- Mobile (`390x844`) Listen/Chat-Wechsel

Empfehlung:

- Playwright mit festen Testdaten (Route-Mocks) nutzen.
- Baseline-Screenshots pro Gate A aktualisieren und im PR referenzieren.

Kommandos:

```bash
cd frontend
npm run e2e:ui-baseline
npm run e2e:ui-baseline:update
```

Baseline-Dateien liegen unter:

- `frontend/e2e/ui-baseline.spec.ts-snapshots/`

Hinweis:

- Die Baseline-Suite ist für lokale visuelle Abnahme gedacht (macOS) und wird in CI übersprungen.

## CI (GitHub Actions)

Pflicht-Gates (PR + Push) laufen in:

- `.github/workflows/ci.yml`

Jobs:

- `backend-tests`: kompletter `unittest` Lauf
- `backend-quality`: statischer Compile-Check (`python -m compileall`)
- `security-smoke`: gezielte Security/Compliance Regression (`asgi`, `auth/ws/invitations`, `dsar`)
- `frontend-typecheck`: `npm run typecheck`
- `frontend-tests`: `npm run test:run`
- `frontend-build`: `npm run build`

Optional/zusätzlich:

- `.github/workflows/e2e.yml`
  - Trigger: nightly + manual (`workflow_dispatch`)
  - Führt Playwright E2E aus und lädt Reports als Artifact hoch.
- `.github/workflows/release.yml`
  - Trigger: Git tags `v*`
  - Baut Backend (`python -m build`) und Frontend (`dist` tarball) und publiziert GitHub Release Assets.

## Sicherheits-Checks (Empfehlung)

- Rate Limit / DoS Tests (gezielt fuer `/v1/ws/session`, `/v1/privacy/export`, `/v1/invitations`)
- Cross-Tenant Regression (403 fuer tenant-fremde IDs)
- Audit Chain Verification regelmaessig

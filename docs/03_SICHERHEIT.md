# Sicherheit (v1)

## Sicherheitsziele

- **Mandantentrennung (Tenant Isolation)**: Daten duerfen tenant-uebergreifend nicht sichtbar oder manipulierbar sein.
- **Zugriffskontrolle (RBAC + Purpose)**: Jede Aktion wird anhand Rolle + Zweck gebunden.
- **Auditierbarkeit**: Sicherheitsrelevante Aktionen werden manipulationserschwert protokolliert (Hash-Kette).
- **Datenminimierung in Logs**: Keine Gesundheitsinhalte/PHI in technischen Logs.
- **Resilienz**: Rate-Limiting fuer DoS-Vektoren, WS Idle Timeout, sichere Defaults.

## Authentifizierung (JWT)

Alle `/v1/*` Endpunkte (ausser `GET /v1/auth/config`) erwarten `Authorization: Bearer <JWT>`.

Unterstuetzte Modi:

- `HS256` (Shared Secret, `HEILKOM_JWT_SECRET` >= 32 Zeichen)
- `RS256` (JWKS ueber `HEILKOM_JWKS_PATH` oder `HEILKOM_JWKS_URL`, inkl. Key Rotation)

Required Claims:

- `tid`: tenant id
- `sub` (oder serverseitig `aid`): actor id
- `role`: Rolle
- `purpose`: Zweck
- `exp`: Ablaufzeit
- Optional: `iss`, `aud` (kann serverseitig enforced werden)

Wichtig:

- `HEILKOM_ALLOW_HEADER_AUTH` (Fallback ueber `X-*` Header) ist nur fuer Debug/Dev gedacht und sollte **in Prod aus** bleiben.

## Autorisierung (RBAC + Purpose)

Jede Service-Operation validiert:

- Kontext (`validate_context`)
- Rolle (`assert_role`)
- Zweck (`assert_purpose`)

Das Frontend rendert zusaetzlich permission-gated, aber **Backend ist Source of Truth**.

## Tenant Isolation (Server)

- Jede SQL Query ist tenant-scoped (WHERE `tenant_id = ?`).
- Ressourcen-IDs aus Requests werden validiert (`^[A-Za-z0-9_-]{1,64}$`).
- Cross-Tenant Zugriffe liefern **403** (kein 404-Oracle).
- Existence-Checks fuer Conversations/Messages sind tenant-scoped (kein ID-Leak).

## WebSocket Sicherheit

Design:

1. Client ruft `POST /v1/ws/session` mit JWT auf.
2. Server gibt ein kurzlebiges, **single-use** Ticket zurueck.
3. Client verbindet `GET /ws?ticket=...`.

Kontrollen:

- Ticket wird gehasht gespeichert (kein Klartext in DB).
- Ticket TTL Enforcement.
- Ticket wird beim Consume als used markiert (single use).
- Subscribe/Unsubscribe pro Conversation; Server erzwingt Zugriff auf Conversation vor Subscribe.
- WS Idle Timeout: Default 120s (`HEILKOM_WS_IDLE_TIMEOUT_SECONDS`).
- Rate-Limit fuer WS Handshake (siehe unten).

## Rate Limiting (best-effort)

In-Memory Fixed Window Limiter (Single-Instance best effort).

Rate-limited HTTP Endpoints:

- `POST /v1/ws/session`
- `GET /v1/privacy/export`
- `GET /v1/invitations`
- `POST /v1/invitations`

WS Handshake `/ws` ist ebenfalls rate-limited.

Env:

- `HEILKOM_RATE_LIMIT_WINDOW_SECONDS` (default 60)
- `HEILKOM_RATE_LIMIT_MAX_REQUESTS` (default 60)
- `HEILKOM_WS_RATE_LIMIT_MAX_REQUESTS` (default = HTTP max)

Prod-Hinweis: fuer Multi-Instance ist ein verteilter Limiter (z.B. Redis) erforderlich.

## Security Headers, Caching, CSP

- Backend setzt fuer `/v1/*` `Cache-Control: no-store`.
- Reverse Proxy (Nginx) setzt u.a.:
  - `Content-Security-Policy` (default-src self, connect-src self)
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`

## Audit Log (Hash-Kette)

- Audit Events sind append-only und tenantweise verkettet (`prev_hash`, `event_hash`).
- `verify_audit_chain(tenant_id)` prueft Integritaet.
- Audit-Metadata darf **keine PHI** enthalten.

PII-Regel (v1):

- Invitation-Audit speichert **keine Klartext Email** mehr, sondern `patient_email_hash` (gekürzt).

## Datenhaltung (Security-Notes)

- V1 speichert Messages im DB-Backend (SQLite/Postgres).
- Transportverschluesselung erfolgt ueber TLS am Edge (Compose ist HTTP-only lokal).
- Verschluesselung at-rest ist Infrastruktursache (DB, Object Storage).

## Production Hardening Checklist (nicht vollstaendig)

- TLS 1.2+ / 1.3 am Edge, HSTS, sichere Cipher Suites.
- Secret Management (kein `.env` in Prod, sondern Secret Store).
- Verschluesselung at-rest fuer DB und Object Storage + Key Rotation.
- Least-Privilege DB Rollen + Netzwerksegmentierung.
- SIEM/Logging Pipeline (ohne PHI) + Incident Response (72h).
- DAST/SAST, Abhaengigkeits-Scanning, regelmaessiger Pentest.
- Backup/Restore Drills und dokumentierte Backup-Retention.


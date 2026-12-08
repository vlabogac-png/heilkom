# API Dokumentation (v1.4)

## Konventionen

- JSON Responses:
  - Erfolg: `{ "data": ... }`
  - Fehler: `{ "error": "<code>" }`
- Fuer `/v1/*` wird `Cache-Control: no-store` gesetzt.
- IDs muessen i.d.R. `^[A-Za-z0-9_-]{1,64}$` matchen.
- Authentifizierung: `Authorization: Bearer <access-token>`.
- In Production mit aktivem HTTPS-Guard werden unsichere `/v1/*` Requests mit
  `{ "error": "https_required" }` und Status `400` abgewiesen.

## JWT Claims (additiv)

Aktuelle Access Tokens enthalten neben den Basisfeldern additiv:

- `name` (Legacy-Kompatibilitaet)
- `display_name` (bevorzugter Anzeigename)
- `auth_method` (`local|oidc`)
- `sid` (Session-ID = Refresh-Token-ID)

## Public Endpoints

- `GET /health`
- `GET /metrics` (operativ; Prometheus Textformat)
- `GET /v1/auth/config`
- `POST /v1/public/invitations/resolve`
- `POST /v1/public/invitations/start-registration`
- `POST /v1/public/invitations/verify-registration`
- `POST /v1/public/invitations/resend-code`
- `POST /v1/webhooks/email/suppressions` (mit `x-heilkom-webhook-secret`)

### `GET /health`

- healthy:

```json
{
  "data": {
    "status": "ok",
    "checks": {
      "db": "ok",
      "storage": "ok"
    }
  }
}
```

### `GET /metrics`

- liefert Prometheus-Metriken (`text/plain; version=0.0.4`)
- kann per Runtime-Flag deaktiviert werden:
  - `HEILKOM_METRICS_ENABLED=false` -> `404`
- typische Reihen:
  - `heilkom_http_requests_total`
  - `heilkom_http_request_duration_seconds`
  - `heilkom_ws_connections`

- unhealthy (z. B. DB down):

```json
{
  "error": "unhealthy",
  "data": {
    "status": "degraded",
    "checks": {
      "db": "error",
      "storage": "ok"
    }
  }
}
```

## Lokale Auth Endpoints

- `POST /v1/auth/login`
- `POST /v1/auth/verify-code`
- `POST /v1/auth/refresh`
- `POST /v1/auth/change-password` (auth erforderlich)

## User / Settings Endpoints

- `GET /v1/users/me`
- `PATCH /v1/users/me`
- `PUT /v1/users/me/avatar` (multipart: field `file`)
- `GET /v1/users/me/avatar`
- `DELETE /v1/users/me/avatar`
- `GET /v1/users/me/sessions`
- `GET /v1/users/me/privacy-export` (patient self-export)
- `POST /v1/users/me/request-deletion`
- `POST /v1/users/me/cancel-deletion`

### `GET /v1/users/me` (Beispiel)

```json
{
  "data": {
    "userId": "user-...",
    "tenantId": "tenantA",
    "actorId": "hpA",
    "email": "hp@example.org",
    "displayName": "Heilpraktiker",
    "firstName": "Anna",
    "lastName": "Weber",
    "role": "PRACTITIONER",
    "purpose": "treatment",
    "authMethod": "local",
    "avatarUrl": "/v1/users/me/avatar?v=1739770000",
    "consentGivenAt": null,
    "deletionStatus": null,
    "deletionRequestedAt": null,
    "deletionScheduledAt": null,
    "createdAt": "...",
    "updatedAt": "..."
  }
}
```

### `PATCH /v1/users/me` (Body)

```json
{
  "displayName": "Dr. Anna Weber",
  "firstName": "Anna",
  "lastName": "Weber"
}
```

Wichtige Fehlercodes:

- `nothing_to_update`
- `display_name_too_short`
- `invalid_display_name`
- `invalid_first_name`
- `invalid_last_name`
- `forbidden_user`

### `POST /v1/auth/change-password` (Body)

```json
{
  "currentPassword": "old-secret",
  "newPassword": "NewSecurePassword123"
}
```

Wichtige Fehlercodes:

- `current_password_invalid`
- `password_too_short`
- `password_too_weak`
- `password_unchanged`
- `method_not_allowed` (z. B. OIDC-only)

## Tenant Branding Endpoints

- `GET /v1/tenants/me/branding`
- `PATCH /v1/tenants/me/branding`
- `PUT /v1/tenants/me/branding/logo` (multipart: field `file`)
- `GET /v1/tenants/me/branding/logo`
- `DELETE /v1/tenants/me/branding/logo`

Wichtig:

- Branding-Logo Upload akzeptiert nur `image/png` und `image/webp`.
- SVG (`image/svg+xml`) ist aus Sicherheitsgruenden nicht zulaessig.
- `POST /v1/tenants/me/branding/reset`

### `GET /v1/tenants/me/branding` (Beispiel)

```json
{
  "data": {
    "tenantId": "tenantA",
    "primaryColor": "162 61% 26%",
    "accentColor": "217 82% 57%",
    "logoUrl": "/v1/tenants/me/branding/logo?v=1739770000",
    "updatedAt": "2026-02-17T09:00:00+00:00",
    "updatedBy": "hpA"
  }
}
```

`PATCH /v1/tenants/me/branding` akzeptiert additiv nur die uebergebenen Felder:

```json
{
  "primaryColor": "180 50% 30%",
  "accentColor": "220 80% 55%"
}
```

Wichtige Fehlercodes:

- `nothing_to_update`
- `invalid_color_format`
- `hue_out_of_range`
- `saturation_out_of_range`
- `lightness_out_of_range`
- `forbidden_role`

## Conversations

- `GET /v1/conversations?limit=50&cursor=...&patientId=...&classification=...`
- `GET /v1/conversations/{id}`
- `POST /v1/conversations`
- `GET /v1/conversations/{id}/messages?limit=100&cursor=...`
- `POST /v1/conversations/{id}/messages`
- `POST /v1/conversations/{conversationId}/messages/{messageId}/attachments` (multipart)
- `POST /v1/conversations/{id}/classify`
- `POST /v1/conversations/{id}/legal-hold`

Additiv in `GET /v1/conversations` pro Item:

- `unreadCount`
- `lastMessagePreview`

## Records

- `POST /v1/messages/{id}/promote-to-record`

## Attachments

- `GET /v1/attachments/{attachmentId}`
- `DELETE /v1/attachments/{attachmentId}`

## Invitations

- `POST /v1/invitations`
- `GET /v1/invitations?status=OPEN|ACCEPTED|EXPIRED|REVOKED&limit=...`
- `POST /v1/invitations/{id}/revoke`
- `POST /v1/invitations/{id}/issue-link`

`issue-link` rotiert den Token, liefert frischen Link und invalidiert alte Links sofort.

## Retention / Compliance

- `GET /v1/retention/tasks`
- `POST /v1/retention/run`
- `GET /v1/privacy/export?patientId=...` (DPO/Compliance)
- `GET /v1/users/me/privacy-export` (Patient Self-Service)

### DSAR Export Payload (additiv)

```json
{
  "data": {
    "tenantId": "tenantA",
    "patientId": "patA",
    "conversations": [],
    "messages": [],
    "attachments": [],
    "messageReads": [],
    "records": [],
    "invitations": [],
    "auditEvents": []
  }
}
```

## Realtime

- `POST /v1/ws/session`
- `GET /ws?ticket=...` (WebSocket)

Hinweis Production:

- Bei aktivem HTTPS-Guard wird ein unsicherer WS-Handshake (ohne `X-Forwarded-Proto=https`)
  serverseitig abgelehnt.

Server -> Client Events:

- `new_message`
- `message_read`
- `conversation_update`
- `legal_hold_update`
- `ping`

Client -> Server Events:

- `subscribe_conversation`
- `unsubscribe_conversation`
- `mark_read`
- `ping`

## Pagination

Listen-Endpunkte liefern:

```json
{ "data": { "items": [...], "nextCursor": "..." } }
```

Cursor-Format ist endpoint-spezifisch und als opaque zu behandeln.

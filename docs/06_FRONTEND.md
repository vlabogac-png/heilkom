# Frontend (v1.4)

## Stack

- React + TypeScript + Vite
- Tailwind CSS + shadcn/ui
- React Router
- Vitest + Testing Library
- Playwright E2E

## Routes

Public:

- `/login` (lokaler Login: E-Mail/Passwort + OTP, optional OIDC)
- `/auth/callback` (OIDC Callback)
- `/login-token` (nur DEV oder explizit `VITE_DEV_TOKEN_LOGIN=true`)
- `/register#t=...` (Invite-basierte Registrierung: Passwort + OTP)

Auth required:

- `/app/chat`
- `/app/settings`
- `/app/patients`
- `/app/compliance/tasks`
- `/app/compliance/dsar`

## Architektur

Zentrale Hooks:

- `useConversations`, `useMessages`, `useWebSocket`
- `useThemeMode` (Hell/Dunkel/System, localStorage)
- `useSessionTimeout` (15/30/60/Aus, localStorage)
- `useAutoLogout` (Timeout-basiert)
- `useDocumentTitle`

Fehlerhandling:

- API-Fehler werden über `toFriendlyError(...)` konsistent in deutsche UI-Meldungen gemappt.
- Globale Error Boundary vorhanden (`AppErrorBoundary`).

## Session / Auth Modell

JWT-Parsing (`frontend/src/utils/jwt.ts`) liest additiv:

- `display_name` (fallback: `name`)
- `auth_method`
- `sid`

`AuthContext` stellt bereit:

- `session`
- `signInWithToken(...)`
- `signInWithOidcTokens(...)`
- `signOut()`
- `updateSessionProfile(...)`
- Refresh-Handling inkl. Fehlerbanner + kontrolliertem Logout

## Chat UX

- Desktop Split-View (Sidebar + Chat)
- Mobile Stacked View mit Listen/Chat-Wechsel
- WS-First mit Reconnect und Polling-Fallback
- Optimistisches Senden von Nachrichten
- Attachments (Bilder/PDF) mit Upload + Anzeige

Kontaktliste:

- Flat-Row Stil
- aktiver Row-State
- Duplikat-Suffixe (`#1`, `#2`)
- `lastMessagePreview` bevorzugt, Klassifikation als Fallback
- `unreadCount` Badge (wenn vom Backend geliefert)

## Settings (Tab-basiert)

`/app/settings` ist rollenbasiert:

Patient Tabs:

- Profil
- Darstellung
- Datenschutz
- Sitzung

Practitioner/Admin Tabs:

- Profil
- Darstellung
- Praxis
- Sitzung

### Profil

- Profilfelder speichern (`PATCH /v1/users/me`)
- Avatar Upload/Delete (`PUT/DELETE /v1/users/me/avatar`)
- Passwort aendern (nur `auth_method=local`)

### Darstellung

- Theme: Hell / Dunkel / System
- Session-Timeout: 15 / 30 / 60 / Aus

### Praxis

- Branding vom Backend laden (`GET /v1/tenants/me/branding`)
- Farben editieren + speichern/resetten (Admin)
- Logo Upload/Delete (Admin)
- Practitioner sieht Read-only Darstellung

### Datenschutz (Patient)

- Consent-Datum anzeigen
- Eigene Daten exportieren (`GET /v1/users/me/privacy-export`)
- Loeschantrag starten/widerrufen

### Sitzung

- Token-Ablauf
- Aktive Sessions (`GET /v1/users/me/sessions`)
- Logout

## Branding & Theme Anwendung

- CSS Variablen werden beim App-Start gesetzt.
- Backend-Branding hat Prioritaet; lokaler Fallback bleibt fuer Dev/Offline erhalten.
- Tenant-Logo wird im Header gezeigt, falls vorhanden.

## Berechtigungen / Navigation

- Navigation ist permission-aware (Frontend), serverseitige Autorisierung bleibt massgeblich.
- Mobile Navigation unter `sm` via Bottom Tabs.

## Invite / Registration Flow

- Practitioner erstellt Einladung in `/app/patients`.
- Mail-Link oeffnet `/register#t=...`.
- Patient vergibt Passwort, bestaetigt OTP und wird direkt angemeldet.
- Nach erfolgreicher Registrierung wird die zugehoerige Konversation direkt geoeffnet.

## Tests

- Unit/Integration: `npm run test:run`
- Build: `npm run build`
- E2E: `npm run e2e`
- UI Baseline: `frontend/e2e/ui-baseline.spec.ts`

## MVP Grenzen (bewusst)

- Datei-Storage produktiv aktuell backend-seitig `local|s3` konfigurierbar; Frontend ist storage-agnostisch.
- Provider-Hardening fuer produktive Mail-Zustellung (SPF/DKIM/DMARC, Webhooks) bleibt Betriebs-/Infra-Thema.

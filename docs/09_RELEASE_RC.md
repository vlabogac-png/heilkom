# 09 Release-Kandidat (RC) Runbook

Dieses Dokument beschreibt den Weg von "lokal funktioniert" zu einem belastbaren Release-Kandidaten.
Ziel ist ein reproduzierbarer Ablauf mit klaren Freigabe-Gates.

## Zwischenstand (2026-02-16)

Der aktuelle Entwicklungsstand auf `codex/hardening-sprint` umfasst:

- Public Invite-Registrierungsflow (`/register#t=...`) mit OTP-Verifikation.
- Registrierung vereinfacht: kein E-Mail-Override, kein Geburtsdatum im Start-Step.
- UI-Flow angepasst:
  - Vorname/Nachname sichtbar und zu bestätigen.
  - Passwort-Label: `Passwort vergeben`.
  - Gültigkeitsanzeige bleibt sichtbar.
- Nach erfolgreicher Registrierung wird automatisch eine Konversation sichergestellt und direkt geöffnet.
- Chat-Listen-/Header-Anzeige nutzt patientenfreundliche Namen (`patientDisplayName`) statt nur IDs.
- Upload-Basis (Bilder/PDF) integriert, inklusive API-Endpunkte und Frontend-Vorschau.
- ASGI-Hardening umgesetzt (Thread-Offload, WS-Idle-Timeout, selektives Rate-Limiting, optional CORS).

Verifiziert mit lokaler Test-Suite (Backend `unittest`, Frontend `vitest`) sowie manuellen Invite/Chat-Smoke-Tests.

Noch offen bis RC:

- finale UI-Baseline-Abnahme (Desktop/Mobile Screenshots),
- E2E-Regression als durchgehender Gate-Lauf,
- produktiver Mail-Provider inkl. SPF/DKIM/DMARC (lokal aktuell Mailpit).

## Gate-Modell

1. `Gate A` UI/UX Contract Freeze (Desktop + Mobile)
2. `Gate B` Security/Compliance Hardening
3. `Gate C` CI/CD Pflicht-Gates gruen
4. `Gate D` Betriebs- und DSGVO-Abnahme
5. `Gate E` RC-Tag + Stabilisierung

Ein Gate gilt nur als bestanden, wenn alle darunter gelisteten Checks gruen sind.

## Gate A – Frontend Contract Freeze

Scope:

- Chat-Layout (Sidebar, Header, Composer, Badges)
- Zustände: `empty`, `loading`, `error`, `offline/polling`, `selected`
- Mobile Stacked View `<768px` inkl. Back-Navigation
- Basis-Einstellungen (`/app/settings`) mit Session-/Rollenübersicht und Logout
- Upload im Chat (Bilder/PDF) inkl. Vorschau und Fehlerhandling

Abnahme:

- Screenshot-Sets für:
  - Login
  - Chat-Empty
  - Chat gefüllt
  - Mobile Chat + Listenwechsel
- Keine neuen UI-Konzepte nach Freeze (nur Bugfix/A11y/Polish)

## Gate B – Security/Compliance

Pflicht:

- Cross-tenant Zugriffe liefern `403`
- Kein Klartext-PII im Audit-Metadata
- DSAR enthält alle relevanten patientenbezogenen Datendomänen
- WS-Ticket-Cleanup aktiv (expired/used)
- WS-Idle-Timeout + Reconnect/Polling-Fallback stabil

Empfohlene Verifikation:

```bash
PYTHONPATH=src python3 -m unittest \
  tests.test_asgi_runtime \
  tests.test_auth_ws_invitation \
  tests.test_dsar_audit_and_cleanup -v
```

## Gate C – CI/CD Pflicht-Gates

Pflicht-Jobs (`.github/workflows/ci.yml`):

- `backend-tests`
- `backend-quality`
- `security-smoke`
- `frontend-typecheck`
- `frontend-tests`
- `frontend-build`

Zusätzlich:

- `e2e.yml` nightly + manuell (`workflow_dispatch`)
- Keine Merge-Freigabe bei roten Pflicht-Jobs

## Gate D – Betrieb / DSGVO

Vor RC-Tag:

- Env-Variablen geprüft (Auth, DB, OIDC, Logging, CORS)
- Request-ID Logging aktiv und ohne PHI
- Backup/Restore Durchlauf dokumentiert
- Incident-Runbook verfügbar
- DSAR-/Retention-Prozess dokumentiert (Art. 15 / Speicherbegrenzung)

Referenzen:

- `08_BETRIEB.md`
- `04_DSGVO.md`
- `security-runbook.md`

## Gate E – RC + Stabilisierung

1. RC-Tag erstellen: `vX.Y.Z-rcN`
2. `release.yml` erzeugt Artifacts + GitHub Release
3. Smoke-Test in Zielumgebung:
   - Login (OIDC + Dev-Token optional)
   - Chat Senden/Lesen
   - Klassifizierung / Legal Hold
   - DSAR Export
4. Danach nur Bugfixes, keine Scope-Erweiterungen

## Lokale RC-Checkliste

```bash
# Backend
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Frontend
cd frontend
npm run typecheck
npm run test:run
npm run build
npm run e2e
```

Wenn alle Gates gruen sind, kann der RC in die Freigabe gehen.

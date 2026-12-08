# Funktionalitaet und Scope (v1)

## Ziel

HeilKom v1 implementiert einen **rollen- und zweckgebundenen Messenger** fuer die Kommunikation zwischen Heilpraktiker und Patient, inkl. Compliance-Funktionen (Klassifizierung, Retention, Legal Hold, DSAR).

## Rollen

- `PRACTITIONER`: Heilpraktiker, kann Conversations/Chats verwalten, senden, klassifizieren (je nach Permission).
- `PATIENT`: Patient, kann nur eigene Konversationen lesen/schreiben (serverseitig erzwungen).
- `PRACTICE_ADMIN`: Praxis-Admin, zusaetzliche Compliance/Legal-Hold Rechte.
- `DPO_AUDITOR`: Datenschutz/Compliance Rolle, DSAR/Retention-Task Zugriff.

## Purpose (Zweckbindung)

Tokens enthalten einen `purpose` Claim und werden serverseitig je Endpoint validiert:

- `treatment`: Behandlung/Kommunikation
- `compliance`: Compliance/Retention/Legal Hold
- `dsar`: Auskunft (Art. 15 DSGVO)

## Kernfeatures (Backend)

- Conversations und Messages (tenant-isoliert)
- Cursor-Pagination fuer Read-Endpunkte
- WebSocket Realtime:
  - Ticket-basierter WS-Handshake (One-Time Tickets)
  - Subscribe/Unsubscribe pro Conversation
  - Events: `new_message`, `message_read`, `conversation_update`, `legal_hold_update`
  - Polling-Fallback im Frontend
- Compliance:
  - Conversation-Klassifizierung: `UNCLASSIFIED -> RECORD_RELEVANT | NON_RECORD`
  - Promote-to-Record (Einzelmessage in Akte uebernehmen)
  - Legal Hold (Loeschsperre)
  - Retention Tasks (Erinnerungen/Breach)
  - Retention Worker (automatisches Loeschen fuer `NON_RECORD` nach Frist, `UNCLASSIFIED` nie)
- Invitations (Einladungen):
  - Create/List/Revoke
  - Optional `patientId` zum DSAR-Linking
- DSAR Export:
  - Exportiert patient-bezogene Daten additiv (Conversations, Messages, Attachments, Message-Reads, Record Entries, Invitations, Audit Events)

## Kernfeatures (Frontend)

Routes (siehe `06_FRONTEND.md`):

- Login via lokalem E-Mail/Passwort + OTP (primär) sowie optional OIDC/Keycloak + Dev-Token-Login
- Chat UI:
  - Desktop Split-View, Mobile Stacked-View
  - Settings Basis (`/app/settings`) mit Session-/Rollenübersicht und Logout
  - Realtime via WebSocket (mit Reconnect + Backoff)
  - Polling-Fallback (10s), wenn WS offline
  - Attachment Upload/Anzeige (Bilder/PDF) inkl. Vorschau
- Compliance UI:
  - Retention Tasks
  - DSAR Export
  - Invitations Management
- Invite-basierte Patienten-Registrierung:
  - Einladung per Mail mit Link `/register#t=...`
  - Passwortvergabe + OTP-Verifikation
  - anschließende Session-Erzeugung

## Nicht im Scope (v1)

- Produktionsreifer Mail-Betrieb (SPF/DKIM/DMARC, Bounce/Complaint Webhooks) ist separat zu finalisieren
- Vollstaendige E2E fuer Dateianhaenge und erweitertes Device-Management sind separat zu finalisieren
- Push Notifications / PWA

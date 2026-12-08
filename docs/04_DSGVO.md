# DSGVO / Datenschutz (v1)

## Disclaimer

Diese Dokumentation beschreibt technische Massnahmen und ein konservatives Retention-Modell. Sie ersetzt keine Rechtsberatung. Vor Produktivbetrieb: juristische Pruefung + DSFA + TOMs + AVV.

**Hinweis:** Die vollständige Datenschutz-Folgenabschätzung (DSFA) finden Sie in [DSFA_DSGVO.md](./DSFA_DSGVO.md).

## Datenkategorien

HeilKom verarbeitet typischerweise:

- Kommunikationsdaten (Messages)
- Metadaten (Zeitpunkte, IDs, Read-Receipts)
- Einladungsdaten (z.B. E-Mail fuer Invite)
- Compliance-Daten (Legal Hold, Retention Tasks)
- Audit Events (sicherheitsrelevante Aktionen, Hash-verkettet)
- Sicherheits-Events und Breach-Incidents

In der Anwendung koennen **Gesundheitsdaten** (besondere Kategorien personenbezogener Daten) enthalten sein.

## Endgeraetebasierte Verschluesselung

HeilKom implementiert fuer Chat-Texte und Chat-Anhaenge eine **endgeraetebasierte Verschluesselung mit kontrollierter Wiederherstellung**.

- Device Keys werden automatisch im Browser erzeugt
- pro Konversation wird ein Channel Key verwendet
- Nachrichten und Anhaenge werden clientseitig verschluesselt gespeichert
- bei Browser-Reset kann ein neues Geraet ueber den Recovery-Wrap erneut angebunden werden

Wichtig:

- dies ist bewusst kein strikt recovery-freies "nur der Nutzer kann entschluesseln"-Modell
- der Recovery-Pfad ist erforderlich, um Datenverlust und Verstosse gegen Dokumentationspflichten zu vermeiden

Details: [E2E_ENCRYPTION.md](./E2E_ENCRYPTION.md)

## Rechtliche Leitplanken (Hinweise)

Je nach Ausgestaltung/Betreiberrolle sind u.a. relevant:

- DSGVO Art. 5 (Grundsaetze, insb. Speicherbegrenzung)
- DSGVO Art. 9 (besondere Kategorien, Gesundheitsdaten)
- DSGVO Art. 15 (Auskunft/DSAR)
- DSGVO Art. 17 (Loeschung, Ausnahmen)
- DSGVO Art. 32 (Sicherheit der Verarbeitung / TOM)
- BGB §630f (Dokumentationspflicht, i.d.R. 10 Jahre)

## Retention-Modell (vereinfacht)

**Alle Konversationen werden einheitlich 10 Jahre aufbewahrt.**

Die Klassifizierungsfunktion (RECORD_RELEVANT vs. NON_RECORD) wurde entfernt, da:
1. Fast alle Nachrichten in einer Heilpraktiker-Patienten-Kommunikation behandlungsrelevant sind
2. Eine versehentlich zu frühe Löschung ein höheres Haftungsrisiko darstellt
3. Die DSGVO-Datenminimierung durch die gesetzliche Aufbewahrungspflicht gerechtfertigt ist

Siehe [LEGAL_CLASSIFICATION.md](./LEGAL_CLASSIFICATION.md) für die rechtliche Begründung.

### Legal Hold

- Blockiert Löschung durch Retention Worker (z.B. laufender Streitfall)
- Muss begründet und auditierbar sein

### Automatische Löschung

Nach Ablauf der 10-Jahre-Frist werden Konversationen automatisch durch den Retention Worker gelöscht, sofern kein Legal Hold aktiv ist.

**Wichtig:** Backup-Retention ist Infrastruktur. V1 loescht in der DB; ob/wann ein Backup-Stand geloescht wird, muss betrieblich geregelt werden.

## DSAR / Auskunft (Art. 15 DSGVO)

`GET /v1/privacy/export?patientId=...` liefert additiv:

- Conversations (inkl. Klassifizierung, Legal Hold, Retention Until)
- Messages
- Attachments (Referenzen, `storage_key`)
- Message Reads (Read-Receipts)
- Record Entries
- Invitations (ohne `token_hash`)
- Audit Events (inkl. `metadata_json` und geparster `metadata`)

Tenant Isolation:

- DSAR ist immer tenant-scoped (kein cross-tenant).

## Loeschung (Art. 17 DSGVO) und Audit-Chain

Audit Events sind hash-verkettet und werden als manipulationserschwerter Nachweis gefuehrt.

Konsequenz:

- Audit Events duerfen keine PHI/PII im Klartext enthalten, die spaeter zwingend geloescht werden muesste.
- In v1 wird Invitation-E-Mail im Audit nicht mehr im Klartext gespeichert, sondern als Hash.

Ob und wie Audit Events von Art. 17 ausgenommen sind (z.B. Rechtsansprueche), ist juristisch zu klaeren und zu dokumentieren.

## TOM (Art. 32) - Technische und organisatorische Massnahmen (Auszug)

In v1 technisch abgebildet:

- Authentifizierung (JWT, RS256/JWKS)
- Rollen-/Purpose-Checks vor Datenzugriff
- Tenant Isolation in Queries
- Audit-Trail mit Hash-Kette
- Security Events Logging
- Breach Incident Management mit 72h-Deadline
- Endgeraetebasierte Verschluesselung fuer Chat-Textnachrichten
- Rate Limiting fuer DoS-Vektoren (best-effort)
- No-store fuer API Responses
- CSP/Security Headers via Reverse Proxy

Betrieblich/Infra erforderlich:

- TLS am Edge, sichere Cipher Suites
- Verschluesselung at-rest (DB/Object Storage)
- Secret Management, Key Rotation
- Monitoring/Alerting + Incident Response Prozesse
- AVV/Unterauftragsverarbeiter, Datenresidenz (EU)

## Operativer DSAR-Prozess (v1)

Ziel: DSAR-Anfragen reproduzierbar innerhalb der Frist bearbeiten.

Mindestablauf:

1. Anfrage erfassen (Ticket-ID + Zeitstempel)
2. Identitaet pruefen (organisatorischer Prozess)
3. Export erstellen:
   - Patient Self-Service: `GET /v1/users/me/privacy-export`
   - Compliance/DPO: `GET /v1/privacy/export?patientId=...`
4. Vier-Augen-Prinzip vor Versand
5. Auslieferung dokumentieren (Zeitpunkt, Kanal, verantwortliche Person)

Nachweisziel:

- Vollstaendige Bearbeitung in < 30 Tagen
- Auditierbarer Ablauf ueber Ticket- und Audit-Eintraege

## Operativer Loeschprozess (v1)

V1 implementiert einen geplanten Prozess statt sofortiger Hard-Delete-Ausfuehrung:

1. Patient stellt Antrag: `POST /v1/users/me/request-deletion`
2. Status wird `PENDING_DELETION`, Termin `+14 Tage`
3. Widerruf moeglich: `POST /v1/users/me/cancel-deletion`
4. Worker fuehrt bei Faelligkeit aus:
   - Zugriff sperren
   - PII anonymisieren
   - token/otp/session Artefakte entfernen
5. Falls Legal Hold aktiv: Ausfuehrung blockiert, Ereignis wird auditiert

Wichtig:

- Betriebsseitig muss klar dokumentiert sein, welche Datenklassen anonymisiert vs. aufbewahrt werden (z. B. Audit-Pflichten).

## Datenpannen-Management (Art. 33, 34 DSGVO)

HeilKom implementiert ein vollständiges Datenpannen-Management:

### Security Events

Sicherheitsrelevante Ereignisse werden automatisch protokolliert:
- Fehlgeschlagene Authentifizierungsversuche
- Unbefugte Zugriffsversuche
- Anomalien in Zugriffsmustern

API: `GET /v1/security/events`

### Breach Incidents

Bei einer Datenpanne wird ein Breach-Incident erstellt mit:
- Beschreibung und Schweregrad
- Anzahl betroffener Patienten
- Betroffene Datenkategorien
- 72h-Melde-Deadline (automatisch berechnet)

API: `GET /v1/security/incidents`

UI: `/app/security/incidents` (für Compliance-Admins)

### Meldung an Behörde

Bei einer Datenpanne ist innerhalb von 72 Stunden zu melden an:
- Landesbeauftragte für Datenschutz (LfDI) oder
- Bundesbeauftragte für Datenschutz (BfDI)

Die Meldung muss enthalten:
- Art der Verletzung
- Kategorien und Anzahl betroffener Personen
- Voraussichtliche Folgen
- Maßnahmen zur Abhilfe

### Benachrichtigung Betroffener

Wenn ein hohes Risiko für die Rechte und Freiheiten besteht, müssen betroffene Personen ohne Verzögerung informiert werden.

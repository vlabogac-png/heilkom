# Endgeraetebasierte Verschluesselung

## Zielbild

HeilKom nutzt fuer Chat-Nachrichten ein vereinfachtes, recovery-faehiges Verschluesselungsmodell:

- pro Browser/Geraet wird automatisch ein RSA-OAEP-Schluesselpaar erzeugt
- pro Konversation wird serverseitig ein zufaelliger AES-256 Channel Key verwaltet
- Nachrichten werden im Browser mit dem Channel Key verschluesselt
- der Channel Key wird pro Geraet verschluesselt ausgeliefert
- zusaetzlich wird ein serverseitiger Recovery-Wrap gespeichert

Damit ist keine zusaetzliche Passphrase fuer Nutzer erforderlich.

## Was aktuell verschluesselt ist

- Textnachrichten im Chat
- Dateianhaenge im Chat

## Was aktuell noch nicht E2E-verschluesselt ist

- Avatar- und Branding-Dateien
- sonstige betriebliche Export-/Storage-Artefakte ausserhalb des Chat-Textes

## Ablauf

1. Benutzer meldet sich normal an.
2. Das Frontend erzeugt beim ersten Login auf einem Geraet automatisch einen lokalen Device Key.
3. Beim Oeffnen einer Konversation fordert das Frontend einen fuer dieses Geraet verschluesselten Channel Key an.
4. Nachrichten und Dateianhaenge werden clientseitig verschluesselt und als Ciphertext gespeichert.
5. Wird der Browser-Speicher geloescht, registriert sich das Geraet neu und der Channel Key wird ueber den Recovery-Wrap erneut fuer das neue Geraet verschluesselt bereitgestellt.

## Sicherheitsmodell

Dieses Modell ist bewusst **nicht** als strikt reines E2E ohne Recovery ausgelegt.

Stattdessen gilt:

- normale Verarbeitung: Nachrichtentext liegt fuer Chat-Nutzer nur verschluesselt vor
- Recovery/Compliance: der Server kann ueber den dokumentierten Recovery-Mechanismus Channel Keys erneut fuer ein neues Geraet bereitstellen
- dadurch bleiben Daten auch bei geloeschtem Browser-Speicher verarbeitbar

## DSGVO-Einordnung

Das Modell wird als **endgeraetebasierte Verschluesselung mit kontrollierter Wiederherstellung** dokumentiert.

Gruende:

- Schutz von Gesundheitsdaten im Regelbetrieb
- Vermeidung von Datenverlust bei Browser-Reset oder Geraetewechsel
- Wahrung von Dokumentations- und Nachweispflichten
- Unterstuetzung von DSAR- und Record-Prozessen ueber den Recovery-Pfad

## Implementierte Backend-Bausteine

- `user_encryption_keys`: lokale Device Public Keys je Actor
- `conversation_channel_keys`: pro Konversation verschluesselte Device-Wraps
- `recipient_type = 'recovery'`: serverseitiger Recovery-Wrap
- `POST /v1/encryption/keys`: Device Key registrieren
- `POST /v1/conversations/:id/encryption/bootstrap`: Device-Wrap abrufen / Recovery / Initialisierung

## Frontend-Bausteine

- `frontend/src/utils/e2eCrypto.ts`
- `frontend/src/utils/e2eStorage.ts`
- `frontend/src/hooks/useConversationEncryption.ts`

## Anhangsverschluesselung

- Dateiinhalte werden mit dem bestehenden Conversation Channel Key via AES-GCM verschluesselt
- Dateiname, MIME-Typ und Originalgroesse werden ebenfalls verschluesselt als `encrypted_metadata` gespeichert
- im Object Storage liegt nur Ciphertext mit technischem Platzhalter-Dateinamen
- beim Download entschluesselt das Frontend Dateiinhalt und Metadaten lokal

## Offene Erweiterungen

- E2E fuer Dateianhaenge
- Device-Management in den Einstellungen
- explizite Recovery-Freigabeprozesse fuer besonders sensible Mandanten

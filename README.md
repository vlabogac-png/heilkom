# HeilKom

Eine Kommunikationsplattform für Heilpraktikerpraxen. Praxis und Patienten schreiben sich darüber Nachrichten und schicken Dateien. Weil es um Gesundheitsdaten geht, lag der Schwerpunkt auf Datenschutz und Sicherheit.

## Was drin ist

- Chat zwischen Praxis und Patienten. Nachrichten und Anhänge werden im Browser verschlüsselt. Damit niemand eine Passphrase braucht, hält der Server zusätzlich einen Wiederherstellungsschlüssel. Genaueres steht in `docs/E2E_ENCRYPTION.md`.
- Jede Unterhaltung wird eingestuft. Danach richtet sich, wie lange sie aufbewahrt wird, zum Beispiel zehn Jahre für dokumentationspflichtige Inhalte. Nicht eingestufte Unterhaltungen löscht das System nie automatisch.
- Jede Praxis hat ein eigenes Audit-Log. Die Einträge sind über Hashes verkettet, dadurch fällt eine nachträgliche Änderung auf.
- Auskunftsanfragen nach Art. 15 DSGVO sind eingebaut. Nach Ablauf der Frist löscht ein Hintergrunddienst die Daten, außer es liegt ein Legal Hold vor.

## Technik

Backend in Python mit FastAPI, Frontend in React mit TypeScript und Vite. Lokal läuft alles über Docker Compose. Für den Betrieb auf AWS gibt es Terraform unter `infra/aws`. Getestet wird mit pytest und Playwright.

## Lokal starten

Die Anleitung steht in `docs/01_SCHNELLSTART.md`. Dort liegt auch die restliche Dokumentation, die Liste aller Endpunkte findest du in `docs/REFERENZ.md`.

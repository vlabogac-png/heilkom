# 11 Onboarding Runbook (v1)

## Ziel

Neue Praxis in <= 1 Werktag produktiv in HeilKom starten.

## Voraussetzungen

- Vertrag + AVV unterschrieben
- Ansprechpartner Praxis benannt
- Ziel-Domain/FQDN und Mail-Absenderdomain abgestimmt

## Ablauf (Operator Checkliste)

1. Tenant anlegen
- Tenant-ID erzeugen
- Praxisname und Kontakt hinterlegen

2. Admin-Benutzer bootstrap
- Rolle: `PRACTICE_ADMIN`
- lokale Zugangsdaten oder OIDC-Mapping konfigurieren
- Erstlogin verifizieren

3. Branding initial setzen
- Primar-/Akzentfarbe
- optionales Praxislogo

4. Mailfluss pruefen
- SMTP/SES verifizieren
- Test-Einladung versenden
- Link funktioniert (`/register#t=...`)

5. Funktions-Smoketest
- Login als Praxis
- Konversation erstellen
- Nachricht senden/lesen
- Attachment senden/anzeigen
- Retention/DSAR Endpunkte erreichbar

6. Go-live Freigabe
- Praxis erhaelt "Ready" Bestaetigung
- Supportkanal und SLA verlinken

## Abnahme "First Message < 30 min"

Messpunkte:

- Zeitstempel Admin-Login
- Zeitstempel erste Einladung
- Zeitstempel erste gesendete Nachricht

Pass wenn:

- Delta(Login -> erste Nachricht) <= 30 Minuten

## Rollback / Eskalation

- Onboarding blockiert > 4h => P2 Incident eroeffnen
- Mailzustellung fehlend => SES/DNS Pruefpfad starten
- Auth-Fehler => Token/OIDC Config gegenchecken

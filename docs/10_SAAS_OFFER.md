# 10 SaaS Offer (v1)

## Zielsegment und Modell

- Zielgruppe: Einzel- und Kleinpraxen in Deutschland
- Betriebsmodell: Managed SaaS (kein Self-Hosting im v1 Launch)
- Go-to-market: sales-assisted, kein Self-Serve Checkout

## Paket: HeilKom Praxis Basic

Enthaelt im v1:

- Chat (Heilpraktiker <-> Patient)
- Einladungen + Registrierung mit OTP
- Attachments (Bilder/PDF)
- Klassifizierung, Retention, Legal Hold
- DSAR Export + Audit Nachweis
- Rollenbasierte Settings (Profil, Darstellung, Praxis, Sitzung)

Nicht enthalten im v1:

- automatische Billing-Engine (manuelle Abrechnung)
- Enterprise-Multi-Region
- Self-hosted Betriebsmodell

## Serviceversprechen (SLA-Light, v1)

- Supportzeit: Montag bis Freitag, 09:00-17:00 CET/CEST
- Erstreaktion auf P1/P2/P3:
  - P1 (Totalausfall): <= 2h
  - P2 (kritische Teilfunktion): <= 8h
  - P3 (Standard): <= 24h
- Wartungsfenster: ausserhalb Kernzeiten, vorab angekuendigt

## Betriebsrahmen

- Region: AWS EU (`eu-central-1`)
- Edge TLS Pflicht
- Verschluesselung at rest: managed_tde/volume_encrypted Pflicht
- Backup + Restore Drill als Teil der Betriebsroutine

## Abrechnung v1

- Manuell (Rechnung/SEPA)
- Billing-Automatisierung (Stripe/Chargebee) erst nach Pilot-Validierung

## Pilot-Erfolgskriterien

- Erste Nachricht nach Onboarding in < 30 Minuten
- Vollstaendiges Praxis-Onboarding in < 1 Werktag
- Keine offenen P1-Incidents > 24h

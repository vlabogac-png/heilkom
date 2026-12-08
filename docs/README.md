# HeilKom Dokumentation (v1)

Diese Dokumentation beschreibt **HeilKom v1** als Referenz-Implementierung fuer eine **DSGVO-orientierte** Kommunikationsplattform (Heilpraktiker <-> Patient) mit konservativem Retention-Modell, Audit-Trail und rollenbasierter Zugriffskontrolle.

Wichtig: Dieses Repo ist **keine Rechtsberatung**. Vor Produktivbetrieb sind DSFA, TOMs, AVV/Unterauftragsverarbeiter, Sicherheitskonzept und ein juristischer Review zwingend.

## Einstieg

1. Schnellstart (Lokal): `01_SCHNELLSTART.md`
2. Funktionalitaet/Scope: `02_FUNKTIONALITAET.md`
3. Security (Architektur + Kontrollen): `03_SICHERHEIT.md`
4. DSGVO/Retention/DSAR: `04_DSGVO.md`
5. API (Contracts, Fehlercodes): `05_API.md`
6. Frontend (Routes, Rollen, Dev-Login): `06_FRONTEND.md`
7. Tests (Backend, Frontend, E2E): `07_TESTS.md`
8. Betrieb/Deployment: `08_BETRIEB.md`
9. Release-Kandidat Runbook: `09_RELEASE_RC.md`
10. SaaS Offer (Managed v1): `10_SAAS_OFFER.md`
11. Onboarding Runbook: `11_ONBOARDING_RUNBOOK.md`
12. Support SLA (v1): `12_SUPPORT_SLA.md`
13. Observability: `13_OBSERVABILITY.md`
14. Alerting Matrix: `14_ALERTING_MATRIX.md`

## "On the Go" Pflege

Wenn du Features aenderst, aktualisiere die Doku direkt mit:

- **API-Aenderung**: `05_API.md` + ggf. `REFERENZ.md`
- **Security-relevant** (Auth, RBAC, WS, Audit, Retention): `03_SICHERHEIT.md` + `04_DSGVO.md`
- **Neue UI/Flows**: `06_FRONTEND.md`
- **Neues Runtime-Verhalten/Env**: `01_SCHNELLSTART.md` + `08_BETRIEB.md`
- **Neue Tests/Tools**: `07_TESTS.md`

Empfehlung: jede PR/Commit-Serie sollte mindestens **eine** Doku-Stelle anfassen, sobald sich Verhalten oder Interfaces aendern.

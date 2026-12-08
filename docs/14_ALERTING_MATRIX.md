# 14 Alerting Matrix (v1)

## P1 Alerts (sofort)

1. API down
- Bedingung: `/health` != ok fuer > 2 min
- Aktion: Pager + Incident aufmachen

2. DB down
- Bedingung: health check `db=error`
- Aktion: Pager + DB-Failover/Restore runbook

3. Worker stale
- Bedingung: kein erfolgreicher retention run > 2 Intervalle
- Aktion: Pager + Worker restart + root-cause

4. Backup failed
- Bedingung: letzter Backup-Job failed oder > 24h kein gueltiger Dump
- Aktion: Pager + sofortige Nachsicherung

## P2 Alerts (zeitnah)

1. Erhoehte 5xx
- Bedingung: 5xx Rate > 2% ueber 10 min
- Aktion: Ticket + Investigation innerhalb SLA

2. Latenzspitzen
- Bedingung: p95 fuer Kernendpunkte > 2s ueber 15 min
- Aktion: Ticket + Capacity/Query Analyse

3. WS Instabilitaet
- Bedingung: auffaellig hohe reconnect/disconnect Rate
- Aktion: Ticket + WS/Network Check

## Eskalationspfad

1. On-call Engineer
2. Incident Lead (bei P1 nach 15 min)
3. Produkt/Kommunikation (bei Kundenauswirkung)

## Nachbearbeitung

- Postmortem fuer jeden P1
- P2 nach Schweregrad mit Action Items
- Action Items mit Verantwortlichen und Due Date

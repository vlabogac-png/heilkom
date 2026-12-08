# 13 Observability (v1)

## Ziel

Fruehe Erkennung von Ausfaellen, Performanceproblemen und Compliance-relevanten Stoerungen.

## Signale

1. Metrics
- Endpoint: `/metrics`
- Kernmetriken:
  - `heilkom_http_requests_total{method,path,status}`
  - `heilkom_http_request_duration_seconds{method,path}`
  - `heilkom_ws_connections`
  - `heilkom_ws_events_total{direction,type}`

2. Logs
- Format: JSON (`HEILKOM_LOG_FORMAT=json`)
- keine PHI in Standard-Request-Logs
- zentrale Aggregation pro Umgebung (staging/prod)

3. Health
- Endpoint: `/health`
- erwartete Checks: `db`, `storage`

## Dashboard-Minimum

- API Latenz p50/p95 pro Endpointgruppe
- 4xx/5xx Rate
- WS Connections + Disconnects
- Worker run success/fail count
- Backup run success/fail count

## Alert-Quellen

- `/health` degraded
- 5xx Spike
- Worker stale
- Backup failed

## Betriebsregel

Jeder P1/P2 Incident muss mindestens ein korrelierbares Signal in Metrics oder Logs haben.

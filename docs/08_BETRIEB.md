# Betrieb / Deployment (v1.4)

## Komponenten

- `api`: FastAPI ASGI (REST + WebSocket)
- `worker`: Retention/Compliance Worker
- `web`: Nginx + SPA (same-origin)
- `db`: PostgreSQL (Compose) oder SQLite (lokal)
- `backup`: taeglicher PostgreSQL Dump (`pg_dump`, optional S3 Offsite)
- optional: SMTP catcher (Mailpit) in Dev

## Deployment-Modell

Empfohlen: same-origin (`web` reverse-proxied auf `api`).

Vorteile:

- kein CORS im Regelfall
- zentrale Security-Header in Nginx
- einfacheres Cookie/Token/WS-Routing

## Managed SaaS Zieltopologie (AWS EU)

Technische Zielplattform fuer v1 Launch:

- Region: `eu-central-1`
- Edge: ALB + ACM TLS
- Compute: ECS Fargate (`web`, `api`, `worker`)
- DB: RDS PostgreSQL (private subnets)
- Object Storage: S3 (`attachments`, `backups`)
- Secrets: AWS Secrets Manager
- Mail: SES (prod), Mailpit nur lokal/dev

IaC liegt unter:

- `infra/aws/terraform/main.tf`
- `infra/aws/terraform/variables.tf`
- `infra/aws/terraform/outputs.tf`
- `infra/aws/terraform/environments/staging.tfvars`
- `infra/aws/terraform/environments/prod.tfvars`

Wichtige Terraform-Optionen fuer Domain/TLS:

- `app_domain` = oeffentliche App-Domain
- `alb_certificate_arn` = bestehendes ACM Zertifikat (manuell verwaltet)
- alternativ: `manage_acm_certificate=true` + `route53_zone_id=<ZONE_ID>` fuer automatisches ACM DNS-Validation Setup
- bei gesetztem `route53_zone_id` legt Terraform auch Alias-Records (`A`/`AAAA`) fuer `app_domain` auf den ALB an

Terraform State-Trennung (wichtig):

- `staging` und `prod` duerfen nicht denselben State nutzen.
- Fuer den lokalen Terraform-Flow wird `default` aktuell fuer `staging` genutzt.
- `prod` muss in einem separaten Workspace geplant/applied werden.

```bash
cd infra/aws/terraform
terraform workspace select default   # staging
terraform plan -var-file=environments/staging.tfvars

terraform workspace select prod || terraform workspace new prod
terraform plan -var-file=environments/prod.tfvars
```

## Production Mindestkonfiguration

Vor Go-Live mindestens setzen:

- `HEILKOM_ENV=production`
- `HEILKOM_DEV_TOKEN_LOGIN=false`
- `HEILKOM_ALLOW_HEADER_AUTH=false`
- `HEILKOM_DATA_AT_REST_MODE=volume_encrypted|managed_tde`
- TLS-Termination am Edge/Ingress/LB mit
  - `X-Forwarded-Proto=https` Richtung `web`/`api`.

Wichtig:

- Bei `HEILKOM_ENV=production` bricht die API beim Start ab, wenn `HEILKOM_DEV_TOKEN_LOGIN=true`.
- Bei `HEILKOM_ENV=production` bricht die API beim Start ab, wenn `HEILKOM_ALLOW_HEADER_AUTH=true`.
- Bei `HEILKOM_ENV=production` bricht API/Worker beim Start ab, wenn `HEILKOM_DATA_AT_REST_MODE` fehlt.
- Bei aktiviertem HTTPS-Guard (`HEILKOM_REQUIRE_HTTPS=true` oder implizit in production)
  werden unsichere `/v1/*` Requests mit `https_required` abgewiesen.

## Storage Backends (Attachments, Avatar, Branding-Logo)

Backend waehlt Storage zur Laufzeit:

- `HEILKOM_STORAGE_BACKEND=local|s3` (default `local`)

### Local

- nutzt lokales Verzeichnis (`HEILKOM_UPLOAD_DIR`)
- geeignet fuer lokale Entwicklung/CI

### S3-kompatibel

Umgebungsvariablen:

- `HEILKOM_S3_BUCKET`
- `HEILKOM_S3_REGION`
- `HEILKOM_S3_ENDPOINT_URL` (z. B. MinIO, optional)
- `HEILKOM_S3_ACCESS_KEY`
- `HEILKOM_S3_SECRET_KEY`
- `HEILKOM_S3_FORCE_PATH_STYLE=true|false`

Empfehlung Produktion:

- IAM/least-privilege pro Tenant-Workload
- serverseitige Verschluesselung aktivieren
- private buckets + ausschliesslich signierter Backend-Zugriff

## Auth / Session Betrieb

- Access Token kurzlebig
- Refresh Token langlebiger, serverseitig gespeichert (`auth_refresh_tokens`)
- Access Token Claims additiv: `display_name`, `auth_method`, `sid`
- Passwortwechsel revokt alle anderen Sessions (via `sid`/refresh table)

## Settings APIs im Betrieb

Neu relevante Endpunkte:

- User: `/v1/users/me`, `/v1/users/me/avatar`, `/v1/users/me/sessions`
- Passwort: `/v1/auth/change-password`
- Branding: `/v1/tenants/me/branding`, `/v1/tenants/me/branding/logo`, `/v1/tenants/me/branding/reset`
- Patient privacy: `/v1/users/me/privacy-export`, `/v1/users/me/request-deletion`, `/v1/users/me/cancel-deletion`

Rollenregeln:

- Branding schreiben nur `PRACTICE_ADMIN`
- Patient privacy Aktionen nur `PATIENT`
- API erzwingt Tenant-Isolation serverseitig

## Deletion-Workflow (aktueller Freeze)

Im aktuellen Freeze:

- `POST /v1/users/me/request-deletion` setzt `PENDING_DELETION`, geplant `+14 Tage`
- `POST /v1/users/me/cancel-deletion` hebt Request auf
- Worker fuehrt geplante Loeschung als Anonymisierung + Zugriffssperre aus, sobald `deletion_scheduled_at` erreicht ist
- aktive Legal Holds blockieren die Ausfuehrung bis zur Aufhebung

## E-Mail Betrieb

### Lokal

- zwei Mailpit-Inboxes fuer getrennte Testpfade:
  - Practitioner/HP: `http://localhost:8025`
  - Patient: `http://localhost:8026`
- Routing lokal:
  - Empfaenger aus `HEILKOM_SMTP_PRACTITIONER_RECIPIENTS` gehen an das Practitioner-Mailpit
  - alle anderen E-Mails gehen an das Patient-Mailpit

### Produktion

- transaktionaler Provider empfohlen (SES/Postmark/Mailgun)
- SPF, DKIM, DMARC erforderlich
- Suppression Webhook endpoint vorhanden: `POST /v1/webhooks/email/suppressions`

Terraform/ECS SMTP-Verdrahtung:

- `smtp_host`, `smtp_port`, `smtp_tls` als API-Umgebungswerte
- `smtp_username_secret_arn`, `smtp_password_secret_arn` als optionale Secrets-Manager ARNs
- wenn `smtp_*_secret_arn` gesetzt sind, werden `HEILKOM_SMTP_USER` und `HEILKOM_SMTP_PASS` als ECS Secret-Umgebungsvariablen injiziert

## Logging / Observability

API-Responses tragen `X-Request-ID`.

Log-Konfiguration:

- `HEILKOM_LOG_FORMAT=json|plain`
- `HEILKOM_LOG_LEVEL=INFO|WARNING|ERROR|...`

JSON Log-Felder:

- `ts`, `request_id`, `method`, `path`, `status`, `duration_ms`

Keine Bodies/PHI in Request-Logs schreiben.

## Datenbank Backups (Compose Backup-Service)

`docker-compose.yml` enthaelt einen dedizierten `backup` Service.

Default-Verhalten:

- taeglicher Backup-Lauf (`HEILKOM_BACKUP_INTERVAL_SECONDS=86400`)
- gzip-komprimierte Dumps in `HEILKOM_BACKUP_DIR` (default `/backups`)
- lokale Retention ueber `HEILKOM_BACKUP_RETENTION_DAYS` (default `14`)

Optionale Offsite-Ablage (S3-kompatibel):

- `HEILKOM_BACKUP_S3_BUCKET`
- `HEILKOM_BACKUP_S3_PREFIX`
- `HEILKOM_BACKUP_S3_REGION`
- `HEILKOM_BACKUP_S3_ENDPOINT_URL` (z. B. MinIO)
- `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`

SaaS-Default fuer staging/prod:

- Offsite S3 Backup ist Pflicht
- S3 SSE ist Pflicht (`HEILKOM_BACKUP_S3_SSE=AES256` oder KMS)

Production-Guards:

- Lokale Backups in Production nur mit `HEILKOM_BACKUP_DIR_ENCRYPTED=true`
- S3 Uploads nutzen standardmaessig SSE (`HEILKOM_BACKUP_S3_SSE=AES256`)

Beispiel Restore:

```bash
gunzip -c /path/to/backup.sql.gz | psql -h <db-host> -U <db-user> -d <db-name>
```

Restore smoke script:

```bash
RESTORE_ADMIN_URL="postgresql://user:pass@host:5432/postgres" \
BACKUP_FILE="/tmp/latest.sql.gz" \
./scripts/restore-smoke.sh
```

## RTO / RPO Zielwerte (v1)

- Ziel-RPO: <= 24h
- Ziel-RTO: <= 4h

Diese Werte sind fuer den MVP konservativ und muessen mit Pilotkunden transparent abgestimmt werden.

## Retention / Worker

Worker-Funktionen u. a.:

- retention rules fuer conversations/records
- cleanup abgelaufener bzw. verbrauchter WS-Tickets

Betrieblich empfohlen:

- Intervall monitoren (`HEILKOM_RETENTION_INTERVAL_SECONDS`)
- Alerts fuer worker failures / deadlocks

## Migrationen

- Versioniert ueber `schema_migrations`
- aktuelle Settings-relevante Migrationen:
  - v9: users settings fields
  - v10: tenant_branding
  - v11: auth_refresh_tokens.session_label

## CI/CD

Wichtige Gates:

- Backend Tests
- Frontend Tests
- Frontend Build
- E2E

Vor Release immer alle Gates gruen halten und auf dem Ziel-Image smoke-testen.

Ergaenzende Deploy-Workflows:

- `.github/workflows/deploy-staging.yml`
- `.github/workflows/deploy-prod.yml`

Deploy-Regeln:

- Staging deployt automatisch nach erfolgreichem `CI`-Run auf `main` (oder manuell fuer gezielte Tests).
- Production deployt nur manuell und nur fuer Release-Tags `v*` (Environment-Approval erforderlich).

Release-Gate:

- `release.yml` publisht nur nach bestandenem `quality-gate` und bestandenem `staging-smoke-gate`.

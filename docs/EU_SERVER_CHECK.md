# EU Server Check & Datenresidenz
## HeilKom - DSGVO-konforme Hosting-Infrastruktur

**Version:** 1.0  
**Erstellungsdatum:** 2026-03-11  
**Letzte Aktualisierung:** 2026-03-11  

---

## 1. Zusammenfassung

HeilKom wird ausschließlich in **AWS EU-Regionen** betrieben. Alle personenbezogenen Daten bleiben innerhalb der EU/EWR und unterliegen den DSGVO-Bestimmungen.

| Komponente | AWS-Service | Region | Standort |
|------------|-------------|--------|----------|
| Web-Frontend | S3 + CloudFront | eu-central-1 | Frankfurt, Deutschland |
| API-Backend | ECS/Fargate | eu-central-1 | Frankfurt, Deutschland |
| Datenbank | RDS PostgreSQL | eu-central-1 | Frankfurt, Deutschland |
| Attachments | S3 | eu-central-1 | Frankfurt, Deutschland |
| Backups | S3 + Cross-Region | eu-central-1 + eu-west-1 | Frankfurt + Irland |

---

## 2. Detaillierte Infrastruktur-Übersicht

### 2.1 Compute

| Service | Beschreibung | Region | EU-konform |
|---------|--------------|--------|------------|
| AWS ECS/Fargate | Container-Orchestrierung | eu-central-1 | ✅ |
| AWS Lambda | Serverless Functions (falls verwendet) | eu-central-1 | ✅ |

### 2.2 Datenbank

| Service | Beschreibung | Region | EU-konform |
|---------|--------------|--------|------------|
| AWS RDS PostgreSQL | Primäre Datenbank | eu-central-1 | ✅ |
| RDS Read Replica | Read-Scaling (optional) | eu-central-1 | ✅ |

### 2.3 Storage

| Service | Beschreibung | Region | EU-konform |
|---------|--------------|--------|------------|
| AWS S3 (Primary) | Attachments, Backups | eu-central-1 | ✅ |
| AWS S3 (DR) | Disaster Recovery | eu-west-1 | ✅ |
| AWS EFS | Container-Volumes (falls verwendet) | eu-central-1 | ✅ |

### 2.4 Networking

| Service | Beschreibung | Region | EU-konform |
|---------|--------------|--------|------------|
| AWS VPC | Virtual Private Cloud | eu-central-1 | ✅ |
| AWS CloudFront CDN | Content Delivery | EU Edge Locations | ✅ |
| AWS Route 53 | DNS | Global (EU-konfiguriert) | ✅ |
| AWS ALB | Application Load Balancer | eu-central-1 | ✅ |

### 2.5 Security & Monitoring

| Service | Beschreibung | Region | EU-konform |
|---------|--------------|--------|------------|
| AWS KMS | Key Management | eu-central-1 | ✅ |
| AWS Secrets Manager | Secrets Management | eu-central-1 | ✅ |
| AWS CloudWatch | Monitoring & Logging | eu-central-1 | ✅ |
| AWS CloudTrail | API-Audit | eu-central-1 | ✅ |

---

## 3. AWS Compliance-Zertifikate

AWS erfüllt folgende relevante Compliance-Standards:

### 3.1 Datenschutz

| Zertifikat | Beschreibung | Status |
|------------|--------------|--------|
| ISO 27001 | Information Security Management | ✅ |
| ISO 27017 | Cloud Security | ✅ |
| ISO 27018 | Protection of PII in Public Clouds | ✅ |
| SOC 2 Type II | Security, Availability, Confidentiality | ✅ |
| BSI C5 | Cloud Computing Compliance | ✅ (Deutschland) |

### 3.2 EU-Spezifisch

| Zertifikat/Regulierung | Beschreibung | Status |
|------------------------|--------------|--------|
| DSGVO-Konformität | AWS Data Processing Addendum (DPA) | ✅ |
| EU Model Clauses | Standardvertragsklauseln | ✅ |
| EU-US Data Privacy Framework | (Falls relevante Dienste) | ✅ |

### 3.3 Healthcare

| Zertifikat | Beschreibung | Status |
|------------|--------------|--------|
| HIPAA | US-Gesetz (relevant für Referenz) | ✅ |
| HITRUST | Healthcare Security | ✅ |

---

## 4. AWS Data Processing Addendum (DPA)

### 4.1 Status

- [ ] AWS DPA akzeptiert und dokumentiert
- [ ] AVV mit AWS abgeschlossen

### 4.2 Wichtige Bestimmungen

AWS verpflichtet sich im DPA zu:
- Verarbeitung nur nach Weisung
- Angemessene technische und organisatorische Maßnahmen
- Unterstützung bei DSGVO-Compliance
- Keine Übermittlung in Drittländer ohne Zustimmung

### 4.3 DPA Akzeptieren

1. AWS Console öffnen
2. Navigation: Account → AWS Artifact
3. "Data Processing Addendum" akzeptieren
4. PDF herunterladen und archivieren

---

## 5. Regionale Datenverarbeitung

### 5.1 Datenfluss-Diagramm

```
┌─────────────────────────────────────────────────────────────────┐
│                        EU (Frankfurt, eu-central-1)             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │
│  │   CloudFront │───▶│     ALB      │───▶│  ECS/Fargate │      │
│  │   (EU Edge)  │    │              │    │   (Backend)  │      │
│  └──────────────┘    └──────────────┘    └──────┬───────┘      │
│                                                  │              │
│                    ┌─────────────────────────────┤              │
│                    │                             │              │
│                    ▼                             ▼              │
│            ┌──────────────┐            ┌──────────────┐        │
│            │ RDS Postgres │            │     S3       │        │
│            │   (Primary)  │            │ (Attachments)│        │
│            └──────────────┘            └──────┬───────┘        │
│                                                 │              │
│                                                 │ Replication  │
│                                                 ▼              │
│                                         ┌──────────────┐       │
│                                         │  S3 (DR)     │       │
│                                         │ eu-west-1    │       │
│                                         │ (Irland)     │       │
│                                         └──────────────┘       │
└─────────────────────────────────────────────────────────────────┘
```

### 5.2 Kein Datenfluss außerhalb der EU

✅ Alle Komponenten in EU-Regionen  
✅ Keine US-Services mit Datenzugriff  
✅ Support-Teams können EU-basiert angefordert werden  

---

## 6. Überprüfung der EU-Datenresidenz

### 6.1 Automatische Prüfung (CLI)

```bash
# Alle verwendeten AWS-Regionen auflisten
aws ec2 describe-regions --query "Regions[?OptInStatus=='opted-in' || OptInStatus=='opt-in-not-required'].RegionName" --output text

# S3 Bucket Locations
aws s3api list-buckets --query "Buckets[].Name" --output text | \
  xargs -I {} aws s3api get-bucket-location --bucket {}

# RDS Instances
aws rds describe-db-instances --query "DBInstances[].[DBInstanceIdentifier,AvailabilityZone]" --output table

# ECS Clusters
aws ecs list-clusters --query "clusterArns[]" --output text
```

### 6.2 Erwartete Ausgabe

Alle Services sollten `eu-central-1` oder `eu-west-1` zurückgeben.

### 6.3 CloudTrail-Audit

```bash
# Prüfen, ob API-Calls nur aus EU-Regionen kommen
aws cloudtrail lookup-events \
  --start-time $(date -u -v-7d +%Y-%m-%dT%H:%M:%SZ) \
  --query "Events[].{Time:EventTime,Region:CloudTrailEvent}" \
  --output json | jq '.[] | select(.Region | contains("eu-"))'
```

---

## 7. US-Gesetze und AWS

### 7.1 CLOUD Act

Der US CLOUD Act ermöglicht US-Behörden Zugriff auf Daten bei US-Cloud-Providern, auch wenn die Daten in der EU gespeichert sind.

### 7.2 AWS-Position

AWS hat folgende Schutzmaßnahmen:
- Transparenz: AWS benachrichtigt Kunden über behördliche Anfragen (soweit erlaubt)
- Widerspruch: AWS widerspricht Anfragen, die gegen EU-Recht verstoßen
- Jurisdiktions-Prüfung: AWS prüft die Rechtsmäßigkeit von Anfragen

### 7.3 Empfehlung

- Dokumentieren Sie, dass keine kritischen Staatsgeheimnisse verarbeitet werden
- Bei besonders sensiblen Daten: Juristische Einschätzung einholen
- Alternative: Betrachtung europäischer Cloud-Provider (Hetzner, OVH, etc.)

---

## 8. Checklist EU-Datenresidenz

### 8.1 Vor Go-Live

- [ ] Alle AWS-Services in EU-Regionen deployt
- [ ] S3 Bucket Policies auf EU beschränkt
- [ ] RDS in eu-central-1 konfiguriert
- [ ] CloudFront mit EU-Edge-Only (optional)
- [ ] AWS DPA akzeptiert
- [ ] AVV mit AWS unterzeichnet
- [ ] Keine US-Services aktiviert (z.B. keine US-Support-Tickets)

### 8.2 Laufend

- [ ] Monatliche Prüfung der verwendeten Regionen
- [ ] CloudTrail auf ungewöhnliche Zugriffe prüfen
- [ ] Bei neuen AWS-Services: EU-Region prüfen

---

## 9. Alternative EU-Provider (Fallback)

Sollte AWS nicht mehr DSGVO-konform sein, sind folgende EU-Provider Alternativen:

| Provider | Sitz | DSGVO-konform | Bemerkung |
|----------|------|---------------|-----------|
| Hetzner | Deutschland | ✅ | Günstig, gute Performance |
| OVHcloud | Frankreich | ✅ | Große EU-Cloud |
| Scaleway | Frankreich | ✅ | Modern, EU-fokussiert |
| IONOS | Deutschland | ✅ | Deutsche Telekom |
| Exoscale | Schweiz | ✅ | Amano |

---

## 10. Dokumentation

### 10.1 Archivierte Dokumente

- [ ] AWS DPA (PDF)
- [ ] AVV mit AWS (unterzeichnet)
- [ ] AWS SOC 2 Report (via AWS Artifact)
- [ ] ISO 27001 Zertifikat (via AWS Artifact)

### 10.2 Verantwortliche

| Rolle | Name | Datum der letzten Prüfung |
|-------|------|---------------------------|
| DevOps | | |
| DPO | | |
| Management | | |

---

## 11. Historie

| Datum | Version | Änderung | Autor |
|-------|---------|----------|-------|
| 2026-03-11 | 1.0 | Initiale Version | System |

---

*Hinweis: Dieses Dokument muss regelmäßig aktualisiert werden, insbesondere bei Infrastruktur-Änderungen.*

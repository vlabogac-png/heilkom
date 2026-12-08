# Backup-Konzept
## HeilKom - DSGVO-konforme Datensicherung

**Version:** 1.0  
**Erstellungsdatum:** 2026-03-11  
**Letzte Aktualisierung:** 2026-03-11  

---

## 1. Zielsetzung

Dieses Dokument beschreibt die Backup-Strategie für HeilKom und stellt sicher, dass:
- Datenverluste minimiert werden
- RPO (Recovery Point Objective) und RTO (Recovery Time Objective) eingehalten werden
- Backups DSGVO-konform (verschlüsselt) sind
- Regelmäßige Tests der Wiederherstellung durchgeführt werden

---

## 2. Datenklassifikation

| Datenart | Wichtigkeit | RPO | RTO |
|----------|-------------|-----|-----|
| Produktionsdatenbank (PostgreSQL) | Kritisch | 1 Stunde | 4 Stunden |
| Attachments (S3/Object Storage) | Kritisch | 24 Stunden | 8 Stunden |
| Konfiguration | Mittel | 24 Stunden | 2 Stunden |
| Logs | Niedrig | 24 Stunden | 24 Stunden |

---

## 3. Backup-Strategie

### 3.1 Datenbank-Backups (PostgreSQL)

#### 3.1.1 Automatische Backups

| Typ | Häufigkeit | Aufbewahrung | Speicherort |
|-----|------------|--------------|-------------|
| Vollbackup | Täglich (02:00 UTC) | 30 Tage | AWS S3 (EU) |
| Inkrementell | Stündlich | 7 Tage | AWS S3 (EU) |
| WAL-Archivierung | Kontinuierlich | 7 Tage | AWS S3 (EU) |

#### 3.1.2 Backup-Methode

```bash
# PostgreSQL Backup mit pg_dump
pg_dump -Fc -Z9 heilkom_db > backup_$(date +%Y%m%d_%H%M%S).dump

# Oder für AWS RDS: Automated Backups aktivieren
# - Point-in-Time Recovery (PITR) aktiviert
# - Backup Retention Period: 30 Tage
```

#### 3.1.3 Verschlüsselung

- Alle Backups werden **clientseitig verschlüsselt** (AES-256)
- Backup-Keys werden in AWS KMS verwaltet
- Zugriff auf Backup-Keys ist auf autorisiertes Personal beschränkt

### 3.2 Object Storage Backups (S3)

#### 3.2.1 S3 Versioning

- S3 Versioning ist **aktiviert** für alle Attachment-Buckets
- Versehentliches Löschen kann rückgängig gemacht werden

#### 3.2.2 Cross-Region Replication

- Replikation in sekundäre AWS-Region (eu-west-1, Irland)
- Asynchrone Replikation (typisch < 15 Minuten Verzögerung)

#### 3.2.3 Lifecycle Policy

| Objekt-Alter | Aktion |
|--------------|--------|
| 0-90 Tage | S3 Standard |
| 90-365 Tage | S3 Standard-IA (Infrequent Access) |
| > 365 Tage | S3 Glacier Deep Archive |
| > 10 Jahre | Löschung (gemäß Retention Policy) |

### 3.3 Konfigurations-Backups

- Docker Compose Dateien
- Umgebungsvariablen (ohne Secrets!)
- Nginx-Konfiguration
- Infrastructure-as-Code (Terraform/CloudFormation)

```bash
# Beispiel: Konfiguration exportieren
tar -czvf config_backup_$(date +%Y%m%d).tar.gz \
  docker-compose.yml \
  infra/ \
  --exclude='*.env' \
  --exclude='*secret*'
```

---

## 4. Backup-Storage und Datenlokalität

### 4.1 Primärer Speicherort

- **Region:** AWS eu-central-1 (Frankfurt, Deutschland)
- **Provider:** Amazon Web Services (AWS)
- **Zertifizierungen:** ISO 27001, SOC 2, BSI C5

### 4.2 Sekundärer Speicherort (Disaster Recovery)

- **Region:** AWS eu-west-1 (Irland)
- **Zweck:** Georedundanz für Katastrophenfall

### 4.3 DSGVO-Konformität

✅ Alle Backups liegen in der **EU / EWR**  
✅ Keine Übertragung in unsichere Drittstaaten  
✅ AVV mit AWS abgeschlossen  

---

## 5. Wiederherstellung (Recovery)

### 5.1 Datenbank-Wiederherstellung

#### Vollständige Wiederherstellung

```bash
# 1. Neue Datenbank erstellen
createdb heilkom_db_restore

# 2. Backup wiederherstellen
pg_restore -d heilkom_db_restore backup_20260311.dump

# 3. Anwendung auf neue DB umschalten
# (Docker Compose Umgebungsvariable ändern)
```

#### Point-in-Time Recovery (PITR)

```bash
# Für AWS RDS:
# 1. Neue RDS-Instanz von Snapshot erstellen
# 2. Point-in-Time angeben (z.B. 2026-03-11 14:30:00 UTC)
# 3. Nach Fertigstellung: Verbindung umschalten
```

### 5.2 Object Storage Wiederherstellung

```bash
# Einzelne Datei wiederherstellen (S3 Versioning)
aws s3api get-object \
  --bucket heilkom-attachments \
  --key path/to/file \
  --version-id <version-id> \
  restored_file

# Bulk-Wiederherstellung von Cross-Region
aws s3 sync s3://heilkom-attachments-dr/ s3://heilkom-attachments/
```

### 5.3 RTO-Überprüfung

| Szenario | Erwartete RTO | Verantwortlich |
|----------|---------------|----------------|
| Einzelner Datensatz | < 1 Stunde | DevOps |
| Komplette DB | < 4 Stunden | DevOps |
| Komplettes System | < 8 Stunden | DevOps + AWS Support |

---

## 6. Backup-Tests

### 6.1 Test-Zeitplan

| Test-Art | Häufigkeit | Verantwortlich | Dokumentation |
|----------|------------|----------------|---------------|
| DB-Restore Test | Monatlich | DevOps | Restore-Log |
| Vollständiger DR-Test | Quartalsweise | DevOps + Management | DR-Report |
| Backup-Integrität | Wöchentlich (automatisch) | System | Alert bei Fehler |

### 6.2 Test-Protokoll

```markdown
## Backup-Test vom [DATUM]

**Durchgeführt von:** [Name]
**Backup-Datum:** [Datum des verwendeten Backups]
**Backup-Größe:** [Größe]
**Wiederherstellungszeit:** [Zeit]
**Ergebnis:** [Erfolg/Teilweise/Fehlgeschlagen]
**Probleme:** [Beschreibung]
**Maßnahmen:** [Falls Probleme]
```

---

## 7. Zugriffskontrolle

### 7.1 Berechtigungen

| Rolle | Zugriff auf Backups | Aktionen |
|------|---------------------|----------|
| DevOps Admin | Ja | Erstellen, Wiederherstellen, Löschen |
| Developer | Nein | - |
| DPO | Lesend | Audit, Einsehen |

### 7.2 Audit-Logging

Alle Backup-Operationen werden protokolliert:
- Wer hat wann welches Backup erstellt/gelöscht/wiederhergestellt?
- Logs werden für 2 Jahre aufbewahrt

---

## 8. Aufbewahrungsfristen

| Datenart | Produktions-Aufbewahrung | Backup-Aufbewahrung | Grund |
|----------|-------------------------|---------------------|-------|
| Patienten-Kommunikation | 10 Jahre | 10 Jahre | Dokumentationspflicht |
| Audit-Logs | 2 Jahre | 2 Jahre | Nachweis |
| Einladungsdaten | Bis zur Annahme + 1 Jahr | 1 Jahr | Betrugsschutz |
| Technische Logs | 30 Tage | 7 Tage | Debugging |

---

## 9. Notfallplan

### 9.1 Verantwortlichkeiten

| Rolle | Name | Telefon | E-Mail |
|-------|------|---------|--------|
| Primary On-Call | | | |
| Secondary On-Call | | | |
| Management | | | |
| DPO | | | |

### 9.2 Eskalation

1. **Stufe 1:** On-Call Engineer (15 Min Reaktionszeit)
2. **Stufe 2:** DevOps Lead (30 Min)
3. **Stufe 3:** CTO/Management (1 Std)
4. **Stufe 4:** Externer AWS Support (bei Infrastruktur-Problem)

---

## 10. Checklist vor Go-Live

- [ ] AWS RDS Automated Backups aktiviert
- [ ] RDS Backup Retention auf 30 Tage gesetzt
- [ ] Point-in-Time Recovery (PITR) aktiviert
- [ ] S3 Versioning für Attachment-Bucket aktiviert
- [ ] S3 Cross-Region Replication konfiguriert
- [ ] Backup-Verschlüsselung (KMS) aktiviert
- [ ] Backup-Monitoring und Alerting eingerichtet
- [ ] Erster Restore-Test erfolgreich durchgeführt
- [ ] AVV mit AWS abgeschlossen
- [ ] Backup-Verantwortliche benannt und geschult

---

## 11. Historie

| Datum | Version | Änderung | Autor |
|-------|---------|----------|-------|
| 2026-03-11 | 1.0 | Initiale Version | System |

---

*Hinweis: Dieses Dokument muss an die tatsächliche Infrastruktur angepasst und regelmäßig aktualisiert werden.*

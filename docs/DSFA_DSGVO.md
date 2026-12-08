# Datenschutz-Folgenabschätzung (DSFA)
## HeilKom - DSGVO-konforme Kommunikationsplattform für Heilpraktiker

**Dokument-Version:** 1.0  
**Erstellungsdatum:** 2026-03-11  
**Letzte Aktualisierung:** 2026-03-11  
**Verantwortlicher:** Betreiber / Heilpraktiker Praxis  
**Datenbeauftragter (DPO):** [Name einfügen]  

---

## 1. Einleitung

### 1.1 Zweck dieser DSFA

Diese Datenschutz-Folgenabschätzung (DSFA) gemäß Art. 35 DSGVO dokumentiert die Analyse der Datenverarbeitungsvorgänge in HeilKom und bewertet die Risiken für die Rechte und Freiheiten betroffener Personen (Patienten).

### 1.2 Auslöser der DSFA

Die DSFA ist erforderlich, da HeilKom:
- Gesundheitsdaten (Art. 9 DSGVO) verarbeitet
- Eine systematische und umfangreiche Bewertung persönlicher Aspekte ermöglicht
- Neue Technologien für die Verarbeitung einsetzt
- Einen hohen Risikograd für die Rechte und Freiheiten natürlicher Personen birgt

### 1.3 Anwendungsbereich

Diese DSFA betrifft den Betrieb von HeilKom als:
- **SaaS-Lösung** für Heilpraktiker-Praxen
- **Kommunikationsplattform** zwischen Heilpraktikern und Patienten
- **Dokumentationssystem** für Behandlungskommunikation

---

## 2. Systematische Beschreibung der Verarbeitungsvorgänge

### 2.1 Art der Verarbeitung

| Verarbeitungstätigkeit | Beschreibung |
|------------------------|--------------|
| Authentifizierung | E-Mail-basierte Anmeldung mit OTP-Verfahren |
| Kommunikation | Austausch von Textnachrichten und Anhängen |
| Dokumentation | 10-jährige Aufbewahrung der Kommunikation |
| Auskunftserteilung | DSAR-Export für Patienten |
| Sicherheitsüberwachung | Protokollierung sicherheitsrelevanter Events |

### 2.2 Datenkategorien

#### 2.2.1 Personenbezogene Daten (Art. 4 Nr. 1 DSGVO)

| Kategorie | Beispiele | Quelle |
|-----------|-----------|--------|
| Identifikationsdaten | E-Mail-Adresse, Name | Patient |
| Kommunikationsdaten | Nachrichteninhalte, Anhänge | Patient/Heilpraktiker |
| Metadaten | Zeitstempel, IPs, Device-Info | System |
| Einladungsdaten | Invite-Token, Status | System |
| Audit-Daten | Ereignisprotokolle | System |

#### 2.2.2 Besondere Kategorien (Art. 9 DSGVO)

| Kategorie | Beispiele | Speicherdauer |
|-----------|-----------|---------------|
| Gesundheitsdaten | Symptome, Diagnosen, Therapieempfehlungen | 10 Jahre |
| Behandlungsrelevante Kommunikation | Anamnese, Therapieverlauf | 10 Jahre |

### 2.3 Verarbeitungszwecke und Rechtsgrundlagen

| Zweck | Rechtsgrundlage | Art. 6 DSGVO |
|-------|-----------------|--------------|
| Vertragserfüllung | Behandlungsvertrag | Art. 6 Abs. 1 lit. b |
| Rechtliche Pflichten | Dokumentationspflicht | Art. 6 Abs. 1 lit. c |
| Berechtigtes Interesse | IT-Sicherheit | Art. 6 Abs. 1 lit. f |
| Einwilligung | Optional: Newsletter | Art. 6 Abs. 1 lit. a |

**Für Gesundheitsdaten (Art. 9 DSGVO):**
- Art. 9 Abs. 2 lit. h i.V.m. Art. 9 Abs. 3 (Gesundheitsfürsorge)
- Heilpraktikergesetz (Berufsgeheimnis)

### 2.4 Empfänger der Daten

| Empfängerkategorie | Zweck | EU/DSGVO-konform |
|--------------------|------|------------------|
| Heilpraktiker | Behandlungszwecke | Ja |
| Praxispersonal | Administrative Aufgaben | Ja (Rollenbasiert) |
| Cloud-Provider (AWS) | Hosting | Ja (EU-Region) |
| Backup-Dienstleister | Datensicherung | Ja (AVV erforderlich) |

### 2.5 Datenflüsse

```
[Patient] ──HTTPS──> [HeilKom Frontend] ──API──> [Backend] ──> [PostgreSQL]
                              │                      │              │
                              └───── Nginx ──────────┘              │
                                      │                             │
                               [AWS eu-central-1] ◄─────────────────┘
                                      │
                               [S3/Backup]
```

### 2.6 Übermittlungen in Drittländer

**Keine Übermittlung in unsichere Drittstaaten.**  
Hosting ausschließlich in AWS EU-Regionen (eu-central-1, Frankfurt).

---

## 3. Bewertung der Notwendigkeit und Verhältnismäßigkeit

### 3.1 Notwendigkeit der Verarbeitung

| Verarbeitung | Notwendig? | Begründung |
|--------------|------------|------------|
| E-Mail-Authentifizierung | Ja | Sichere Identifizierung ohne Passwort-Risiken |
| Nachrichteninhalte | Ja | Kernzweck der Plattform |
| 10-Jahre-Aufbewahrung | Ja | Gesetzliche Dokumentationspflicht (HeilprG, §630f BGB) |
| Anhänge | Ja | Medizinische Dokumente sind Behandlungsrelevant |
| Audit-Logs | Ja | Nachvollziehbarkeit, Sicherheitsanforderungen |

### 3.2 Verhältnismäßigkeit

#### 3.2.1 Geeignetheit
- Die Plattform erfüllt den Zweck einer sicheren, DSGVO-konformen Kommunikation
- DSGVO-konforme DSAR-Prozesse sind implementiert

#### 3.2.2 Erforderlichkeit
- Keine Alternative mit weniger Datenverarbeitung möglich
- E-Mail-basierte Authentifizierung ist datensparsam (keine weiteren PII)

#### 3.2.3 Angemessenheit
- Abwägung zwischen Behandlungsqualität und Datenschutz
- Patient stimmt der Nutzung zu (explizit bei erster Kommunikation)
- Heilpraktiker unterliegt Berufsgeheimnis

### 3.3 Datenminimierung (Art. 5 Abs. 1 lit. c)

**Umgesetzt durch:**
- Minimale Pflichtfelder (nur E-Mail für Authentifizierung)
- Keine überflüssigen Profildaten
- Automatische Löschung nach Ablauf der Aufbewahrungsfrist

---

## 4. Bewertung der Risiken

### 4.1 Risikomatrix

| Risikokategorie | Eintrittswahrscheinlichkeit | Schadensschwere | Gesamtrisiko |
|-----------------|----------------------------|-----------------|--------------|
| Datenpanne (unbefugter Zugriff) | Mittel | Hoch | **Hoch** |
| Datenverlust | Niedrig | Hoch | **Mittel** |
| Identitätsdiebstahl | Niedrig | Hoch | **Mittel** |
| Diskriminierung durch Datenleck | Niedrig | Sehr hoch | **Hoch** |
| Verletzung Berufsgeheimnis | Niedrig | Sehr hoch | **Hoch** |

### 4.2 Detaillierte Risikoanalyse

#### Risiko 1: Datenpanne (Data Breach)

**Szenario:** Angreifer verschafft sich Zugriff auf Patientendaten

| Aspekt | Bewertung |
|--------|-----------|
| Eintrittswahrscheinlichkeit | Mittel (Webanwendungen sind Angriffsziel) |
| Schadensschwere | Hoch (Gesundheitsdaten sind sensibel) |
| Betroffene Rechte | Art. 8 EMRK (Privatsphäre), Art. 21 DSGVO |
| Potenzielle Folgen | Rufschädigung, Diskriminierung, Erpressung |

**Risikomindernde Maßnahmen:** Siehe Abschnitt 5

#### Risiko 2: Datenverlust

**Szenario:** Technischer Ausfall führt zu Datenverlust

| Aspekt | Bewertung |
|--------|-----------|
| Eintrittswahrscheinlichkeit | Niedrig |
| Schadensschwere | Hoch (Beweislastumkehr, Behandlungsrisiko) |
| Betroffene Rechte | Recht auf Dokumentationssicherheit |

#### Risiko 3: Unbefugte Einsichtnahme durch Personal

**Szenario:** Praxispersonal ohne Berechtigung sieht Patientendaten

| Aspekt | Bewertung |
|--------|-----------|
| Eintrittswahrscheinlichkeit | Mittel |
| Schadensschwere | Mittel |
| Betroffene Rechte | Informationelle Selbstbestimmung |

---

## 5. Maßnahmen zur Risikominderung

### 5.1 Technische Maßnahmen (TOM nach Art. 32 DSGVO)

#### 5.1.1 Zugangskontrolle

| Maßnahme | Status | Beschreibung |
|----------|--------|--------------|
| JWT-Authentifizierung | ✅ Implementiert | RS256-signierte Tokens mit JWKS |
| Rollenbasierte Zugriffskontrolle | ✅ Implementiert | Purpose-Checks vor Datenzugriff |
| Tenant-Isolation | ✅ Implementiert | Strikte Trennung in Queries |
| Session-Timeout | ✅ Implementiert | Automatische Abmeldung bei Inaktivität |
| Rate Limiting | ✅ Implementiert | Schutz vor Brute-Force |
| Device Key Registrierung | ✅ Implementiert | Pro Browser/Geraet eigener Public Key |

#### 5.1.2 Datensicherheit

| Maßnahme | Status | Beschreibung |
|----------|--------|--------------|
| TLS 1.3 | ✅ Implementiert | Verschlüsselte Übertragung |
| Hash-verketteter Audit-Trail | ✅ Implementiert | Manipulationssichere Protokollierung |
| CSP/Security Headers | ✅ Implementiert | Schutz vor XSS/Clickjacking |
| No-store Cache-Control | ✅ Implementiert | Kein Caching sensibler Daten |
| Endgeraetebasierte Nachrichtenverschluesselung | ✅ Implementiert | Chat-Text und Chat-Anhaenge werden clientseitig verschluesselt |
| Recovery-Wrap | ✅ Implementiert | Wiederherstellung bei geloeschtem Browser-Speicher |

#### 5.1.3 Verfügbarkeit

| Maßnahme | Status | Beschreibung |
|----------|--------|--------------|
| Container-basierte Architektur | ✅ Implementiert | Docker/Kubernetes-ready |
| Datenbank-Backups | ⚠️ Betrieblich | Regelmäßige Sicherungen erforderlich |
| Health-Checks | ✅ Implementiert | Monitoring-Endpunkte |

#### 5.1.4 Datensparsamkeit

| Maßnahme | Status | Beschreibung |
|----------|--------|--------------|
| Minimale Datenerhebung | ✅ Implementiert | Nur E-Mail als Pflichtfeld |
| Automatische Löschung | ✅ Implementiert | Nach 10 Jahren |
| Anonymisierung bei Löschung | ✅ Implementiert | PII wird bei DSAR-Löschung anonymisiert |

### 5.2 Organisatorische Maßnahmen

| Maßnahme | Status | Verantwortlich |
|----------|--------|----------------|
| Datenschutzrichtlinie | ✅ Vorhanden | DPO |
| Verarbeitungsverzeichnis | ⚠️ Zu erstellen | Betreiber |
| AVV mit Unterauftragsverarbeitern | ⚠️ Zu erstellen | Betreiber |
| Schulungen für Praxispersonal | ⚠️ Betrieblich | Praxisinhaber |
| Incident-Response-Plan | ✅ Vorhanden | docs/security-runbook.md |
| Datenpannen-Meldeprozess | ✅ Implementiert | 72h-Notification-System |

### 5.3 Datensicherheit bei Übertragung

| Maßnahme | Implementierung |
|----------|-----------------|
| HTTPS erzwingen | Nginx Redirect |
| HSTS | Strict-Transport-Security Header |
| Zertifikate | Let's Encrypt / AWS ACM |

### 5.4 Datensicherheit bei Speicherung

| Maßnahme | Status |
|----------|--------|
| DB-Verschlüsselung at-rest | ⚠️ AWS RDS Encryption aktivieren |
| S3-Verschlüsselung | ⚠️ AWS S3 SSE aktivieren |
| Backup-Verschlüsselung | ⚠️ Betrieblich sicherstellen |

---

## 6. Datenschutz durch Gestaltung (Art. 25 DSGVO)

### 6.1 Privacy by Design

| Prinzip | Umsetzung in HeilKom |
|---------|---------------------|
| Datensparsamkeit | Minimale Pflichtfelder |
| Transparenz | Privacy Policy, Data Rights Page |
| Intervenierbarkeit | DSAR-Export, Löschungsantrag |
| Nicht-Verknüpfbarkeit | Tenant-Isolation |

### 6.2 Privacy by Default

| Einstellung | Default-Wert | Begründung |
|-------------|--------------|------------|
| Sichtbarkeit | Nur beteiligte Parteien | Need-to-know |
| Aufbewahrung | 10 Jahre | Gesetzliche Pflicht |
| Legal Hold | Deaktiviert | Nur bei Bedarf |

---

## 7. Betroffenenrechte

### 7.1 Implementierte Rechte

| Recht | Art. DSGVO | Implementierung |
|-------|------------|-----------------|
| Auskunft | Art. 15 | `/v1/users/me/privacy-export` |
| Berichtigung | Art. 16 | Über Heilpraktiker |
| Löschung | Art. 17 | `POST /v1/users/me/request-deletion` |
| Einschränkung | Art. 18 | Legal Hold |
| Datenübertragbarkeit | Art. 20 | DSAR-Export (JSON) |
| Widerspruch | Art. 21 | Löschungsantrag |

### 7.2 Fristen

| Anliegen | Frist | Implementierung |
|----------|-------|-----------------|
| DSAR-Auskunft | 30 Tage | ✅ Automatisierter Export |
| Datenpannen-Meldung | 72 Stunden | ✅ Notification-System |
| Löschungsantrag | 14 Tage Widerruf | ✅ Pending-Deletion-Workflow |

---

## 8. Datenpannen-Management

### 8.1 Erkennung

HeilKom protokolliert automatisch:
- Fehlgeschlagene Authentifizierungsversuche
- Unbefugte Zugriffsversuche
- Anomalien in Zugriffsmustern
- System-Sicherheitsereignisse

### 8.2 Meldung

| Empfänger | Frist | Verantwortlich |
|-----------|-------|----------------|
| Behörde (LfDI/BfDI) | 72h | DPO |
| Betroffene Patienten | Ohne Verzögerung | Heilpraktiker |

### 8.3 Dokumentation

Alle Datenpannen werden dokumentiert in:
- Breach-Incident-System (Datenbank)
- Mit: Beschreibung, Auswirkung, Maßnahmen, Status

---

## 9. Bewertung und Fazit

### 9.1 Risikobewertung nach Maßnahmen

| Risiko | Vor Maßnahmen | Nach Maßnahmen | Restrisiko |
|--------|---------------|----------------|------------|
| Datenpanne | Hoch | Mittel | Akzeptabel |
| Datenverlust | Mittel | Niedrig | Akzeptabel |
| Identitätsdiebstahl | Mittel | Niedrig | Akzeptabel |
| Diskriminierung | Hoch | Niedrig | Akzeptabel |

### 9.2 Fazit

Nach Durchführung dieser Datenschutz-Folgenabschätzung und Implementierung der genannten Maßnahmen ist der Betrieb von HeilKom **mit vertretbarem Risiko** möglich, sofern:

1. ✅ Alle technischen Maßnahmen implementiert sind
2. ⚠️ AVV mit Unterauftragsverarbeitern abgeschlossen sind
3. ⚠️ Regelmäßige Schulungen durchgeführt werden
4. ⚠️ Backups verschlüsselt und getestet sind
5. ✅ Incident-Response-Prozesse etabliert sind

### 9.3 Empfehlungen

| Priorität | Maßnahme | Frist |
|-----------|----------|-------|
| Hoch | AVV mit AWS abschließen | Vor Go-Live |
| Hoch | Verschlüsselung at-rest aktivieren | Vor Go-Live |
| Mittel | Schulungskonzept erstellen | 30 Tage nach Go-Live |
| Mittel | Backup-Tests durchführen | 14 Tage nach Go-Live |
| Niedrig | Penetration Test | 90 Tage nach Go-Live |

---

## 10. Genehmigung

| Rolle | Name | Datum | Unterschrift |
|-------|------|-------|--------------|
| Verantwortlicher | | | |
| Datenschutzbeauftragter | | | |
| IT-Sicherheitsbeauftragter | | | |

---

## 11. Anlagen

- Anlage A: Verarbeitungsverzeichnis
- Anlage B: AVV-Vorlage
- Anlage C: Incident-Response-Plan
- Anlage D: Backup-Konzept
- Anlage E: Schulungsunterlagen

---

## 12. Historie

| Datum | Version | Änderung | Autor |
|-------|---------|----------|-------|
| 2026-03-11 | 1.0 | Initiale DSFA erstellt | System |

---

*Hinweis: Diese DSFA ist eine Vorlage und muss an die spezifischen Gegebenheiten der jeweiligen Praxis/Instanz angepasst werden. Sie ersetzt keine Rechtsberatung.*

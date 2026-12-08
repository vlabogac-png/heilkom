# Auftragsverarbeitungsvertrag (AVV)
## Vorlage für Unterauftragsverarbeiter

**Stand:** März 2026

---

## Vorbemerkung

Dieser AVV-Entwurf dient als Grundlage für Verträge mit Unterauftragsverarbeitern gemäß Art. 28 DSGVO. Er muss an die spezifischen Gegebenheiten angepasst und rechtlich geprüft werden.

---

# AUFTRAGSVERARBEITUNGSVERTRAG

zwischen

**Auftraggeber (Verantwortlicher):**

Name: _________________________________________________

Anschrift: _____________________________________________

E-Mail: _______________________________________________

Telefon: ______________________________________________

- im Folgenden "Auftraggeber" -

und

**Auftragnehmer (Unterauftragsverarbeiter):**

Name: _________________________________________________

Anschrift: _____________________________________________

E-Mail: _______________________________________________

Telefon: ______________________________________________

- im Folgenden "Auftragnehmer" -

---

## § 1 Gegenstand des Vertrages

(1) Der Auftragnehmer verarbeitet personenbezogene Daten im Auftrag des Auftraggebers nach Maßgabe dieses Vertrages, der geltenden Datenschutzgesetze und der getroffenen technischen und organisatorischen Maßnahmen.

(2) Gegenstand des Auftrags ist die Erbringung folgender Dienstleistungen:

- [ ] Hosting / Cloud-Infrastruktur
- [ ] Datenbank-Services
- [ ] Speicher-Services (Object Storage)
- [ ] Backup-Services
- [ ] Sonstiges: _______________________________________

(3) Der Auftrag umfasst folgende Datenarten:

| Datenkategorie | Beispiele | Besondere Kategorien (Art. 9)? |
|----------------|-----------|-------------------------------|
| Kommunikationsdaten | Nachrichten, Anhänge | Ja (Gesundheitsdaten) |
| Identifikationsdaten | E-Mail, Name | Nein |
| Technische Daten | IPs, Logs | Nein |

(4) Der Kreis der betroffenen Personen umfasst:
- Patienten der Heilpraktiker-Praxis
- Praxispersonal

---

## § 2 Dauer des Auftrags

(1) Dieser Vertrag beginnt am ______________ und endet am ______________.

(2) Die Kündigung ist mit einer Frist von _____ Monaten zum Monatsende möglich.

(3) Nach Beendigung hat der Auftragnehmer alle personenbezogenen Daten an den Auftraggeber zu übermitteln oder zu löschen, es sei denn, gesetzliche Aufbewahrungspflichten stehen entgegen.

---

## § 3 Weisungsgebundenheit

(1) Der Auftragnehmer verarbeitet die Daten ausschließlich nach Weisung des Auftraggebers, soweit nicht durch Gesetz etwas anderes vorgesehen ist.

(2) Weisungen hat der Auftraggeber in Textform zu erteilen.

(3) Änderungen des Auftragsgegenstands bedürfen der schriftlichen Vereinbarung.

---

## § 4 Pflichten des Auftragnehmers

Der Auftragnehmer ist verpflichtet:

1. **Daten nur im Rahmen des Auftrags** und nach Weisung des Auftraggebers zu verarbeiten

2. **Vertraulichkeit** gemäß Art. 28 Abs. 3 lit. b DSGVO zu wahren:
   - Personen, die Zugang zu Daten haben, sind vertraglich zur Vertraulichkeit verpflichtet
   - Zugriff erfolgt nur nach dem Need-to-know-Prinzip

3. **Technische und organisatorische Maßnahmen** gemäß Art. 32 DSGVO zu ergreifen:
   - Zugangskontrolle
   - Datenträgerkontrolle
   - Speicherkontrolle
   - Benutzerkontrolle
   - Übermittlungskontrolle
   - Eingabekontrolle
   - Auftragskontrolle
   - Verfügbarkeitskontrolle
   - Trennungskontrolle

4. **Subunternehmer** nur mit vorheriger Zustimmung des Auftraggebers einzusetzen (Art. 28 Abs. 2 DSGVO)

5. **Auskunft** zu geben über:
   - Kategorien der verarbeiteten Daten
   - Standorte der Datenverarbeitung
   - Einsätze von Subunternehmern

6. **Kontrollrechte** des Auftraggebers zu ermöglichen (Art. 28 Abs. 3 lit. h DSGVO)

7. **Datenpannen** unverzüglich zu melden (Art. 33 DSGVO):
   - Innerhalb von 24 Stunden nach Bekanntwerden
   - Mit Angabe der Art der Verletzung, betroffenen Datenkategorien und Personen

8. **Löschung/Rückgabe** nach Beendigung des Auftrags

---

## § 5 Technische und Organisatorische Maßnahmen (TOM)

Der Auftragnehmer gewährleistet folgende Maßnahmen:

### 5.1 Zugangskontrolle

| Maßnahme | Implementierung |
|----------|-----------------|
| Authentifizierung | Multi-Factor Authentication |
| Passwort-Richtlinien | Mindestens 12 Zeichen, Komplexität |
| Zugriffsbegrenzung | Rollenbasierte Zugriffskontrolle (RBAC) |
| Session-Management | Automatische Abmeldung bei Inaktivität |

### 5.2 Datenträgerkontrolle

| Maßnahme | Implementierung |
|----------|-----------------|
| Physischer Zugang | Zutrittskontrolle, Videoüberwachung |
| Datenvernichtung | Zertifizierte Löschung vor Entsorgung |

### 5.3 Speicherkontrolle

| Maßnahme | Implementierung |
|----------|-----------------|
| Verschlüsselung at-rest | AES-256 für Datenbanken und Speicher |
| Key Management | Separates Key-Management-System |

### 5.4 Übermittlungskontrolle

| Maßnahme | Implementierung |
|----------|-----------------|
| TLS-Verschlüsselung | TLS 1.2/1.3 für alle Verbindungen |
| Zertifikate | Von vertrauenswürdiger CA |

### 5.5 Verfügbarkeitskontrolle

| Maßnahme | Implementierung |
|----------|-----------------|
| Backup | Täglich, verschlüsselt, georedundant |
| Disaster Recovery | RPO < 24h, RTO < 4h |
| Monitoring | 24/7 Monitoring und Alerting |

### 5.6 Zertifizierungen

- [ ] ISO 27001
- [ ] SOC 2 Type II
- [ ] BSI IT-Grundschutz
- [ ] Sonstige: _________________________________

---

## § 6 Unterauftragsverhältnisse

(1) Der Einsatz von Unterauftragsverarbeitern bedarf der vorherigen schriftlichen Zustimmung des Auftraggebers.

(2) Folgende Unterauftragsverarbeiter sind bereits zugestimmt:

| Unternehmen | Dienstleistung | Standort |
|-------------|----------------|----------|
| Amazon Web Services (AWS) | Cloud-Infrastruktur | EU (Frankfurt) |
| | | |

(3) Bei Wechsel oder Hinzunahme von Unterauftragsverarbeitern informiert der Auftragnehmer den Auftraggeber rechtzeitig (mindestens 2 Wochen vorab).

(4) Der Auftragnehmer überträgt die vertraglichen Pflichten auf den Unterauftragsverarbeiter.

---

## § 7 Datenlokalität und Übermittlung in Drittländer

(1) Die Datenverarbeitung erfolgt ausschließlich in: **EU / EWR**

(2) Eine Übermittlung in unsichere Drittstaaten (ohne Angemessenheitsbeschluss) bedarf der vorherigen Zustimmung des Auftraggebers.

(3) Sofern eine Übermittlung in Drittländer erforderlich ist, werden geeignete Garantien (Standardvertragsklauseln, Binding Corporate Rules) vereinbart.

---

## § 8 Kontrollrechte des Auftraggebers

(1) Der Auftraggeber hat das Recht, die Einhaltung der datenschutzrechtlichen Vorgaben zu kontrollieren.

(2) Der Auftragnehmer gewährt dem Auftraggeber oder einem beauftragten Prüfer:
   - Auskunft über die verarbeiteten Daten
   - Einsicht in relevante Dokumentationen
   - Zugang zu den Verarbeitungssystemen (nach Absprache)

(3) Kontrollen werden mit angemessener Vorankündigung (mindestens 14 Tage) durchgeführt.

---

## § 9 Meldung von Datenpannen

(1) Der Auftragnehmer meldet dem Auftraggeber unverzüglich, spätestens jedoch innerhalb von **24 Stunden** nach Bekanntwerden:
   - Art der Verletzung des Schutzes personenbezogener Daten
   - Kategorien und ungefähre Anzahl betroffener Personen
   - Kategorien und ungefähre Anzahl betroffener Datensätze
   - Voraussichtliche Folgen
   - Maßnahmen zur Abhilfe

(2) Der Auftragnehmer unterstützt den Auftraggeber bei der Meldung an die Aufsichtsbehörde und die Benachrichtigung betroffener Personen.

---

## § 10 Löschung und Rückgabe von Daten

(1) Nach Beendigung des Auftrags hat der Auftragnehmer alle personenbezogenen Daten:
   - an den Auftraggeber zurückzugeben ODER
   - zu löschen

(2) Die Löschung ist zu dokumentieren und dem Auftraggeber nachzuweisen.

(3) Gesetzliche Aufbewahrungspflichten bleiben unberührt.

---

## § 11 Haftung

(1) Die Haftung richtet sich nach den gesetzlichen Vorschriften.

(2) Der Auftragnehmer haftet für Schäden, die durch Verletzung seiner Pflichten aus diesem Vertrag entstehen.

---

## § 12 Schlussbestimmungen

(1) Änderungen und Ergänzungen bedürfen der Schriftform.

(2) Sollten einzelne Bestimmungen unwirksam sein, bleibt die Wirksamkeit der übrigen Bestimmungen unberührt.

(3) Es gilt das Recht der Bundesrepublik Deutschland.

(4) Gerichtsstand ist _______________________________________

---

## Anlagen

- Anlage 1: Detaillierte Beschreibung der TOM
- Anlage 2: Liste der Unterauftragsverarbeiter
- Anlage 3: Verarbeitungsverzeichnis

---

## Unterschriften

**Auftraggeber:**

Ort, Datum: _______________________________________

Unterschrift: _______________________________________

**Auftragnehmer:**

Ort, Datum: _______________________________________

Unterschrift: _______________________________________

---

*Hinweis: Dieser Vertrag ist ein Entwurf und bedarf der rechtlichen Prüfung und Anpassung an die spezifischen Gegebenheiten.*

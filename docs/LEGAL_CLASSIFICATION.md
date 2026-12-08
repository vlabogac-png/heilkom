# Rechtliche Bewertung: Aufbewahrung von Patienten-Kommunikation

## Zusammenfassung

Nach rechtlicher Prüfung wurde entschieden, die Klassifizierungsfunktion (`RECORD_RELEVANT` vs. `NON_RECORD`) aus HeilKom zu entfernen. Alle Konversationen werden einheitlich **10 Jahre** aufbewahrt.

## Rechtliche Grundlagen

### 1. Heilpraktikergesetz & Berufsrecht

Heilpraktiker in Deutschland unterliegen einer **10-jährigen Dokumentationspflicht** für Patientenunterlagen. Diese umfasst:

- Anamnese
- Diagnosen
- Behandlungsverlauf
- Therapieentscheidungen

### 2. DSGVO (Art. 5 Abs. 1 lit. e)

Das Prinzip der **Datenminimierung** besagt, dass personenbezogene Daten nicht länger als notwendig gespeichert werden dürfen.

### 3. § 630f BGB (Patientenakte)

Elektronische Patientendaten müssen technisch und organisatorisch geschützt werden.

## Der Konflikt

| Anforderung | Konsequenz |
|-------------|------------|
| Dokumentationspflicht | Mindestens 10 Jahre aufbewahren |
| DSGVO-Datenminimierung | Nicht länger als nötig aufbewahren |
| Klassifizierung pro Nachricht | Technisch aufwendig, fehleranfällig |

## Entscheidung

**Klassifizierung entfernen, alles 10 Jahre aufbewahren.**

### Begründung

1. **Haftungsrisiko minimieren**: Eine versehentlich zu früh gelöschte behandlungsrelevante Nachricht ist rechtlich gefährlicher als eine zu lange aufbewahrte "Danke"-Nachricht.

2. **Praktikabilität**: In einer Heilpraktiker-Patienten-Kommunikation sind **fast alle Nachrichten behandlungsrelevant**. Die Klassifizierung würde in >95% der Fälle `RECORD_RELEVANT` sein.

3. **DSGVO-Risiko minimal**: Das Risiko, dass eine Aufsichtsbehörde wegen ein paar "Danke"-Nachrichten, die 7 Jahre länger gespeichert wurden, ein Verfahren einleitet, ist vernachlässigbar.

4. **Beweissicherheit**: Bei rechtlichen Auseinandersetzungen ist der vollständige Kommunikationsverlauf wertvoll.

5. **Fehlervermeidung**: Eine manuelle Klassifizierung ist fehleranfällig. Ein Klassifizierungsfehler könnte zu:
   - Zu früher Löschung (Beweislastumkehr)
   - Haftungsrisiko für den Heilpraktiker
   - Berufsrechtlichen Problemen
   führen.

## Was bleibt erhalten

### Legal Hold

Die **Legal Hold**-Funktion bleibt bestehen. Sie erlaubt es, Konversationen bei rechtlichen Auseinandersetzungen vor der automatischen Löschung zu schützen.

### DSAR (Datensubjekt-Anfragen)

Patienten können weiterhin einen **Export** ihrer Daten anfordern (DSGVO Art. 15, 20) oder die **Löschung** verlangen (DSGVO Art. 17), sofern keine gesetzlichen Aufbewahrungspflichten dagegen sprechen.

## Technische Umsetzung

### Entfernte Backend-Funktionen (2026-03-11)

- `classify_conversation()` Methode aus `service.py`
- `_retention_deadline_for_classification()` Methode aus `service.py`
- `_materialize_retention_tasks()` Methode aus `service.py`
- `POST /v1/conversations/{id}/classify` API-Endpunkt aus `api.py`
- `_CONVERSATION_CLASSIFY_RE` Route-Pattern aus `api.py`
- `classification` Parameter aus `list_conversations()` API
- `UNCLASSIFIED`, `RECORD_RELEVANT`, `NON_RECORD` Konstanten
- `CLASSIFICATION_DEADLINE_DAYS`, `REMINDER_DAYS` Konstanten
- `DataClassification` Enum aus `types.py`
- Klassifizierungsbezogene Testfälle

### Entfernte Frontend-Funktionen (ausstehend)

- `ClassifyDialog` Komponente
- Klassifizierungs-Badges in der UI
- `classifyConversation` API-Client-Methode

### Datenbank-Schema (Später zu entfernen)

Die folgenden Spalten bleiben vorerst in der Datenbank, werden aber nicht mehr aktiv verwendet:

- `conversations.classification`
- `conversations.classification_reason`
- `conversations.classified_at`
- `conversations.classified_by`

### Verbleibende Funktionen

- **10 Jahre Retention** für alle Konversationen (automatisch bei Erstellung gesetzt)
- **Legal Hold** zum Schutz vor Löschung
- **DSAR Export** für Datensubjekt-Anfragen
- **Audit-Log** für Nachvollziehbarkeit

## Referenzen

- Heilpraktikergesetz (HeilprG)
- Durchführungsverordnung zum Heilpraktikergesetz (DVO-HeilprG)
- Berufsordnungen der Heilpraktikerverbände
- DSGVO (EU) 2016/679
- § 630f BGB (Patientenakte)

## Historie

- **2026-03-11**: Entscheidung zur Entfernung der Klassifizierungsfunktion
- **2026-03-11**: Dokumentation erstellt
- **2026-03-11**: Backend-Code bereinigt (Service, API, Types, Constants, Tests)

---

*Hinweis: Dieses Dokument ersetzt keine Rechtsberatung. Bei spezifischen Fragen wenden Sie sich an einen Fachanwalt für Medizinrecht oder Datenschutzbeauftragten.*

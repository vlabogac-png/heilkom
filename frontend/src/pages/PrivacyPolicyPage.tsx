import { LegalPageLayout } from "../components/legal/LegalPageLayout";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export const PrivacyPolicyPage = () => {
  useDocumentTitle("Datenschutzerklärung");

  return (
    <LegalPageLayout
      title="Datenschutzerklärung"
      description="Informationen zur Verarbeitung Ihrer personenbezogenen Daten gemäß Art. 13 DSGVO"
      lastUpdated="11. März 2026"
    >
      <section>
        <h2>1. Verantwortliche Stelle</h2>
        <p>
          Verantwortlich für die Datenverarbeitung im Rahmen von HeilKom ist die jeweils 
          nutzende Praxis. Die Kontaktdaten der Praxis finden Sie im Impressum oder in der App.
        </p>
        <p>
          <strong>Technischer Betreiber:</strong> HeilKom GmbH, Musterstraße 1, 12345 Musterstadt
          <br />
          <strong>E-Mail:</strong> datenschutz@heilkom.de
        </p>
      </section>

      <section>
        <h2>2. Zwecke der Datenverarbeitung</h2>
        <p>Wir verarbeiten Ihre Daten zu folgenden Zwecken:</p>
        <ul>
          <li><strong>Kommunikation:</strong> Austausch von Nachrichten mit Ihrer Praxis (Behandlungskommunikation)</li>
          <li><strong>Dokumentation:</strong> Erfüllung der ärztlichen Dokumentationspflicht (§ 630f BGB)</li>
          <li><strong>Einladungen:</strong> Verwaltung von Patienteneinladungen und Registrierungen</li>
          <li><strong>Sicherheit:</strong> Schutz der Datenintegrität und Aufdeckung von Missbrauch</li>
          <li><strong>Compliance:</strong> Einhaltung gesetzlicher Aufbewahrungsfristen und Legal Hold</li>
          <li><strong>Datenauskunft:</strong> Erfüllung von Betroffenenrechten (DSAR)</li>
        </ul>
      </section>

      <section>
        <h2>3. Kategorien personenbezogener Daten</h2>
        <p>Wir verarbeiten folgende Datenkategorien:</p>
        <ul>
          <li><strong>Stammdaten:</strong> Name, E-Mail-Adresse, ggf. Geburtsdatum</li>
          <li><strong>Kommunikationsdaten:</strong> Nachrichteninhalt, Anhänge (Bilder, PDFs), Zeitstempel</li>
          <li><strong>Metadaten:</strong> Lesestatus, Konversations-ID, Patienten-ID</li>
          <li><strong>Sicherheitsdaten:</strong> Audit-Logs (Hash-verkettet), Login-Zeitpunkte</li>
          <li><strong>Compliance-Daten:</strong> Legal Hold Status, Aufbewahrungsfristen</li>
        </ul>
        <p>
          <strong>Hinweis:</strong> In den Nachrichten können Gesundheitsdaten (besondere Kategorien 
          personenbezogener Daten gemäß Art. 9 DSGVO) enthalten sein.
        </p>
      </section>

      <section>
        <h2>4. Rechtsgrundlagen</h2>
        <table>
          <thead>
            <tr>
              <th>Zweck</th>
              <th>Rechtsgrundlage</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Behandlungskommunikation</td>
              <td>Art. 9 Abs. 2 lit. h DSGVO i.V.m. § 630f BGB</td>
            </tr>
            <tr>
              <td>Dokumentation</td>
              <td>§ 630f BGB (ärztliche Dokumentationspflicht)</td>
            </tr>
            <tr>
              <td>Sicherheit</td>
              <td>Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse)</td>
            </tr>
            <tr>
              <td>Einwilligung</td>
              <td>Art. 6 Abs. 1 lit. a, Art. 9 Abs. 2 lit. a DSGVO</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section>
        <h2>5. Empfänger der Daten</h2>
        <p>Eine Weitergabe Ihrer Daten erfolgt an:</p>
        <ul>
          <li><strong>Heilpraktiker / Praxispersonal:</strong> Behandelnde Personen mit Zugriff auf Ihre Konversationen</li>
          <li><strong>Technische Dienstleister:</strong> Hosting-Provider (AWS EU-Central), E-Mail-Dienst (SMTP)</li>
          <li><strong>Ggf. Behörden:</strong> Bei gesetzlicher Verpflichtung oder Legal Hold</li>
        </ul>
        <p>
          Alle Dienstleister sind durch Auftragsverarbeitungsverträge (AVV) gemäß Art. 28 DSGVO 
          gebunden.
        </p>
      </section>

      <section>
        <h2>6. Datenübermittlung in Drittländer</h2>
        <p>
          Die Verarbeitung erfolgt ausschließlich auf Servern innerhalb der Europäischen Union (EU) 
          bzw. des Europäischen Wirtschaftsraums (EWR). Eine Übermittlung in Drittländer findet 
          nicht statt, es sei denn, dies ist gesetzlich erforderlich oder Sie haben ausdrücklich 
          eingewilligt.
        </p>
        <p>
          <strong>Hosting:</strong> AWS EU-Central (Frankfurt, Deutschland) mit EU-Standardverträgen.
        </p>
      </section>

      <section>
        <h2>7. Aufbewahrungsfristen</h2>
        <table>
          <thead>
            <tr>
              <th>Datenkategorie</th>
              <th>Aufbewahrungsfrist</th>
              <th>Rechtsgrundlage</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Konversationen & Nachrichten</td>
              <td>10 Jahre ab letzter Nachricht</td>
              <td>§ 630f BGB, Heilpraktiker-Richtlinien</td>
            </tr>
            <tr>
              <td>Legal Hold Konversationen</td>
              <td>Unbegrenzt bis Aufhebung</td>
              <td>Rechtsstreit / Behördenanforderung</td>
            </tr>
            <tr>
              <td>Audit-Logs</td>
              <td>10 Jahre</td>
              <td>Nachweispflicht DSGVO</td>
            </tr>
            <tr>
              <td>Einladungen (abgelaufen)</td>
              <td>90 Tage nach Ablauf</td>
              <td>Datenminimierung</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section>
        <h2>8. Ihre Betroffenenrechte</h2>
        <p>Sie haben folgende Rechte gemäß DSGVO:</p>
        <ul>
          <li><strong>Auskunft (Art. 15):</strong> Export aller Ihrer Daten über die App oder auf Anfrage</li>
          <li><strong>Berichtigung (Art. 16):</strong> Korrektur fehlerhafter Daten</li>
          <li><strong>Löschung (Art. 17):</strong> Antrag auf Account-Löschung (Hinweis: Aufbewahrungspflichten können entgegenstehen)</li>
          <li><strong>Einschränkung (Art. 18):</strong> Einschränkung der Verarbeitung</li>
          <li><strong>Datenübertragbarkeit (Art. 20):</strong> Export in maschinenlesbarem Format</li>
          <li><strong>Widerspruch (Art. 21):</strong> Widerspruch gegen Verarbeitung</li>
          <li><strong>Beschwerde (Art. 77):</strong> Beschwerderecht bei der Aufsichtsbehörde</li>
        </ul>
        <p>
          Details zur Ausübung Ihrer Rechte finden Sie auf unserer{' '}
          <a href="/data-rights">Betroffenenrechte-Seite</a>.
        </p>
      </section>

      <section>
        <h2>9. Beschwerderecht</h2>
        <p>
          Sie haben das Recht, sich bei einer Datenschutz-Aufsichtsbehörde zu beschweren. 
          Zuständig ist in der Regel die Behörde Ihres Wohnsitzes oder des Sitzes der 
          verantwortlichen Stelle.
        </p>
        <p>
          <strong>Beispiel:</strong> Der Landesbeauftragte für Datenschutz und Informationsfreiheit 
          in Ihrem Bundesland.
        </p>
      </section>

      <section>
        <h2>10. Sicherheit der Verarbeitung</h2>
        <p>Wir setzen folgende technische und organisatorische Maßnahmen ein:</p>
        <ul>
          <li>Transportverschlüsselung (TLS 1.2+)</li>
          <li>Verschlüsselung at-rest (Datenbank & Object Storage)</li>
          <li>Authentifizierung mit OTP (One-Time-Passwort)</li>
          <li>Rollenbasierte Zugriffskontrolle (RBAC)</li>
          <li>Mandantentrennung (Tenant Isolation)</li>
          <li>Audit-Trail mit Hash-Kette (manipulationserschwert)</li>
          <li>Rate-Limiting gegen DoS-Angriffe</li>
        </ul>
      </section>

      <section>
        <h2>11. Kontakt Datenschutzbeauftragter</h2>
        <p>
          Bei Fragen zum Datenschutz erreichen Sie uns unter:
          <br />
          <strong>E-Mail:</strong> datenschutz@heilkom.de
        </p>
      </section>

      <section>
        <h2>12. Änderungen</h2>
        <p>
          Diese Datenschutzerklärung kann bei gesetzlichen Änderungen oder neuen Funktionen 
          aktualisiert werden. Die aktuelle Version ist stets in der App abrufbar.
        </p>
      </section>
    </LegalPageLayout>
  );
};

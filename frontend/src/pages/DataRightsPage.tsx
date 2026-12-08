import { LegalPageLayout } from "../components/legal/LegalPageLayout";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export const DataRightsPage = () => {
  useDocumentTitle("Ihre Betroffenenrechte");

  return (
    <LegalPageLayout
      title="Ihre Betroffenenrechte"
      description="Informationen zu Ihren Rechten gemäß DSGVO und wie Sie diese ausüben können"
      lastUpdated="11. März 2026"
    >
      <section>
        <h2>Übersicht</h2>
        <p>
          Die Datenschutz-Grundverordnung (DSGVO) räumt Ihnen als betroffene Person umfassende 
          Rechte ein. Auf dieser Seite erfahren Sie, welche Rechte Sie haben und wie Sie diese 
          in HeilKom ausüben können.
        </p>
      </section>

      <section>
        <h2>Art. 15 DSGVO – Auskunftsrecht</h2>
        <p>
          Sie haben das Recht, Auskunft darüber zu verlangen, ob wir personenbezogene Daten 
          von Ihnen verarbeiten. Falls dies der Fall ist, haben Sie das Recht auf folgende Informationen:
        </p>
        <ul>
          <li>Verarbeitungszwecke</li>
          <li>Kategorien der verarbeiteten personenbezogenen Daten</li>
          <li>Empfänger oder Kategorien von Empfängern</li>
          <li>Geplante Speicherdauer</li>
          <li>Bestehen eines Rechts auf Berichtigung, Löschung oder Einschränkung</li>
          <li>Bestehen eines Beschwerderechts bei einer Aufsichtsbehörde</li>
        </ul>
        <h3>In HeilKom ausüben</h3>
        <p>
          <strong>Patienten:</strong> Gehen Sie zu <em>Einstellungen → Datenschutz → Daten exportieren</em>
          <br />
          <strong>Praxis-Admin / DPO:</strong> Nutzen Sie den DSAR-Export unter <em>/app/compliance/dsar</em>
        </p>
      </section>

      <section>
        <h2>Art. 16 DSGVO – Recht auf Berichtigung</h2>
        <p>
          Sie haben das Recht, unverzüglich die Berichtigung Sie betreffender unrichtiger 
          personenbezogener Daten zu verlangen. Unter Berücksichtigung der Zwecke der 
          Verarbeitung haben Sie das Recht, die Vervollständigung unvollständiger 
          personenbezogener Daten zu verlangen.
        </p>
        <h3>In HeilKom ausüben</h3>
        <p>
          <strong>Stammdaten:</strong> Einstellungen → Profil → Name bearbeiten
          <br />
          <strong>Nachrichten:</strong> Nachrichten können nicht nachträglich bearbeitet werden 
          (Dokumentationspflicht § 630f BGB). Kontaktieren Sie Ihre Praxis bei Korrekturwunsch.
        </p>
      </section>

      <section>
        <h2>Art. 17 DSGVO – Recht auf Löschung ("Recht auf Vergessenwerden")</h2>
        <p>
          Sie haben das Recht, zu verlangen, dass Sie betreffende personenbezogene Daten 
          unverzüglich gelöscht werden, sofern einer der folgenden Gründe zutrifft:
        </p>
        <ul>
          <li>Daten sind für die Zwecke nicht mehr notwendig</li>
          <li>Widerruf der Einwilligung</li>
          <li>Widerspruch gegen die Verarbeitung</li>
          <li>Unrechtmäßige Verarbeitung</li>
          <li>Gesetzliche Löschungspflicht</li>
        </ul>
        <h3>Wichtiger Hinweis: Aufbewahrungspflichten</h3>
        <p>
          <strong>Heilpraktiker unterliegen einer 10-jährigen Dokumentationspflicht</strong> 
          gemäß § 630f BGB und berufsrechtlichen Richtlinien. Eine Löschung Ihrer 
          Behandlungskommunikation vor Ablauf dieser Frist ist daher in der Regel nicht möglich.
        </p>
        <h3>In HeilKom ausüben</h3>
        <p>
          <strong>Account-Löschung:</strong> Einstellungen → Datenschutz → Account löschen
          <br />
          <em>Hinweis:</em> Die Löschung wird nach einer 14-tägigen Widerrufsfrist ausgeführt, 
          sofern keine Legal Holds bestehen.
        </p>
      </section>

      <section>
        <h2>Art. 18 DSGVO – Recht auf Einschränkung der Verarbeitung</h2>
        <p>
          Sie haben das Recht, die Einschränkung der Verarbeitung zu verlangen, wenn:
        </p>
        <ul>
          <li>Die Richtigkeit der Daten bestritten wird (für Dauer der Überprüfung)</li>
          <li>Die Verarbeitung unrechtmäßig ist und Sie Löschung ablehnen</li>
          <li>Die Daten für Zwecke der Verarbeitung nicht mehr benötigt werden, Sie diese aber zur 
              Geltendmachung, Ausübung oder Verteidigung von Rechtsansprüchen benötigen</li>
          <li>Widerspruch eingelegt wurde (für Dauer der Überprüfung)</li>
        </ul>
        <h3>In HeilKom ausüben</h3>
        <p>
          Kontaktieren Sie Ihre Praxis oder schreiben Sie an <em>datenschutz@heilkom.de</em>
        </p>
      </section>

      <section>
        <h2>Art. 20 DSGVO – Recht auf Datenübertragbarkeit</h2>
        <p>
          Sie haben das Recht, die Sie betreffenden personenbezogenen Daten in einem 
          strukturierten, gängigen und maschinenlesbaren Format zu erhalten.
        </p>
        <h3>In HeilKom ausüben</h3>
        <p>
          Der DSAR-Export liefert Ihre Daten im JSON-Format, das problemlos in andere 
          Systeme importiert oder analysiert werden kann.
          <br />
          <strong>Format:</strong> JSON mit UTF-8-Kodierung
        </p>
      </section>

      <section>
        <h2>Art. 21 DSGVO – Widerspruchsrecht</h2>
        <p>
          Sie haben das Recht, aus Gründen, die sich aus Ihrer besonderen Situation ergeben, 
          jederzeit gegen die Verarbeitung Sie betreffender personenbezogener Daten Widerspruch 
          einzulegen.
        </p>
        <h3>Hinweis</h3>
        <p>
          Bei Verarbeitung auf Grundlage von Art. 6 Abs. 1 lit. e oder f DSGVO verarbeiten wir 
          Ihre Daten nicht mehr, es sei denn, wir können zwingende schutzwürdige Gründe nachweisen.
        </p>
        <h3>In HeilKom ausüben</h3>
        <p>
          Schreiben Sie an <em>datenschutz@heilkom.de</em> mit Angabe des Widerspruchsgrundes.
        </p>
      </section>

      <section>
        <h2>Art. 77 DSGVO – Beschwerderecht</h2>
        <p>
          Sie haben das Recht, sich bei einer Aufsichtsbehörde zu beschweren, wenn Sie der 
          Ansicht sind, dass die Verarbeitung Ihrer personenbezogenen Daten gegen die DSGVO 
          verstößt.
        </p>
        <h3>Zuständige Aufsichtsbehörden (Beispiele)</h3>
        <ul>
          <li><strong>Bayern:</strong> Bayerisches Landesamt für Datenschutzaufsicht (BayLDA)</li>
          <li><strong>Baden-Württemberg:</strong> Der Landesbeauftragte für den Datenschutz</li>
          <li><strong>Berlin:</strong> Berliner Beauftragte für Datenschutz und Informationsfreiheit</li>
          <li><strong>Nordrhein-Westfalen:</strong> Landesbeauftragte für Datenschutz und Informationsfreiheit NRW</li>
        </ul>
        <p>
          Eine vollständige Liste finden Sie unter: <a href="https://www.bfdi.bund.de" target="_blank" rel="noopener noreferrer">www.bfdi.bund.de</a>
        </p>
      </section>

      <section>
        <h2>Kontakt</h2>
        <p>
          Für die Ausübung Ihrer Betroffenenrechte wenden Sie sich an:
        </p>
        <ul>
          <li><strong>Ihre Praxis:</strong> Für behandlungsbezogene Anfragen</li>
          <li><strong>HeilKom:</strong> datenschutz@heilkom.de</li>
        </ul>
        <p>
          <strong>Antwortfrist:</strong> Wir bearbeiten Ihre Anfrage innerhalb von 30 Tagen 
          (Art. 12 Abs. 3 DSGVO).
        </p>
      </section>
    </LegalPageLayout>
  );
};

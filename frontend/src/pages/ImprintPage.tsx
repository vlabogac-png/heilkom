import { LegalPageLayout } from "../components/legal/LegalPageLayout";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export const ImprintPage = () => {
  useDocumentTitle("Impressum");

  return (
    <LegalPageLayout
      title="Impressum"
      description="Angaben gemäß § 5 TMG"
      lastUpdated="11. März 2026"
    >
      <section>
        <h2>Angaben gemäß § 5 TMG</h2>
        <p>
          <strong>HeilKom GmbH</strong>
          <br />
          Musterstraße 1
          <br />
          12345 Musterstadt
          <br />
          Deutschland
        </p>
      </section>

      <section>
        <h2>Vertreten durch</h2>
        <p>
          Geschäftsführer: Max Mustermann
        </p>
      </section>

      <section>
        <h2>Kontakt</h2>
        <p>
          <strong>Telefon:</strong> +49 (0) 123 456789
          <br />
          <strong>E-Mail:</strong> info@heilkom.de
          <br />
          <strong>Datenschutz:</strong> datenschutz@heilkom.de
        </p>
      </section>

      <section>
        <h2>Registereintrag</h2>
        <p>
          <strong>Registergericht:</strong> Amtsgericht Musterstadt
          <br />
          <strong>Registernummer:</strong> HRB 12345
        </p>
      </section>

      <section>
        <h2>Umsatzsteuer-Identifikationsnummer</h2>
        <p>
          USt-IdNr. gemäß § 27a Umsatzsteuergesetz:
          <br />
          DE 123 456 789
        </p>
      </section>

      <section>
        <h2>Verantwortlich für den Inhalt nach § 55 Abs. 2 RStV</h2>
        <p>
          Max Mustermann
          <br />
          Musterstraße 1
          <br />
          12345 Musterstadt
        </p>
      </section>

      <section>
        <h2>Streitschlichtung</h2>
        <p>
          Die Europäische Kommission stellt eine Plattform zur Online-Streitbeilegung (OS) bereit:
          <br />
          <a href="https://ec.europa.eu/consumers/odr/" target="_blank" rel="noopener noreferrer">
            https://ec.europa.eu/consumers/odr/
          </a>
        </p>
        <p>
          Wir sind nicht bereit oder verpflichtet, an Streitbeilegungsverfahren vor einer 
          Verbraucherschlichtungsstelle teilzunehmen.
        </p>
      </section>

      <section>
        <h2>Haftung für Inhalte</h2>
        <p>
          Als Diensteanbieter sind wir gemäß § 7 Abs.1 TMG für eigene Inhalte auf diesen Seiten 
          nach den allgemeinen Gesetzen verantwortlich. Nach §§ 8 bis 10 TMG sind wir als 
          Diensteanbieter jedoch nicht verpflichtet, übermittelte oder gespeicherte fremde 
          Informationen zu überwachen oder nach Umständen zu forschen, die auf eine 
          rechtswidrige Tätigkeit hinweisen.
        </p>
        <p>
          Verpflichtungen zur Entfernung oder Sperrung der Nutzung von Informationen nach den 
          allgemeinen Gesetzen bleiben hiervon unberührt. Eine diesbezügliche Haftung ist jedoch 
          erst ab dem Zeitpunkt der Kenntnis einer konkreten Rechtsverletzung möglich. Bei 
          Bekanntwerden von entsprechenden Rechtsverletzungen werden wir diese Inhalte 
          umgehend entfernen.
        </p>
      </section>

      <section>
        <h2>Haftung für Links</h2>
        <p>
          Unser Angebot enthält Links zu externen Websites Dritter, auf deren Inhalte wir keinen 
          Einfluss haben. Deshalb können wir für diese fremden Inhalte auch keine Gewähr übernehmen. 
          Für die Inhalte der verlinkten Seiten ist stets der jeweilige Anbieter oder Betreiber 
          der Seiten verantwortlich.
        </p>
      </section>

      <section>
        <h2>Urheberrecht</h2>
        <p>
          Die durch die Seitenbetreiber erstellten Inhalte und Werke auf diesen Seiten 
          unterliegen dem deutschen Urheberrecht. Die Vervielfältigung, Bearbeitung, Verbreitung 
          und jede Art der Verwertung außerhalb der Grenzen des Urheberrechtes bedürfen der 
          schriftlichen Zustimmung des jeweiligen Autors bzw. Erstellers.
        </p>
      </section>

      <section>
        <h2>Hinweis für Praxisbetreiber</h2>
        <p>
          Wenn Sie HeilKom als Praxis nutzen, sind Sie selbst Verantwortliche Stelle gemäß 
          DSGVO für die Verarbeitung der Patientendaten. HeilKom GmbH ist als Auftragsverarbeiter 
          tätig. Bitte stellen Sie sicher, dass Ihr Impressum in der App korrekt hinterlegt ist.
        </p>
        <p>
          <strong>Kontakt für Praxis-Onboarding:</strong> onboarding@heilkom.de
        </p>
      </section>
    </LegalPageLayout>
  );
};

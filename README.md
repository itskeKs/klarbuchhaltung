# Klarbuchhaltung

Self-hosted bookkeeping for German freelancers and small businesses, with a German-language browser interface.

[Product site](https://klarbuchhaltung.de) · [Hosted sign-in](https://buha.fogu.app/login) · [Deployment guide](hosted/README.md#start-behind-an-existing-https-proxy)

Ausgelegt auf deutsche **Regelbesteuerung**, **EÜR** und **USt-Voranmeldung über
ELSTER**, inklusive **Reverse Charge** für EU-Kunden und Drittland.

![Übersicht](docs/screenshots/uebersicht.jpg)

<table>
<tr>
<td width="50%"><img src="docs/screenshots/zahlungen.jpg" alt="Zahlungen"></td>
<td width="50%"><img src="docs/screenshots/rechnungen.jpg" alt="Rechnungen"></td>
</tr>
<tr>
<td>Jede Buchung mit Konto und Steuerbehandlung — 19 % USt, steuerfrei, § 13b</td>
<td>Rechnungen nach Jahr und Richtung, PDF direkt daneben</td>
</tr>
</table>

<p align="center">
  <img src="docs/screenshots/berichte.jpg" width="85%" alt="Berichte">
</p>
<p align="center"><sub>EÜR, USt-Voranmeldung, Zusammenfassende Meldung, DATEV-Export</sub></p>

---

## Deploy and sign in

Use Docker Compose and an HTTPS reverse proxy. The [deployment guide](hosted/README.md#start-behind-an-existing-https-proxy)
covers provisioning two logins, configuring the proxy and starting the stack. Each login
has a separate SQLite ledger and document volume. Open the deployment URL in a browser
and sign in with the username and password provided by its operator.

On first sign-in, the app asks for company details, address, VAT ID, bank details and
invoicing and tax settings. See the [hosted banking guide](hosted/README.md#connect-a-bank)
to connect a bank and the [operator guide](hosted/README.md#back-up-and-restore) for backups.

---

## Was die App kann

### Buchhaltung

- **Rechnungen** schreiben als PDF, zweisprachig DE/EN, mit fortlaufender
  Nummer je Monat. Inland mit USt, EU-Geschäftskunden mit Reverse Charge,
  Drittland nicht steuerbar — der Rechnungstyp folgt zwingend dem Kunden,
  nicht der Auswahl im Formular.
- **Zahlungen** erfassen, **Mahnwesen**, **wiederkehrende Rechnungen**
- **Ausgaben** mit Belegablage nach Jahr und Quartal, SKR03-Konten und
  **Privatanteil** (Telefon zu 80 % privat: nur 20 % zählen als Betriebsausgabe)
- **Berichte**: EÜR nach Zufluss-/Abflussprinzip, USt-Voranmeldung mit den
  ELSTER-Kennziffern 81/86/66/83/21/45, Zusammenfassende Meldung,
  USt-Jahresabschluss, SuSa-Liste, DATEV-/CSV-Export für den Steuerberater

### Banking

- **Hosted bank sync** fetches booked transactions through Enable Banking after
  you connect an account. Review and assign the imported payments in **Zahlungen**.
- **CSV-Import** des Bankexports. Die komplette Historie darf jedes Mal rein —
  Duplikate erkennt die App per Prüfsumme.
- **Automatischer Abgleich**: Eingänge werden offenen Rechnungen mit gleichem
  Betrag zugeordnet, die Rechnung gilt damit als bezahlt.
- **[Regeln, die sich selbst lernen](docs/acceptance/recurring-payments.md)**: Sobald du eine Buchung zuordnest, merkt
  sich die App die Zuordnung je Beschreibung und schlägt sie beim nächsten Mal
  vor — bestätigen musst du weiterhin selbst.
![Banking](docs/screenshots/hosted-banking/banking-after-desktop.png)

- **Standalone source run:** Nuri-/Wirex-Konto direkt angebunden (optional). Karten- und
  Kontoumsätze, IBAN und SEPA laufen über den MCP-Server von Wirex. Die
  Anmeldung erfolgt per **Passkey**; das Sitzungs-Token gilt rund eine Stunde
  und wird nur im Arbeitsspeicher gehalten, nie auf die Platte geschrieben.

### Local chat and AI tools

The chat and its configuration are available in the standalone source run.

Der eingebaute Chat spricht **jede OpenAI-kompatible Schnittstelle**. Du
trägst in den Einstellungen Base-URL, Modell und Schlüssel ein; der Schlüssel
bleibt lokal in deiner Profilablage.

| Anbieter | Base-URL |
|---|---|
| **Lokal (Ollama)** | `http://localhost:11434/v1` |
| **Lokal (LM Studio)** | `http://localhost:1234/v1` |
| OpenRouter | `https://openrouter.ai/api/v1` |
| OpenAI | `https://api.openai.com/v1` |
| DeepSeek | `https://api.deepseek.com/v1` |
| Anthropic (Claude) | `https://api.anthropic.com/v1` |

Mit Ollama oder LM Studio bleibt die Chat-Verarbeitung lokal. Ohne eingetragenen
Zugang bleibt der Chat aus.

![Chat](docs/screenshots/chat.jpg)

Antworten kommen nicht nur als Text: Zu Auswertungen zeichnet der Assistent
Karten — Ringdiagramm für Kategorien, Balken für Verläufe, Kennzahl mit
Trendlinie, oder gleich ein ausfüllbares Rechnungsformular.

Was der Chat kann: Rechnungen und Ausgaben anlegen, Zahlungen zuordnen,
Auswertungen abfragen — und **hochgeladene PDF-Belege auslesen**: Anbieter,
Betrag, Datum und ein passendes SKR03-Konto werden vorgeschlagen, gebucht wird
erst nach deiner Bestätigung.

> Der **Entwickler-Modus** (standardmäßig aus) gibt dem Modell zusätzlich
> Shell- und Dateizugriff. Praktisch zum Entwickeln — aber ein präpariertes
> PDF könnte darüber Anweisungen einschleusen. Lass ihn aus, wenn du Belege
> von Dritten verarbeitest.

### Local tools and legacy data

Use the [development setup](CONTRIBUTING.md#development-environment) for the CLI,
MCP server and standalone browser interface (`./bb-web`). `BB_HOME` selects the local
data root. It defaults to the checkout. The standalone browser listens on loopback
and does not provide sign-in. Use the hosted stack for a network deployment.

The CLI and standalone web UI can still read existing local data. To use a prior
installation's ledger with local tools, set `BB_HOME` to its data root. The default
legacy paths were:

| System | Previous data root |
| --- | --- |
| macOS | `~/Library/Application Support/Buchhaltung/` |
| Windows | `%APPDATA%\Buchhaltung\` or `~/AppData/Roaming/Buchhaltung/` |
| Linux | `$XDG_DATA_HOME/buchhaltung/` or `~/.local/share/buchhaltung/` |

In a local run, each profile holds `profiles/<name>/config.toml` and `profiles/<name>/data/`.
The standalone web UI switches profiles from the sidebar. Removing a local profile from
the list leaves its files in place.

- **MCP-Server** für Claude Code, Codex oder Cursor: `./bb-mcp` — dieselben
  Werkzeuge wie im Chat, erzeugt aus derselben Quelle, also nie veraltet
- **CLI** für alles ohne Oberfläche: `./bb <befehl>`
- **Terminal** im Browser: eine echte Shell im Projektordner

Bei mehreren Profilen brauchen CLI und MCP die Angabe, welches gemeint ist:

```bash
BB_PROFILE=meine-firma ./bb report 2026
BB_PROFILE=meine-firma ./bb-mcp
```

---

## Bedienung

### Buchung festsetzen

Jede offene Buchung im Reiter **Zahlungen** lässt sich festsetzen als
Rechnungszahlung, Betriebsausgabe (mit Konto, USt-Satz und optionalem
Privatanteil), Privatentnahme, Bankgebühr oder „ignorieren". An jede
festgesetzte Buchung kann ein Beleg.

Über das Suchfeld filtern (z. B. „Vodafone"), dann „alle auswählen" und in
einem Rutsch festsetzen.

### Kontenrahmen

**Kategorien** and **Zahlungen** use a shared SKR03 expense catalog. In `config.toml`,
`[bookkeeping] expense_accounts` can override the catalog with a list of `"Number - Label"`
strings. The EÜR groups expenses by their saved category. See the
[expense account reference](docs/expense-account-presets.md).

### Rechnungen importieren (CSV)

Für Altbestände: Reiter **Import** (Vorlage dort herunterladbar) oder
`./bb import datei.csv` (mit `--no-pdf`, wenn die Original-PDFs schon
existieren). Eine Zeile je Position; mehrere Zeilen mit derselben `number`
ergeben eine Rechnung mit mehreren Positionen. Vorhandene Rechnungsnummern
werden übersprungen, nichts wird überschrieben.

### Wichtigste CLI-Befehle

| Befehl | Zweck |
|--------|-------|
| `./bb invoice` | Rechnung erstellen (interaktiv) |
| `./bb expense` | Ausgabe erfassen |
| `./bb pay invoice 2026-06-0001 --date 2026-07-20` | Zahlung buchen |
| `./bb report 2026` | EÜR fürs Jahr |
| `./bb vat 2026 3` | USt-Voranmeldung Q3 |
| `./bb zm 2026 3` | Zusammenfassende Meldung Q3 |

Rechnungsnummern laufen je Monat fortlaufend: `JJJJ-MM-NNNN`.

---

## Wie die Zahlen zustande kommen

- **EÜR** folgt dem **Zufluss-/Abflussprinzip** (§4 Abs. 3 EStG): gezählt wird nach
  *Zahlungsdatum*, nicht Rechnungsdatum. Nur bezahlte Vorgänge fließen ein.
  Gewinn = Netto-Einnahmen − Netto-Ausgaben (die USt ist für dich durchlaufend).
- **USt-Voranmeldung** bei `taxation = "ist"`: Umsätze zählen im Zeitraum des
  *Zahlungseingangs*, Vorsteuer im Zeitraum der *Zahlung* der Ausgabe. Ausgegebene
  ELSTER-Kennziffern: **81** (Umsatz 19 %), **86** (Umsatz 7 %), **66** (Vorsteuer),
  **83** (Zahllast/Erstattung), **21** (EU, innergem. sonstige Leistungen) und
  **45** (Drittland, nicht steuerbar).
- **Die drei Rechnungstypen im Vergleich:**

  | Typ | USt | USt-VA | ZM |
  |-----|-----|--------|-----|
  | Inland | 19 / 7 % | Kz 81 / 86 | nein |
  | EU-Geschäftskunde | 0 %, Reverse Charge | Kz 21 | **ja** |
  | Drittland (UK/US/CH …) | 0 %, nicht steuerbar | Kz 45 | nein |

- **ZM (`./bb zm`):** listet die EU-Umsätze eines Quartals je Kunde (USt-IdNr. + Netto).
  **Wichtig:** Die ZM richtet sich nach dem **Rechnungs-/Leistungsdatum** (nicht nach der
  Zahlung wie die Ist-USt-VA) – ein EU-Umsatz kann daher in ZM und USt-VA in verschiedenen
  Quartalen landen. Abgabe über *Mein ELSTER* bis zum 25. des Folgemonats. Das Eintippen
  in ELSTER erledigst du selbst; das Tool liefert die fertige Aufstellung.

---

## Datensicherung & Recht

- **Backup:** Follow the [hosted backup procedure](hosted/README.md#back-up-and-restore).
  For local tools, back up your `BB_HOME` data, including each profile's configuration,
  database, invoices and receipts.
- **Aufbewahrung:** Rechnungen und Buchungsbelege müssen aufbewahrt werden
  (seit 2025 i. d. R. **8 Jahre**, vorher 10). PDFs unverändert lassen (GoBD).
- **E-Rechnung:** Seit 01.01.2025 müssen Unternehmen E-Rechnungen (XRechnung/ZUGFeRD)
  **empfangen** können; die Pflicht zum **Versand** an Geschäftskunden greift stufenweise
  ab 2027/2028. Dieses Tool erzeugt aktuell PDF-Rechnungen; ein ZUGFeRD-Export
  (PDF mit eingebettetem XML) lässt sich später ergänzen.

> **Hinweis:** Dies ist ein selbstgebautes Hilfswerkzeug, keine zertifizierte Software
> und keine Steuerberatung. Für die Richtigkeit deiner Steuererklärung bist du
> verantwortlich – im Zweifel Steuerberater fragen. Insbesondere die genaue
> Rechtsgrundlage beim Reverse Charge (§13b UStG vs. innergem. Leistung nach §3a UStG)
> solltest du für deinen Fall bestätigen lassen.

---

## Aufbau

```
core.py              Shared database, PDF and reporting logic
app.py               Flask web application
hosted/              Gateway, tenant runtime and bank integration
compose.hosted.yml   Hosted deployment stack
bookkeeping.py       CLI, launched by bb
assistant.py         Tools for the local chat
mcp_server.py        MCP server, launched by bb-mcp
wirex.py             Local Wirex account integration
templates/           HTML views
static/              CSS and fonts for the browser interface
fonts/               Fonts embedded in PDF invoices
tests/               Application and deployment tests for Linux CI
profiles/            Local profile data, excluded from Git

site/                Static product site for klarbuchhaltung.de
worker.js            Cloudflare worker for static assets and redirects
wrangler.jsonc       Configuration for the public site
```

---

## Landing-Page deployen

Die Seite unter [klarbuchhaltung.de](https://klarbuchhaltung.de) liegt in `site/`
und hat mit der App nichts zu tun — reines HTML/CSS, kein Build-Schritt, keine
externen Fonts oder CDNs. `site/tokens.css` und `site/fonts/` sind Kopien aus
`static/`, damit der Ordner allein lauffähig ist. Änderst du die Design-Tokens
der App, musst du sie hier von Hand nachziehen.

Regenerate the public social preview with `python3 scripts/make_og.py` using Pillow.

Lokal ansehen:

```bash
cd site && python3 -m http.server 8899     # http://127.0.0.1:8899
```

Veröffentlichen — **kein CI, das läuft von Hand**:

```bash
npx wrangler@4 deploy          # aus dem Repo-Root
npx wrangler@4 deploy --dry-run  # nur Konfiguration prüfen
```

Die Anmeldung kommt aus dem lokalen wrangler-OAuth-Login (`wrangler login`),
nicht aus einem Token im Repo. Ein `git push` deployt nichts.

### Domains

| Adresse | Verhalten |
|---|---|
| `klarbuchhaltung.de` | die Seite |
| `www.klarbuchhaltung.de` | 301 auf die Hauptdomain |
| `klar.levertz.com` | 301 auf die Hauptdomain, Pfad und Query bleiben |
| `*.workers.dev` | die Seite, bewusst ohne Weiterleitung (zum Testen) |

Die Weiterleitungen macht `worker.js`. Er läuft dank `assets.run_worker_first`
vor der Asset-Auslieferung — sonst wäre `index.html` schneller und die
Weiterleitung würde nie greifen. Neue Weiterleitung: Hostname in die Liste
`WEITERLEITEN` und als `custom_domain` in die `routes` von `wrangler.jsonc`.
Die Zone muss dafür in Cloudflare liegen, sonst bricht der Deploy ab.

Redirect-Logik ohne Deploy prüfen (`wrangler dev` taugt nicht dafür, dort sieht
der Worker immer `localhost`):

```bash
node --input-type=module -e '
import w from "./worker.js";
const env = { ASSETS: { fetch: () => new Response("SEITE") } };
for (const u of ["https://klar.levertz.com/x?a=1", "https://klarbuchhaltung.de/"]) {
  const r = await w.fetch(new Request(u), env);
  console.log(r.status, u, "->", r.headers.get("location") ?? "Seite");
}'
```

Legt Cloudflare beim Hinzufügen einer Zone A- oder CNAME-Records auf dem Apex
oder `www` an (passiert beim Import von einem anderen Anbieter), müssen die weg
— sonst kollidieren sie mit den Custom Domains und `wrangler deploy` bricht ab.

## Mitmachen

```bash
.venv/bin/python -m pytest        # rund 610 Tests, wenige Sekunden
```

Die Testsuite läuft bei jedem Push auf allen drei Systemen. Kein Test fasst
echte Daten an: sämtliche Pfade zeigen währenddessen in ein Wegwerf-Verzeichnis.

[Contribution guide](CONTRIBUTING.md) and [project documentation](docs/README.md).

---

## Haftung

Selbstgebautes Hilfswerkzeug, keine zertifizierte Software und keine
Steuerberatung. Für die Richtigkeit deiner Steuererklärung bist du
verantwortlich — im Zweifel Steuerberater fragen. Das gilt besonders für die
Rechtsgrundlage beim Reverse Charge (§ 13b UStG vs. innergemeinschaftliche
Leistung nach § 3a UStG).

## Lizenz

MIT — siehe [LICENSE](LICENSE).

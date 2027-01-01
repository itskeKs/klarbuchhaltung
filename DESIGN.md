# Klarbuchhaltung design contract

The German bookkeeping interface uses a Jinja app shell and shared local assets. Update
this document when changing the visible design or copy. The public site maintains its own
styles and tokens.

On the public site, direct users with existing credentials to browser sign-in. Give
operators a separate link to the hosted setup guide. Describe data storage as per-tenant
storage on the deployment and keep structured product metadata aligned with the visible copy.
Keep the sign-in action fully visible in the shared header at 360 px.

## Foundations

- Load [tokens.css](static/tokens.css) before [components.css](static/components.css).
  Use `--paper` for the shell, `--surface` for cards and `--ink` for primary text.
  Reuse semantic green for income, coral for expense or error, amber for warnings and azure
  for information. User-selected accents and row density are set by the existing data attributes.
- Use locally hosted Space Grotesk for headings and Instrument Sans for UI text. Use the
  existing type scale, 4 px spacing increments, radius and elevation variables.
- Use [base_klar.html](templates/base_klar.html) and the
  [sidebar partial](templates/_sidebar.html) for app pages. Use existing cards, tables,
  labeled fields and button variants. Reuse the [dialog](templates/_dialog.html) and
  [document viewer](templates/_docviewer.html) for their existing roles.

## States and interaction

Use a clear active navigation state and preserve visible focus. Give icon buttons an
accessible action name. Show an actionable empty state, immediate validation feedback and
specific failures. Report completion only after a confirmed result. Keep in-progress bank
sync distinct from its completion message. Preserve accessible keyboard behavior and the
existing confirmation flow for destructive actions.

On hosted pages, retain the correct login and CSRF context when submitting forms and
hide standalone-only actions. Keep principal actions and feedback usable on narrow screens.
At hosted viewport widths up to 700 px, stack shared card and field grids in reading order.
On Overview, the two chart columns and three detail columns also stack at these widths.
Keep chart legends and tax amounts readable with their labels inside each card.
Place page actions below their heading when space is tight and let grouped controls wrap.
The mobile menu opens above the current page without moving its content or scroll position.
On short landscape screens the sidebar scrolls independently down to the account menu.
Keep settings tabs and the payments selection toolbar inside the viewport in both orientations.
Scrollable dialogs keep the final action reachable, including at short landscape heights.
Verify changed views in a real browser at desktop width and 360 px with synthetic data.
Attach before and after evidence to the PR.

## Copy and formats

Use direct German verbs and existing labels such as **Zahlungen**, **Rechnungen** and
**Berichte**. Keep action wording consistent across buttons, dialogs and feedback. Use the
existing formatters and conventions for currency and localized dates. Preserve meaningful
amount signs, the configured currency and the distinction between gross, net and VAT.
The BWA always shows net income, expenses and profit, even in gross EÜR mode.
Use stable invoice numbers and dates in documents and exports.

The existing [screenshots](docs/screenshots) illustrate the application's visual vocabulary.
The [acceptance journeys](docs/acceptance/journeys.md) describe current hosted user checks.

## Hosted banking and payments

**Banking** shows the registered return address during setup. Each connection shows its
bank, account, consent expiry and last completed import. A queued sync tells the user when
to reload. An expired consent directs them to connect again.

**Zahlungen** uses signed amounts, German number formatting and the open payment filter.
Saving **Buchungssatz zuweisen** refreshes the list and totals in place. Keep the period,
search and active filter. Under **Nicht zugeordnet**, remove the assigned payment from view
and show the empty state when no results remain. On a rejected assignment, keep the form
open with the user's entries and show the reason.
Submitting **Zahlung hinzufügen** once adds one payment with the chosen payment method.
When the hosted payments card is 820 px wide or narrower, bank, expense, invoice and
private-use rows share a compact grid. This includes landscape phones with the sidebar visible.
Put the description and signed amount on the first line and the account, tax and receipt
status below. Let long metadata wrap within its column and keep expanded booking actions
inside the row. Use column headings and single-row bookings in wider cards.
When a booked amount is confirmed and its reference is unclear, use the payment description
“Kontoauszug prüfen”. Show a possible unbooked payment separately below the selected
period's totals with its date and amount. State that it is excluded from the totals.
Show a confirmed payment whose booking month remains open in the same notice area.
Display its amount and whether the period includes it. Leave its booking date blank.
Include it once when the range covers every possible booking month. Use the existing
period selector for the all-years view. In the CSV, describe an undated confirmed movement
as “Bestätigter Bankumsatz – Buchungsmonat noch offen” and leave its date blank.

Offer direct VAT booking in the income form for eligible EUR receipts. Show the selected
rate and account on the booked payment. An assigned invoice takes over the payment's
reporting. See the [banking walkthrough](docs/acceptance/journeys.md).

**Kategorien** and the searchable **SKR03-Konto** picker in **Zahlungen** use the same
expense account catalog and include accounts added to the active profile. The picker
searches by account number and label. In a standard profile, use **4530 - Laufende
Kfz-Betriebskosten** for running costs of a vehicle held as a business asset.

Show an editable domestic VAT rate for each selected account in payments, receipt review
and individual split positions. Suggest 19% for standard presets, 7% for **4940 -
Fachliteratur** and zero for small-business profiles and custom accounts outside the
standard catalog. Show the selected rate on the tax button or dropdown. A matching
receipt rule with explicit zero keeps that choice for the same account. Changing the
account replaces the tax treatment with the new suggestion. Reselecting the same account
keeps manual edits, including zero. Reopening an expense shows its saved account, rate
and treatment. Require an account and a submitted rate for every populated position.
A rule may prefill an account that remains in the catalog. If its account is unavailable,
show **Konto wählen** and require a current account. Use the account label to show a
narrower booking case, such as **Steuersatz laut Rechnung** for utility expenses. See the
[expense account reference](docs/expense-account-presets.md).

## Hosted invoices and documents

On **Import**, distinguish the Klar template columns from the German SumUp export.
Explain the single summary item, domestic EUR and 19% VAT limits, and supported payment
states alongside the upload control. For a paid invoice with multiple matching receipts
or a conflicting VAT rate, name the affected invoice and ask the user to check the payments.
For incomplete paid Klar items, ask for the description and unit price of each item.
Identify duplicate columns and conflicting invoice or customer tax details before retrying.

Show **E-Mail vorbereiten** on outgoing invoices with a PDF. Prefill the recipient when
available, open the draft in the user's email application and offer a PDF download to attach.
When users book an uploaded document independently, ask for its gross amount and date.
When linked to an open outgoing payment, use that payment's amount and date.
Prefill a learned account only while it is available in the active profile. When an
account is unavailable, show **Konto wählen** and **Steuer wählen** in the receipt
and its split positions. Apply the expense VAT suggestion when the user selects an account.

On narrow cards, wrap invoice identifiers and parties while keeping amounts, status and row
actions together. Recurring schedules keep the customer, interval, next run and amount in one
entry. Stack the service description or allocation account above the numeric controls when an
editor row is narrow. Keep the allocation sum and final action within the dialog.

## Hosted reports

Keep each VAT row's description, identifiers, tax base and tax together. Show a secondary
tax identifier only when the report supplies one. In a narrow report,
give the description its own line and label the values inside the row. Keep the report close
control inside the dialog at every supported width.

## Outgoing invoice import

On **Import**, keep the CSV template and SumUp upload separate from **E-Rechnung importieren**.
**Rechnung prüfen** shows the issuer and customer, invoice number, issue and due dates,
service period, individual items, net, VAT and gross before any write. Changing the file
clears the preview. **Als offen importieren** leads to the outgoing year folder.
The **Von** field shows the issuer from the imported document.
The invoice action downloads an XML original or opens the original PDF. Offer a PDF
email draft only for the latter.

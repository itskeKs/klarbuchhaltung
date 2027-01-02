# Architecture

Klarbuchhaltung keeps bookkeeping data in independent SQLite ledgers. The Flask web app,
CLI and tool interfaces share the same domain logic. The hosted stack adds a gateway
and Enable Banking integration around two private instances of the Flask app.

## Layers and entry points

| Layer | Code | Responsibility |
| --- | --- | --- |
| Domain and storage | [core.py](../core.py) | Profile and attachment paths, schema upgrades, bookkeeping, reports and invoice PDFs. |
| Web | [app.py](../app.py), [templates](../templates), [static](../static) | Flask routes, Jinja views, form handling and browser presentation. |
| Local tools | [bookkeeping.py](../bookkeeping.py), [assistant.py](../assistant.py), [mcp_server.py](../mcp_server.py), [wirex.py](../wirex.py) | CLI, assistant tools, stdio MCP and local Wirex integration. |
| Hosted boundary | [gateway](../hosted/gateway.py), [tenant](../hosted/tenant.py), [Compose](../compose.hosted.yml) | HTTPS edge routing, login, tenant proxy authentication, endpoint permissions and per-tenant runtime. |
| Hosted provider | [bank service](../hosted/bank_service.py), [Enable Banking client](../hosted/enable_banking.py) | Consent, bank queries, scheduling and conversion into local transactions. |
| Public site | [site](../site), [worker.js](../worker.js) | Static marketing pages and public redirects. |

Change the storage or domain logic before changing the entry points that depend on it.
Keep bookkeeping and report definitions in the domain layer. Browser styling and hosted
request trust belong to the respective outer layers.

## Outgoing invoice data

`core.invoice_export_data` reads the saved buyer, dates, currency, VAT treatment and
ordered lines alongside the current company details. It checks each line and the
invoice totals using decimal arithmetic. It rounds VAT once per rate. If the sum
differs from the saved VAT, the export stops with a German error showing both
amounts. The mapping leaves the ledger and PDF unchanged.

## Hosted request and data boundaries

The external HTTPS proxy reaches only the gateway. The gateway assigns a signed-in user
to one tenant and proxies to that tenant on its private network. Each tenant has its own
gateway token, data volume and bank credentials. The tenant checks the internal token,
login context, endpoint allowlist and CSRF before a state-changing request. Bank callbacks
complete consent only in the matching signed-in context. Keep local-only features disabled
and use the existing tenant-aware attachment response.

The bank service queues consent imports, manual refreshes and daily sync. It preserves
provider references for deduplication and keeps transactions ready for the user's booking
decision. An imported payment can count directly as income or be assigned to an invoice.
The selected treatment contributes once, in accordance with the configured timing and
VAT basis. Preserve closed periods and keep a failed import from producing partial or
unconverted ledger entries.

For a paid SumUp or Klar CSV invoice with an explicit number, the import checks direct
taxable EUR receipts on the payment date for the same gross amount. The entire payment
description must match the invoice number alone or the number and customer name in
either order, separated by a space. Amount alone never identifies the payment.
A unique match with the same VAT rate is assigned in the invoice insertion transaction.
If several receipts match one invoice, several invoice numbers match one receipt,
or the VAT rate conflicts, the affected invoices are rejected and receipts stay unchanged.
Paid rows with the same number and different customers are rejected together
so one customer cannot claim another customer's receipt. Repeated SumUp entries
for a paid number must agree on payment status, date and gross amount. Identical
repeats are skipped after the first successful import. Klar invoice lines must
agree on any payment date they supply. Each paid item requires a description
and an explicit unit price, which may be zero. Do not price a rejected invoice
from a subset of its lines.

Before posting, both readers collect possible claims from the whole upload.
Only an explicit unpaid SumUp row without a transfer or a Klar group with
blank payment dates indicates no payment. A contradictory status cannot
hide a transfer. Rejected rows can block another claim but cannot authorize
a link. A known date or gross amount rules out a different payment even if
the other field is unreadable. A SumUp amount rules out a competing claim only when net, 19% VAT,
gross and transfer agree. Conflicting amounts or incomplete items leave
the total uncertain. When a customer is missing, the complete invoice number
alone or at either end of a space-separated reference can block assignment.
A damaged repeat also blocks posting another SumUp row for the same number.
Klar continuation lines can precede the header. If the group cannot be
priced coherently, an unnamed line retains its missing-customer veto. Supplied invoice details
must agree across paid lines. A shifted or truncated row cannot establish
a payment date, amount or customer. Duplicate Klar invoice headings are
rejected before reading records. Conflicting tax treatments for the same
customer on a paid Klar invoice block all rows for that customer, including
when the uploaded VAT details contradict the register. A foreign VAT ID on
a paid SumUp row is incompatible with a domestic receipt. Customer creation and
invoice insertion share a transaction so rejected rows cannot change the
tax basis for a retry. Later invoices resolve customers created earlier in
the upload before calculating VAT. When the declared kind is invalid or conflicts
with customer details on domestic VAT, both possible gross amounts can block
a rival claim. Only the resolved customer treatment can authorize a match.
If another connection commits during claim collection or posting, the
import rejects the remaining paid invoices under the write lock. Retry
the upload to check them against the updated ledger.
Check the original bookings before retrying. Repeated invoice numbers are skipped.
A reference outside these forms requires manual reconciliation before import.

Domestic output VAT in periodic and annual reports is rounded to cents on each
invoice's net subtotal per rate before summing. Direct receipts retain their own
rounding. Regenerating even a closed period can therefore change reported VAT
and the balance due. Two invoices of EUR 100.03 net at 19% now yield EUR 38.02
instead of EUR 38.01. Adding EUR 100.06 at 7% to each invoice changes the 7%
component from EUR 14.01 to EUR 14.00, offsetting that increase. These are
examples, not a bound on the difference. Reports do not rewrite stored invoices,
payments or period locks. Historical mixed-rate invoices whose stored VAT was
rounded across rates can still differ from the sum of the reported components.

Automatic bank matching considers unlinked invoices with a missing or empty payment
date. Among equal gross amounts it prefers the closest issue date. It rechecks both
the receipt and the invoice under a SQLite write lock before linking them. An unrelated
receipt cannot move a paid invoice into another reporting period, even when the original
payment has no linked transaction.

## Storage and compatibility

A source run defaults to the checkout for data unless `BB_HOME` is set. Local profiles have
separate configuration and data subtrees.
Hosted fixes the tenant root and disables profile switching. Configuration, SQLite files,
bank statements, attachments and PDFs belong to their selected data root. Document
references should remain portable across a profile move and upgrades must still read
historic layouts. Preserve schema upgrades in `core.init_schema()` and cover older data in tests.

Invoice creation checks the normalized PDF filename and inserts the invoice under one
SQLite write lock. This protects attachments across concurrent imports and both CSV
formats. A number or ID lookup in the CLI or assistant must identify a single invoice.
An exact invoice number lookup uses the original number, including numeric SumUp numbers.

[The e-invoice reader](../einvoice.py) uses pypdf to extract the embedded CII attachment,
including the XRechnung profile (`xrechnung.xml`). It parses XML with defusedxml and
rejects DTDs and external resources. Preview and
confirmation each read the uploaded bytes. The browser resubmits the same file with its
preview digest. The ledger checks the amounts, invoice number and period again, stores the
issuer in the invoice notes and references the original through the existing relative
attachment path. Period closure and the final check before insertion take the same SQLite
write lock. The import removes the new file if insertion fails. XML is download-only.

See [feature status](feature-status.md), [operations](operations/README.md) and
[pytest conventions](../features/README.md).

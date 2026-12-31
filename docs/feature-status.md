# Feature status

This catalog describes the current code paths. Hosted entries identified here have local
automated coverage using fixture state. See the [acceptance journeys](acceptance/journeys.md)
for checks against a running product.

| Area | Current behavior | Main evidence |
| --- | --- | --- |
| Setup and profiles | Hosted first-run setup is per tenant. The standalone source run can create and switch local profiles. | [Hosted](../tests/test_hosted.py), [setup](../tests/test_setup.py), [profiles](../tests/test_profile.py) |
| Invoices and customers | Create domestic, EU and third-country invoices, produce PDFs and record payment. Hosted users can prepare an email draft for an outgoing invoice with a PDF. Import the Klar CSV template or a German SumUp invoice export. The latter uses semicolons and supports domestic EUR invoices at 19% VAT, unpaid or paid in full with a payment date. Each invoice becomes one summary item with its original number and due date. SumUp totals must survive storage to the cent. Both formats skip repeated numbers and reject numbers that differ only by case or Unicode normalization to protect existing PDFs. | [Invoices](../tests/test_invoices.py), [CSV imports](../tests/test_fx_import.py), [customers](../tests/test_customers.py), [route tests](../tests/test_web_routes.py) |
| Outgoing e-invoices | Preview and confirm own XRechnung XML (UBL or CII) and ZUGFeRD PDFs with embedded CII under **Import**. Supports domestic EUR invoices at 19% VAT with an explicit due date, full balance due and no adjustments. Service periods need a start date and must agree across the invoice and its lines. A separate delivery date must match a period boundary. Keep the original and record payment separately. | [Upload and originals](../tests/test_web_routes.py), [ledger](../tests/test_fx_import.py), [tenant isolation](../tests/test_hosted.py) |
| Transactions and expenses | Use manual or imported payments, attach and book documents, categorize receipts and reconcile invoices. The shared SKR03 expense presets suggest editable VAT rates on payments, receipts and split positions. Eligible hosted EUR receipts support direct 19% and 7% VAT booking. Closed periods restrict booking changes. | [Transactions](../tests/test_transactions.py), [documents](../tests/test_documents.py), [expense presets](expense-account-presets.md), [hosted accounting](../tests/test_hosted.py) |
| Reports | Provide EÜR, VAT summaries and ZM, with tests for period boundaries, income treatments and VAT types. The output supports manual filing. | [Reports](../tests/test_reports.py), [VAT types](../tests/test_vat_kinds.py) |
| Hosted gateway | Authenticate users, isolate ledgers and deny local-only endpoints. | [Hosted](../tests/test_hosted.py) |
| Hosted deployment | Deploy the latest merged revision after both main-branch workflows pass. Verify the gateway, tenant images and public login form. | [Deployment tests](../tests/test_hosted_deployment.py), [Compose rehearsal](../tests/compose_deployment.py), [operator guide](../hosted/README.md#deploy-merges-to-buhafoguapp) |
| Hosted bank integration | Configure tenant credentials and import booked bank history through read-only Enable Banking consent. Initial, daily and manual sync share the same importer and preserve existing payments and assignments. CSV export includes confirmed payments with an unresolved booking month. | [Hosted](../tests/test_hosted.py), [operator guide](../hosted/README.md) |
| Other entry points | Standalone source run, CLI, MCP and local integrations. The gateway permits only its explicit hosted web surface. | [README](../README.md), [CLI](../tests/test_cli.py), [MCP](../tests/test_mcp.py) |
| Public site | Static landing page and redirect worker, independent of the hosted ledger. | [Public site](../site), [worker](../worker.js) |

Update this page when a change affects availability, support or its test evidence.

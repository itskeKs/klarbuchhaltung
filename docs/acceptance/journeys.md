# Hosted core journeys

Run each journey on fresh synthetic data or reset to the stated starting point. The two
people in the sample have separate browser sessions and temporary ledgers. Use the local
fixture from [acceptance setup](README.md).

## Sample world

- Alex runs **Sample Studio A** and Blake runs **Sample Studio B**. Neither ledger starts
  with invoices, payments or documents. Both use EUR. Alex uses regular VAT with cash-basis
  accounting and quarterly VAT reports.
- The stub bank for Alex returns one settled domestic payment of EUR 119.00 on
  2026-03-10 with the same provider reference on every refresh.
- The domestic customer is **Sample Customer GmbH**. An invoice dated 2026-03-05 has
  one consulting item for EUR 100.00 net at 19% VAT.
- Use a one-page synthetic receipt named `sample-receipt.pdf` with the visible text
  "Sample Studio A, 10 March 2026, EUR 119.00".

These fixture values define the browser walkthrough. The pytest `StubProvider` returns a
booked EUR 119.00 credit, a booked EUR 23.00 debit on the next page and a pending payment.
It uses dates relative to the test run. For the reporting and invoice browser walkthroughs,
set the stub credit's date to 10 March 2026.

## 1. Keep two ledgers separate

**Goal** Alex and Blake can finish setup and return to their own bookkeeping.

**Do** Sign in as each person in separate browser sessions. Complete each setup with the
sample business name, then open its profile. Sign Alex out and attempt to revisit
**Dokumente** in that session.

**Expected** Each profile shows its own business name. Alex is sent to sign-in when trying
to reopen files while signed out. Hosted navigation does not offer the terminal or local
profile switching.

**Browser checks** Sign-in and setup at desktop width and 360 px.

**Automated coverage** [Hosted integration](../../tests/test_hosted.py).

## 2. Import a bank payment once

**Goal** Alex can connect the fixture bank and receive a payment once.

**Do** From Alex's **Banking** page, start consent with the stub bank and complete the
return in the same browser. Wait for the import, then sync again using **Jetzt synchronisieren**.
Open **Zahlungen** in both ledgers.

**Expected** Alex sees one open EUR 119.00 payment. The second sync reports zero new
transactions and the payment still appears once. Blake's ledger contains no matching payment.

**Browser checks** Banking status and the payment list at desktop width and 360 px.

**Automated coverage** [Hosted integration and scheduled sync](../../tests/test_hosted.py).

## 3. Book and report income directly

**Goal** Alex can report a received payment without creating an invoice.

**Do** Starting with the open EUR 119.00 bank payment, book it as domestic income at 19% VAT
without assigning an invoice. Open reports for Q1 2026.

**Expected** The payment contributes EUR 100.00 net and EUR 19.00 VAT, exactly once in
the reporting period that contains 10 March. The gross income contribution is EUR 119.00.
There is no invoice for the payment.

**Browser checks** Payment booking and report values at desktop width and 360 px.

**Automated coverage** [Direct hosted income reporting](../../tests/test_hosted.py) and
[report boundaries](../../tests/test_reports.py).

## 4. Assign a payment to an invoice

**Goal** Alex can see that the customer's invoice has been paid.

**Do** In a fresh ledger, create the sample consulting invoice and open its PDF.
Confirm that it is unpaid before assigning the open EUR 119.00 payment with receipt
date 10 March. Open the Q1 report.

**Expected** The PDF shows EUR 100.00 net, EUR 19.00 VAT and EUR 119.00 due.
The invoice shows as paid after assignment. The report still contains one EUR 100.00
net contribution and EUR 19.00 VAT for the payment.

**Browser checks** Invoice list and the payment assignment at desktop width and 360 px.

**Paid CSV import** In a fresh ledger, book EUR 119.00 on 10 October 2026 as domestic
income at 19% with description `TEST-001 Müller GmbH`. Import the paid SumUp invoice
TEST-001 twice. After each upload, October shows one journal entry, EUR 100.00 net,
EUR 19.00 VAT and EUR 119.00 gross. With no expenses the BWA shows EUR 100.00
net revenue and profit.

**Automated coverage** [Paid imports](../../tests/test_fx_import.py),
[invoices](../../tests/test_invoices.py) and
[hosted assignment and reporting](../../tests/test_hosted.py).

## 5. Retrieve a private receipt

**Goal** Alex can find the saved receipt while Blake has access only to their own files.

**Do** Upload the sample receipt in Alex's **Dokumente** and open or download it from the
list. In Blake's session, open **Dokumente** and then visit the copied receipt link.

**Expected** Alex receives the receipt containing the sample text. Blake sees no
matching list entry and receives no document when using Alex's link.

**Browser checks** Files list and document viewer at desktop width and 360 px.

**Automated coverage** [Hosted tenant file isolation](../../tests/test_hosted.py) and
[document storage](../../tests/test_documents.py).

After uploading the receipt, open it for review. Try to book it without a payment, amount
or date and confirm that the form asks for the missing fields. Enter a gross amount of
EUR 119.00 and the receipt date, then book it. Expect one expense on 10 March 2026 and
a receipt shown as booked.

### Check expense VAT suggestions

Use a fresh regular VAT profile with two outgoing fuel payments of EUR 119.00 each on
10 March 2026. In **Zahlungen**, select **Nicht zugeordnet** and assign the first payment
to **4530 - Laufende Kfz-Betriebskosten**. Check that **19% VSt.** is selected. Choose
**ohne USt.**, select 4530 again and save. The filter stays active and shows only the
second payment. Switch to **Alle** and reopen the first expense. Expect **ohne USt.**,
EUR 119.00 net expense and zero input VAT. Select **4940 - Fachliteratur** and check
**7% VSt.**. Close without saving.

Assign the second payment to 4530 and save with the suggested 19%. Expect EUR 100.00
net expense and EUR 19.00 input VAT. For the first quarter of 2026, check EUR 219.00
net on account 4530 and EUR 19.00 input VAT. Repeat the payment and receipt controls
at desktop width and 360 px, including the rate on each split position.

**Automated coverage** [Payment and receipt checks](../../tests/test_hosted.py) and
[touch controls](../../tests/test_hosted_touch.py).

**Payment picker** [Desktop before](../screenshots/expense-vat/before-1440.png),
[desktop after](../screenshots/expense-vat/after-1440.png),
[360 px before](../screenshots/expense-vat/before-360.png) and
[360 px after](../screenshots/expense-vat/after-360.png).

## 6. Reconcile incomplete bank statements and export confirmed payments

Run the two-page fixture with Alex's clean ledger in one browser session. Open **Banking**,
connect the fixture bank and wait for two imports. Choose **Jetzt synchronisieren** twice.
Reload the banking page after each completed sync. Both report zero new transactions.
Open **Zahlungen**. **Geldeingang** is EUR 119.00, **Geldausgang** is EUR −23.00 and
**Netto** is EUR 96.00. **Nicht zugeordnet** shows both booked payments. Blake's list is
empty and its net is EUR 0.00. As Alex, choose **Buchungssatz zuweisen** on the EUR −23.00
payment and save it as a business expense. At desktop width and 360 px, the page stays
open with **Nicht zugeordnet** active, one open payment and only the EUR 119.00 receipt
visible. Switch to **Alle** to see the new expense and the unchanged EUR 96.00 net.
Sync again. The category stays assigned. Disconnect the account. Both payments remain
under **Zahlungen**.

For a statement totaling EUR 205.00 that proves one extra EUR 119.00 receipt
with either of two references, find one **Kontoauszug prüfen** payment under
**Zahlungen**. It stays open for statement review. Repeating the import leaves
the total, the other payments and their assignments intact.

When the same reported movements lack a verified opening balance, **Zahlungen**
shows five booked payments and EUR 86.00 net. The possible EUR 119.00 appears in
a separate statement-review notice and stays outside the totals. A verified
opening balance of EUR 0.00 confirms the neutral payment and clears the notice.
A verified opening balance of EUR 119.00 clears the notice without a new receipt.

When the statement confirms the EUR 119.00 payment but cannot determine
whether November or December contains it, the combined period shows six
payments and EUR 205.00 net. Each month shows the confirmation below its own
totals and keeps the EUR 119.00 outside them. Sync again with the booking day
provided. Only the identified month's totals change. The combined period
still shows six payments and EUR 205.00 net.

Download **Export CSV** before and after the bank supplies the date. Both files
contain six movements totaling EUR 205.00. Before resolution, the confirmed
receipt has a blank date and **Buchungsmonat noch offen** in its description.
After resolution it appears once with its booking date. Blake's CSV has only
the column headers.

[Banking guide](../../hosted/README.md) · [Regression tests](../../tests/test_hosted.py)

## Import issued e-invoices

In a fresh EUR ledger, open **Import** and choose the synthetic XRechnung XR-001
(EUR 100 net, EUR 19 VAT). Select **Rechnung prüfen**, check the parties, dates,
items and amounts and choose **Als offen importieren**. Repeat with the ZUGFeRD
PDF ZF-002 (EUR 200 net, EUR 38 VAT).

Both outgoing invoices are open. The overview shows EUR 357 outstanding.
Download each original from its invoice and compare it with the upload. Upload both
again. Each existing number is reported and the count stays at two.

**Automated coverage** [Import and download](../../tests/test_web_routes.py) and
[hosted isolation](../../tests/test_hosted.py).

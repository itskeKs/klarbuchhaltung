"""Wechselkurse (aus dem Cache, ohne Netz) und Rechnungs-CSV-Import."""
from itertools import permutations

import pytest

import core


# ── Wechselkurse ─────────────────────────────────────────────────────────
def seed_rate(conn, base, quote, rate, on_date):
    core._fx_store(conn, on_date, base, quote, rate)


def test_fx_gleiche_waehrung(conn):
    assert core.fx_rate(conn, "EUR", "EUR") == 1.0


def test_fx_usdc_wird_wie_usd_behandelt(conn):
    assert core.fx_rate(conn, "USDC", "USD") == 1.0


def test_fx_aus_cache(conn):
    seed_rate(conn, "USD", "EUR", 0.92, "2026-03-01")
    assert core.fx_rate(conn, "USD", "EUR", "2026-03-01") == 0.92


def test_fx_ohne_cache_wuerde_ins_netz(conn):
    # conftest hat urlopen zugenagelt -> Beweis, dass ohne Cache Netz nötig wäre
    with pytest.raises(AssertionError, match="Netz"):
        core.fx_rate(conn, "USD", "EUR", "2020-01-01")


def test_to_home_gleiche_waehrung(conn):
    core.save_settings({"home_currency": "EUR"})
    assert core.to_home(conn, 100, "EUR") == (100.0, 1.0)


def test_to_home_mit_kurs(conn):
    core.save_settings({"home_currency": "EUR"})
    seed_rate(conn, "USD", "EUR", 0.90, "2026-03-01")
    betrag, kurs = core.to_home(conn, 100, "USD", "2026-03-01")
    assert betrag == 90.0 and kurs == 0.90


def test_to_home_bei_netzfehler_none(conn):
    core.save_settings({"home_currency": "EUR"})
    # kein Cache-Eintrag -> to_home fängt den Fehler ab und liefert (None, None)
    assert core.to_home(conn, 100, "USD", "2020-01-01") == (None, None)


# ── Rechnungs-CSV-Import ─────────────────────────────────────────────────
CSV = """number,issue_date,kind,customer_name,customer_address,customer_vat_id,description,quantity,unit,unit_price,vat_rate
2026-05-0001,2026-05-01,domestic,ACME GmbH,Hauptstr. 1; 10115 Berlin,,Beratung,10,h,100,19
"""


def test_import_erstellt_rechnung(conn, cfg):
    res = core.import_invoices_csv(conn, cfg, CSV, render=False)
    assert res["created"] == ["2026-05-0001"]
    assert res["skipped"] == [] and res["errors"] == []
    inv = core.get_invoice_by_number(conn, "2026-05-0001")
    assert inv["net"] == 1000.0 and inv["vat"] == 190.0
    assert core.list_customers(conn)[0]["address"] == "Hauptstr. 1\n10115 Berlin"


def test_import_gruppiert_positionen_je_nummer(conn, cfg):
    csv = ("number,issue_date,kind,customer_name,description,quantity,unit_price,vat_rate\n"
           "2026-05-0009,2026-05-01,domestic,ACME,Pos A,1,100,19\n"
           "2026-05-0009,2026-05-01,domestic,ACME,Pos B,2,50,19\n")
    core.import_invoices_csv(conn, cfg, csv, render=False)
    inv = core.get_invoice_by_number(conn, "2026-05-0009")
    assert len(core.get_invoice_items(conn, inv["id"])) == 2
    assert inv["net"] == 200.0                          # 100 + 2*50


def test_import_zeilen_ohne_nummer_je_eigene_rechnung(conn, cfg):
    csv = ("issue_date,kind,customer_name,description,quantity,unit_price,vat_rate\n"
           "2026-05-01,domestic,ACME,Pos A,1,100,19\n"
           "2026-05-02,domestic,ACME,Pos B,1,50,19\n")
    res = core.import_invoices_csv(conn, cfg, csv, render=False)
    assert len(res["created"]) == 2


def test_import_akzeptiert_deutsches_datum(conn, cfg):
    csv = ("issue_date,kind,customer_name,description,quantity,unit_price,vat_rate\n"
           "01.05.2026,domestic,ACME,Pos,1,100,19\n")
    core.import_invoices_csv(conn, cfg, csv, render=False)
    assert core.list_invoices(conn)[0]["issue_date"] == "2026-05-01"


def test_import_doppelte_nummer_wird_uebersprungen(conn, cfg):
    core.import_invoices_csv(conn, cfg, CSV, render=False)
    res = core.import_invoices_csv(conn, cfg, CSV, render=False)
    assert res["created"] == [] and len(res["skipped"]) == 1


def test_import_unbekannter_typ_meldet_fehler(conn, cfg):
    csv = ("issue_date,kind,customer_name,description,quantity,unit_price,vat_rate\n"
           "2026-05-01,mars,ACME,Pos,1,100,19\n")
    res = core.import_invoices_csv(conn, cfg, csv, render=False)
    assert res["created"] == [] and len(res["errors"]) == 1


def test_import_leere_csv(conn, cfg):
    res = core.import_invoices_csv(conn, cfg, "", render=False)
    assert res["errors"]


@pytest.mark.parametrize("raw,kind", [
    ("inland", "domestic"), ("EU", "eu"), ("reverse-charge", "eu"),
    ("drittland", "third"), ("uk", "third"), ("", "domestic"),
])
def test_norm_kind_aliase(raw, kind):
    assert core._norm_kind(raw) == kind


def test_norm_kind_unbekannt():
    assert core._norm_kind("mars") is None


def test_sumup_invoice_import(conn, cfg, sumup_csv):
    result = core.import_invoices_csv(conn, cfg, sumup_csv, render=False)
    assert result == {"created": ["TEST-001", "TEST-002"], "skipped": [], "errors": []}
    paid, unpaid = core.list_invoices(conn)
    assert (paid["customer_name"], paid["issue_date"], paid["due_date"], paid["paid_date"]) == (
        "Müller GmbH", "2026-10-01", "2026-10-31", "2026-10-10")
    assert (unpaid["customer_name"], unpaid["issue_date"], unpaid["due_date"], unpaid["paid_date"]) == (
        "Beispiel AG", "2026-10-02", "2027-01-14", None)
    for invoice, amounts, description in [(paid, (100, 19, 119), "Beratung"), (unpaid, (200, 38, 238), "Wartung")]:
        assert tuple(invoice[k] for k in ("net", "vat", "gross")) == amounts
        item, = core.get_invoice_items(conn, invoice["id"])
        assert (item["description"], item["vat_rate"], item["quantity"]) == (description, 19, 1)
    again = core.import_invoices_csv(conn, cfg, sumup_csv, render=False)
    assert len(again["skipped"]) == 2 and not again["errors"]
    assert len(core.list_invoices(conn)) == 2


@pytest.mark.parametrize("old,new,message", [
    ("119,00", "119,01", "Gesamtbetrag"),
    ("19,00;", "17,00;", "19 %"),
    ("100,00", "100,001", "Nettobetrag"),
    ("Vollständig bezahlt", "Teilweise bezahlt", "Zahlungsstatus"),
    ("Vollständig bezahlt", "Unbezahlt", "Zahlung"),
    ("119.00 EUR", "19.00 EUR", "Zahlung"),
    ("2026-10-10", "", "Zahlungsdatum"),
    (";EUR;", ";USD;", "EUR"),
    (";DE;DE;Inland", ";AT;DE;EU", "Inland"),
    ("TEST-001", "../TEST-001", "Rechnungsnummer"),
    ("31.10.2026", "", "Fälligkeitsdatum"),
])
def test_sumup_invalid_row_isolated(conn, cfg, sumup_csv, old, new, message):
    result = core.import_invoices_csv(conn, cfg, sumup_csv.replace(old, new, 1), render=False)
    assert message in result["errors"][0]
    assert result["created"] == ["TEST-002"]
    assert [c["name"] for c in core.list_customers(conn)] == ["Beispiel AG"]


@pytest.mark.parametrize("period", ["2026-Q4", "2027-01"])
def test_sumup_closed_issue_or_payment(conn, cfg, sumup_csv, period):
    core.close_period(period)
    text = sumup_csv.replace("2026-10-10", "2027-01-10")
    result = core.import_invoices_csv(conn, cfg, text, render=False)
    assert "festgeschrieben" in result["errors"][0]
    assert core.get_invoice_by_number(conn, "TEST-001") is None


def test_sumup_local_number_keeps_next_invoice_available(conn, cfg, sumup_csv):
    text = sumup_csv.replace("TEST-001", "2026-10-0001")
    core.import_invoices_csv(conn, cfg, text, render=False)
    assert core.next_invoice_number(conn, 2026, 10) == ("2026-10-0002", 2)


@pytest.mark.pdf
def test_sumup_pdf_uses_exported_terms(conn, cfg, sumup_csv):
    from pypdf import PdfReader

    core.import_invoices_csv(conn, cfg, sumup_csv)
    invoice = core.get_invoice_by_number(conn, "TEST-001")
    pdf = PdfReader(core.abs_pfad(invoice["pdf_path"]))
    assert "Payment within 30 days" in pdf.pages[0].extract_text()


@pytest.mark.pdf
@pytest.mark.parametrize("existing, incoming", [("TEST-001", "test-001"), ("Ä-001", "A\u0308-001")])
def test_sumup_preserves_existing_pdf(conn, cfg, sumup_csv, existing, incoming):
    header, first, second = sumup_csv.splitlines()
    core.import_invoices_csv(conn, cfg, header + "\n" + first.replace("TEST-001", existing))
    invoice = core.get_invoice_by_number(conn, existing)
    path = core.abs_pfad(invoice["pdf_path"])
    original = path.read_bytes()
    result = core.import_invoices_csv(conn, cfg, header + "\n" + second.replace("TEST-002", incoming))
    assert path.read_bytes() == original
    assert not result["created"] and "Rechnungsnummer" in result["errors"][0]
    assert len(core.list_invoices(conn)) == 1


@pytest.mark.pdf
@pytest.mark.parametrize("incoming, outcome", [("test-001", "errors"), ("TEST-001", "skipped")])
def test_sumup_interleaved_imports_preserve_first_pdf(conn, cfg, sumup_csv, monkeypatch, incoming, outcome):
    header, first, second = sumup_csv.splitlines()
    create = core.create_invoice

    def interleave(*args, **kwargs):
        monkeypatch.setattr(core, "create_invoice", create)
        other = core.db()
        try:
            result = core.import_invoices_csv(other, cfg, header + "\n" + first)
            assert result["created"] == ["TEST-001"]
            invoice = core.get_invoice_by_number(other, "TEST-001")
            path = core.abs_pfad(invoice["pdf_path"])
            original = path.read_bytes()
        finally:
            other.close()
        try:
            return create(*args, **kwargs)
        finally:
            assert path.read_bytes() == original

    monkeypatch.setattr(core, "create_invoice", interleave)
    text = header + "\n" + second.replace("TEST-002", incoming)
    result = core.import_invoices_csv(conn, cfg, text)
    assert not result["created"] and len(result[outcome]) == 1
    assert not result["skipped" if outcome == "errors" else "errors"]
    assert len(core.list_invoices(conn)) == 1
    assert not conn.in_transaction


@pytest.mark.pdf
def test_klar_import_preserves_sumup_pdf(conn, cfg, sumup_csv):
    header, first, _ = sumup_csv.splitlines()
    number = "INV-2026-10-0001"
    core.import_invoices_csv(conn, cfg, header + "\n" + first.replace("TEST-001", number))
    path = core.abs_pfad(core.get_invoice_by_number(conn, number)["pdf_path"])
    original = path.read_bytes()
    text = CSV.replace("2026-05-0001", number.lower()).replace("2026-05-01", "2026-10-01")
    result = core.import_invoices_csv(conn, cfg, text)
    assert not result["created"] and "Rechnungsnummer" in result["errors"][0]
    assert path.read_bytes() == original
    assert len(core.list_invoices(conn)) == 1
    assert not conn.in_transaction


def test_sumup_rejects_amounts_that_lose_cents_in_storage(conn, cfg, sumup_csv):
    header, _, second = sumup_csv.splitlines()
    text = header + "\n" + second.replace(
        "200;38;238;EUR", "9999999999999999,00;1899999999999999,81;11899999999999998,81;EUR")
    result = core.import_invoices_csv(conn, cfg, text, render=False)
    assert not result["created"] and "centgenau" in result["errors"][0]
    assert not core.list_invoices(conn) and not core.list_customers(conn)


@pytest.mark.parametrize("number", ["1", "9" * 80])
def test_sumup_unambiguous_numeric_lookup(conn, cfg, sumup_csv, number):
    header, _, second = sumup_csv.splitlines()
    text = header + "\n" + second.replace("TEST-002", number)
    core.import_invoices_csv(conn, cfg, text, render=False)
    assert core.find_invoice(conn, number)["number"] == number


def direct_receipt(conn, description, date="2026-10-10", amount=119):
    tid = core.create_manual_transaction(conn, date, description, amount)
    core.set_tx_category(conn, tid, "einnahme_ust19")
    return tid


KLAR_PAID = """number,issue_date,kind,customer_name,description,unit_price,vat_rate,paid_date
2026-10-0001,2026-10-01,domestic,Müller GmbH,Beratung,100,19,2026-10-10
"""


@pytest.mark.parametrize("number", ["TEST-001", "2026-10-0001"])
def test_paid_import_counts_direct_receipt_once(conn, cfg, sumup_csv, number):
    text = sumup_csv if number == "TEST-001" else KLAR_PAID
    tid = direct_receipt(conn, f"{number} Müller GmbH")
    lo, hi, _ = core.period_bounds(2026, "month", 10)
    for attempt in range(2):
        result = core.import_invoices_csv(conn, cfg, text, render=False)
        assert not result["errors"]
        assert bool(result["skipped"]) == bool(attempt)
        rows = core.list_ledger(conn, lo, hi)
        report = core.euer(conn, cfg, lo, hi)
        vat = core.vat_data(conn, cfg, 2026, 4)
        assert (len(rows), report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"],
                vat["net19"], vat["ust19"]) == (1, 100, 19, 119, 100, 19)
        invoice = core.get_invoice_by_number(conn, number)
        assert invoice["paid_date"] == "2026-10-10"
        assert core.get_transaction(conn, tid)["invoice_id"] == invoice["id"]


def test_paid_import_rejects_ambiguous_receipts(conn, cfg, sumup_csv):
    ids = [direct_receipt(conn, "TEST-001 Müller GmbH") for _ in range(2)]
    result = core.import_invoices_csv(conn, cfg, sumup_csv, render=False)
    assert result["errors"] and result["created"] == ["TEST-002"]
    assert core.get_invoice_by_number(conn, "TEST-001") is None
    for tid in ids:
        tx = core.get_transaction(conn, tid)
        assert (tx["invoice_id"], tx["category"]) == (None, "einnahme_ust19")


@pytest.mark.parametrize("description,date,amount", [
    ("Unrelated", "2026-10-10", 119),
    ("TEST-0012 Müller GmbH", "2026-10-10", 119),
    ("TEST-001 Müller GmbH", "2026-10-11", 119),
    ("TEST-001 Müller GmbH", "2026-10-10", 120),
])
def test_paid_import_keeps_other_receipts(conn, cfg, sumup_csv, description, date, amount):
    tid = direct_receipt(conn, description, date, amount)
    assert "TEST-001" in core.import_invoices_csv(conn, cfg, sumup_csv, render=False)["created"]
    assert core.get_transaction(conn, tid)["invoice_id"] is None


def test_paid_klar_import_preserves_closed_receipt(conn, cfg):
    tid = direct_receipt(conn, "2026-10-0001 Müller GmbH")
    core.close_period("2026-10")
    result = core.import_invoices_csv(conn, cfg, KLAR_PAID, render=False)
    assert result["errors"] and not result["created"]
    assert core.get_transaction(conn, tid)["invoice_id"] is None


def test_paid_import_preserves_conflicting_tax_treatment(conn, cfg, sumup_csv):
    tid = direct_receipt(conn, "TEST-001")
    core.set_tx_category(conn, tid, "einnahme_ust7")
    result = core.import_invoices_csv(conn, cfg, sumup_csv, render=False)
    assert result["errors"] and core.get_invoice_by_number(conn, "TEST-001") is None
    assert core.get_transaction(conn, tid)["category"] == "einnahme_ust7"


@pytest.mark.parametrize("reverse", [False, True])
def test_paid_import_rejects_competing_invoice_references(conn, cfg, sumup_csv, reverse):
    header, paid, _ = sumup_csv.splitlines()
    other = paid.replace("Müller GmbH", "Beispiel AG").replace("TEST-001", "TEST-001 Müller GmbH")
    rows = [other, paid] if reverse else [paid, other]
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
    assert len(result["errors"]) == 2 and not result["created"]
    assert core.get_transaction(conn, tid)["invoice_id"] is None


@pytest.mark.parametrize("number", ["TEST-001", "2026-10-0001"])
@pytest.mark.parametrize("order", list(permutations(range(3))))
def test_conflicting_group_keeps_competing_receipt_ambiguous(conn, cfg, sumup_csv, number, order):
    header, paid, *_ = (sumup_csv if number == "TEST-001" else KLAR_PAID).splitlines()
    reference = f"{number} Müller GmbH"
    conflict = paid.replace("Müller GmbH", "Beispiel AG")
    competing = conflict.replace(number, reference)
    rows = [paid, competing, conflict]
    tid = direct_receipt(conn, reference)
    lo, hi, _ = core.period_bounds(2026, "month", 10)
    corrected = [rows[i] for i in order if i != 2]
    outcomes = []
    for upload in ([rows[i] for i in order], corrected, corrected):
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *upload]), render=False)
        report = core.euer(conn, cfg, lo, hi)
        outcomes.append((result["created"], len(result["errors"]) > 0,
                         core.get_transaction(conn, tid)["invoice_id"], len(core.list_ledger(conn, lo, hi)),
                         report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"],
                         core.vat_data(conn, cfg, 2026, 4)["ust19"]))
    assert outcomes == [([], True, None, 1, 100, 19, 119, 19)] * 3


def test_paid_import_isolates_truncated_klar_row(conn, cfg):
    header, paid = KLAR_PAID.splitlines()
    truncated = paid.rsplit(",", 1)[0].replace("2026-10-0001", "2026-10-0002")
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, truncated, paid]), render=False)
    assert len(result["errors"]) == 1
    assert result["created"] == ["2026-10-0001"]


@pytest.mark.parametrize("reverse,invalid", [(False, False), (True, False), (False, True)])
def test_paid_sumup_conflicting_customers_do_not_share_receipt(conn, cfg, sumup_csv, reverse, invalid):
    header, paid, _ = sumup_csv.splitlines()
    other = paid.replace("Müller GmbH", "Beispiel AG")
    if invalid:
        paid = paid.replace("Inland", "Ausland")
    rows = [paid, other] if reverse else [other, paid]
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
    assert core.get_transaction(conn, tid)["invoice_id"] is None
    assert len(result["errors"]) == 2 and not result["created"]


@pytest.mark.parametrize("difference", ["date", "amount"])
def test_paid_sumup_distinguishes_competing_payment_details(conn, cfg, sumup_csv, difference):
    header, paid, _ = sumup_csv.splitlines()
    other = paid.replace("Müller GmbH", "Beispiel AG").replace("TEST-001", "TEST-001 Müller GmbH")
    if difference == "date":
        other = other.replace("2026-10-10", "2026-10-15")
    else:
        other = other.replace("100,00;19,00;119,00", "200,00;38,00;238,00").replace("119.00", "238.00")
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, paid, other]), render=False)
    assert not result["errors"]
    assert core.get_transaction(conn, tid)["invoice_id"] == core.get_invoice_by_number(conn, "TEST-001")["id"]


def test_einvoice_closed_period_and_storage_failure(conn, cfg, einvoices, monkeypatch):
    ubl, cii, pdf, plain = einvoices
    invoice = core.read_einvoice(conn, cii)
    assert invoice["number"] == "ZF-002"
    core.close_period("2026-02")
    with pytest.raises(ValueError, match="festgeschrieben"):
        core.import_einvoice(conn, cfg, cii)
    monkeypatch.setattr(core, "beleg_dir", lambda *args: core.DOC_DIR / "missing")
    with pytest.raises(OSError):
        core.import_einvoice(conn, cfg, ubl.replace(b"2026-02-01", b"2026-03-01"))
    assert not core.list_invoices(conn)
    assert not conn.execute("SELECT * FROM invoice_items").fetchall()


def test_einvoice_line_service_periods(conn, cfg, einvoices):
    ubl, cii, _, _ = einvoices
    period = ubl[ubl.index(b"<a:InvoicePeriod>"):ubl.index(b"</a:InvoicePeriod>") + len(b"</a:InvoicePeriod>")]
    line_only = ubl.replace(period, b"").replace(b"<a:Item>", period + b"<a:Item>")
    cii_period = (b"<r:BillingSpecifiedPeriod>"
                  b'<r:StartDateTime><u:DateTimeString format="102">20260101</u:DateTimeString></r:StartDateTime>'
                  b'<r:EndDateTime><u:DateTimeString format="102">20260131</u:DateTimeString></r:EndDateTime>'
                  b"</r:BillingSpecifiedPeriod>")
    marker = b"<r:SpecifiedTradeSettlementLineMonetarySummation>"
    cii = cii.replace(marker, cii_period + marker)
    conflicting = ubl.replace(b"<a:Item>", period.replace(b"01-01", b"01-10") + b"<a:Item>")
    with pytest.raises(ValueError, match="Leistungszeitraum"):
        core.import_einvoice(conn, cfg, conflicting)
    assert not core.list_invoices(conn)
    for raw in (line_only, cii):
        for row in (core.read_einvoice(conn, raw), core.import_einvoice(conn, cfg, raw)):
            assert (row["service_from"], row["service_to"]) == ("2026-01-01", "2026-01-31")


def test_einvoice_original_cannot_be_replaced(conn, cfg, einvoices):
    assert not core.is_einvoice({"pdf_path": "Invoice-E-Rechnung-123.pdf"})
    for raw in (einvoices[0], einvoices[2]):
        invoice = core.import_einvoice(conn, cfg, raw)
        assert core.is_einvoice(invoice)
        with pytest.raises(ValueError, match="Original"):
            core.set_invoice_pdf(conn, invoice["id"], b"replacement")
        with pytest.raises(ValueError, match="Original"):
            core.regenerate_invoice_pdf(conn, cfg, invoice["id"])
        assert core.abs_pfad(invoice["pdf_path"]).read_bytes() == raw


def test_einvoice_rejects_conflicting_cii_line_amounts(conn, cfg, einvoices):
    ubl, cii, _, _ = einvoices
    for marker, field in [
        (b"<r:ApplicableTradeTax>", b"<r:CalculatedAmount>1</r:CalculatedAmount>"),
        (b"<r:ApplicableTradeTax>", b"<r:BasisAmount>1</r:BasisAmount>"),
        (b"<r:SpecifiedTradeSettlementLineMonetarySummation>", b"<r:TaxTotalAmount>1</r:TaxTotalAmount>"),
        (b"<r:SpecifiedTradeSettlementLineMonetarySummation>", b"<r:GrandTotalAmount>201</r:GrandTotalAmount>"),
    ]:
        with pytest.raises(ValueError):
            core.import_einvoice(conn, cfg, cii.replace(marker, marker + field, 1))
    assert not core.list_invoices(conn)


def test_einvoice_rejects_malformed_or_unrepresentable_service_dates(conn, einvoices):
    ubl, cii, _, _ = einvoices
    delivery = b"<a:Delivery><b:ActualDeliveryDate>2026-03-15</b:ActualDeliveryDate></a:Delivery>"
    for raw in (ubl.replace(b"<a:TaxTotal>", delivery + b"<a:TaxTotal>"),
                cii.replace(b">20260301<", b">20260301<r:Extra/><"),
                ubl.replace(b"<b:StartDate>2026-01-01</b:StartDate>", b"")):
        with pytest.raises(ValueError):
            core.read_einvoice(conn, raw)


def test_einvoice_rejects_unreconciled_line_taxes_and_adjustments(conn, cfg, einvoices):
    ubl, cii, _, _ = einvoices
    tax = b'<a:TaxTotal><b:TaxAmount currencyID="EUR">1</b:TaxAmount></a:TaxTotal>'
    marker = b"<r:SpecifiedTradeSettlementLineMonetarySummation>"
    for raw in (ubl.replace(b"<a:Item>", tax + b"<a:Item>"),
                cii.replace(marker, marker + b"<r:TaxBasisTotalAmount>10</r:TaxBasisTotalAmount>"),
                cii.replace(marker, marker + b"<r:ChargeTotalAmount>30</r:ChargeTotalAmount>"),
                cii.replace(marker, marker + b"<r:AllowanceTotalAmount>1</r:AllowanceTotalAmount>")):
        with pytest.raises(ValueError):
            core.import_einvoice(conn, cfg, raw)
    assert not core.list_invoices(conn)
    assert not list(core.DOC_DIR.rglob("*.*"))


def test_period_closed_during_einvoice_storage_rolls_back(conn, cfg, einvoices, monkeypatch):
    make_directory = core.beleg_dir

    def close_before_storage(*args):
        core.close_period("2026-02")
        return make_directory(*args)

    monkeypatch.setattr(core, "beleg_dir", close_before_storage)
    with pytest.raises(ValueError, match="festgeschrieben"):
        core.import_einvoice(conn, cfg, einvoices[0])
    assert core.is_period_closed("2026-02")
    assert not core.list_invoices(conn)
    assert not conn.execute("SELECT * FROM invoice_items").fetchall()
    assert not list(core.DOC_DIR.rglob("*.*"))


def test_einvoice_rejects_conflicting_cii_price_before_discount(conn, cfg, einvoices):
    marker = b"<r:NetPriceProductTradePrice>"
    gross = (b"<r:GrossPriceProductTradePrice><r:ChargeAmount>120</r:ChargeAmount>"
             b"<r:AppliedTradeAllowanceCharge><r:ChargeIndicator><u:Indicator>false</u:Indicator>"
             b"</r:ChargeIndicator><r:ActualAmount>30</r:ActualAmount></r:AppliedTradeAllowanceCharge>"
             b"</r:GrossPriceProductTradePrice>")
    with pytest.raises(ValueError, match="Abschl"):
        core.import_einvoice(conn, cfg, einvoices[1].replace(marker, gross + marker))
    assert not core.list_invoices(conn)
    assert not list(core.DOC_DIR.rglob("*.*"))


def test_einvoice_rejects_partial_balances_before_creating_open_invoice(conn, cfg, einvoices):
    ubl, cii, _, _ = einvoices
    marker = b"</r:LineTotalAmount>"
    prepaid = b"<r:TotalPrepaidAmount>10</r:TotalPrepaidAmount><r:DuePayableAmount>228</r:DuePayableAmount>"
    payment = b'<a:PrepaidPayment><b:PaidAmount currencyID="EUR">10</b:PaidAmount></a:PrepaidPayment>'
    for raw in (cii.replace(marker, marker + prepaid, 1),
                cii.replace(marker, marker + b"<r:DuePayableAmount>228</r:DuePayableAmount>", 1),
                ubl.replace(b"<a:TaxTotal>", payment + b"<a:TaxTotal>")):
        with pytest.raises(ValueError):
            core.import_einvoice(conn, cfg, raw)
    assert not core.list_invoices(conn)
    assert not list(core.DOC_DIR.rglob("*.*"))


def test_paid_import_preserves_invoice_rounding(conn, cfg, sumup_csv):
    header, row, _ = sumup_csv.splitlines()
    row = row.replace("100,00;19,00;119,00", "100,03;19,01;119,04").replace(
        "100;19;119", "100.03;19.01;119.04").replace("119.00", "119.04")
    text = "\n".join([header, row, row.replace("TEST-001", "TEST-003")])
    ids = [direct_receipt(conn, f"{number} Müller GmbH", amount=119.04)
           for number in ("TEST-001", "TEST-003")]
    for attempt in range(3):
        if attempt:
            result = core.import_invoices_csv(conn, cfg, text, render=False)
            assert not result["errors"]
            assert len(result["created" if attempt == 1 else "skipped"]) == 2
            assert all(core.get_transaction(conn, tid)["invoice_id"] for tid in ids)
        vat = core.vat_data(conn, cfg, 2026, 4)
        income = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert vat["ust19"] == core.money(income["umsatz_ust"]) == core.money("38.02")
        assert vat["net19"] == core.money(income["income_net"]) == core.money("200.06")
        assert core.money(income["betriebseinnahmen"]) == core.money("238.08")


@pytest.mark.parametrize("closed", [False, True])
@pytest.mark.parametrize("taxation", ["ist", "soll"])
def test_historical_vat_rounds_per_invoice_and_rate(conn, cfg, closed, taxation):
    cfg["tax"]["taxation"] = taxation
    for _ in range(2):
        core.create_invoice(
            conn, cfg, customer=core.adhoc_customer("Muster"), kind="domestic",
            issue_date="2023-02-01", service_from="2023-02-01", service_to=None,
            paid_date="2023-02-10", render=False,
            items=[{"description": "Service", "unit_price": price, "vat_rate": rate}
                   for price, rate in [("50.01", 19), ("50.02", 19), ("100.06", 7)]])
    if closed:
        core.close_period("2023-02")
    before = list(conn.iterdump())
    locks = core.closed_periods()
    reports = [core.vat_data(conn, cfg, 2023, 1), core.vat_annual(conn, cfg, 2023)]
    assert list(conn.iterdump()) == before
    assert core.closed_periods() == locks
    assert core.is_period_closed("2023-02") == closed
    if closed:
        with pytest.raises(ValueError, match="festgeschrieben"):
            direct_receipt(conn, "Locked", date="2023-02-10")
    for report in reports:
        assert [report[k] for k in ("net19", "net7", "ust19", "ust7", "zahllast")] == [
            core.money(v) for v in ("200.06", "200.12", "38.02", "14.00", "52.02")]


@pytest.mark.parametrize("difference", ["date", "amount", "neither"])
def test_paid_klar_competing_payment_details(conn, cfg, difference):
    header, paid = KLAR_PAID.splitlines()
    other = paid.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", "2026-10-0001 Müller GmbH")
    if difference == "date":
        other = other.replace("2026-10-10", "2026-10-15")
    elif difference == "amount":
        other = other.replace(",100,", ",200,")
    tid = direct_receipt(conn, "2026-10-0001 Müller GmbH")
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, paid, other]), render=False)
    tx = core.get_transaction(conn, tid)
    if difference == "neither":
        assert len(result["errors"]) == 2 and not result["created"]
        assert tx["invoice_id"] is None
    else:
        assert not result["errors"] and len(result["created"]) == 2
        assert tx["invoice_id"] == core.get_invoice_by_number(conn, "2026-10-0001")["id"]


@pytest.mark.parametrize("conflict", ["customer", "date"])
def test_paid_klar_rejects_conflicting_lines(conn, cfg, conflict):
    header, paid = KLAR_PAID.splitlines()
    other = (paid.replace("Müller GmbH", "Beispiel AG") if conflict == "customer"
             else paid.replace("2026-10-10", "2026-10-15"))
    tid = direct_receipt(conn, "2026-10-0001 Müller GmbH")
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, paid, other]), render=False)
    assert result["errors"] and not result["created"]
    assert core.get_transaction(conn, tid)["invoice_id"] is None
    assert core.euer(conn, cfg, "2026-10-01", "2026-10-31")["betriebseinnahmen"] == 119


@pytest.mark.parametrize("difference", ["date", "amount", "status", "none"])
@pytest.mark.parametrize("reverse", [False, True])
def test_sumup_repeated_number_requires_consistent_payment(conn, cfg, sumup_csv, difference, reverse):
    header, paid, _ = sumup_csv.splitlines()
    other = paid
    if difference == "date":
        other = paid.replace("2026-10-10", "2026-10-15")
    elif difference == "amount":
        other = paid.replace("100,00;19,00;119,00", "200,00;38,00;238,00").replace("119.00", "238.00")
    elif difference == "status":
        other = paid.split("Vollständig bezahlt")[0] + "Unbezahlt;;Müller GmbH;1;;;DE;DE;Inland"
    rows = [other, paid] if reverse else [paid, other]
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    for attempt in range(2):
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
        if difference == "none":
            assert not result["errors"] and len(result["skipped"]) == 1 + attempt
            assert core.get_transaction(conn, tid)["invoice_id"] is not None
        else:
            assert len(result["errors"]) == 2 and not result["created"]
            assert core.get_invoice_by_number(conn, "TEST-001") is None
            assert core.get_transaction(conn, tid)["invoice_id"] is None
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["betriebseinnahmen"], report["umsatz_ust"]) == (119, 19)


@pytest.mark.parametrize("variation", ["amount", "issue", "truncated", "vat_id", "existing"])
@pytest.mark.parametrize("reverse", [False, True])
def test_rejected_klar_group_retains_valid_claims(conn, cfg, variation, reverse):
    header, paid = KLAR_PAID.splitlines()
    reference = "2026-10-0001 Müller GmbH"
    conflict = paid.replace("Müller GmbH", "Beispiel AG")
    competing = conflict.replace("2026-10-0001", reference)
    if variation == "amount":
        conflict = conflict.replace(",100,", ",bad,")
    elif variation == "issue":
        conflict = conflict.replace("2026-10-01", "")
    elif variation == "truncated":
        conflict = conflict.rsplit(",", 1)[0]
    else:
        paid = paid.replace("domestic", "eu")
        if variation == "existing":
            core.create_customer(conn, "Müller GmbH", "", "DE123456789")
        else:
            header += ",customer_vat_id"
            paid += ",DE123456789"
            conflict += ",DE987654321"
            competing += ",DE987654321"
    tid = direct_receipt(conn, reference)
    group = [paid, conflict] if reverse else [conflict, paid]
    for rows in (group, [paid], [paid]):
        upload = "\n".join([header, *rows, competing])
        result = core.import_invoices_csv(conn, cfg, upload, render=False)
        assert not result["created"] and result["errors"]
        assert core.get_transaction(conn, tid)["invoice_id"] is None
        assert core.euer(conn, cfg, "2026-10-01", "2026-10-31")["betriebseinnahmen"] == 119


@pytest.mark.parametrize("blank", ["date", "name", "both"])
@pytest.mark.parametrize("conflict_first", [False, True])
def test_rejected_klar_group_counts_continuation_items(conn, cfg, blank, conflict_first):
    header, paid = KLAR_PAID.splitlines()
    reference = "2026-10-0001 Müller GmbH"
    conflict = paid.replace("Müller GmbH", "Beispiel AG")
    competing = conflict.replace("2026-10-0001", reference)
    first = paid.replace(",100,", ",50,")
    second = first
    if blank in ("date", "both"):
        second = second.replace("2026-10-10", "")
    if blank in ("name", "both"):
        second = second.replace("Müller GmbH", "")
    group = [first, second]
    rejected = [conflict, *group] if conflict_first else [*group, conflict]
    tid = direct_receipt(conn, reference)
    for rows in (rejected, group, group):
        upload = "\n".join([header, *rows, competing])
        result = core.import_invoices_csv(conn, cfg, upload, render=False)
        assert not result["created"] and result["errors"]
        assert core.get_transaction(conn, tid)["invoice_id"] is None
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["betriebseinnahmen"], report["umsatz_ust"]) == (119, 19)


@pytest.mark.parametrize("bad_first", [False, True])
def test_bad_klar_item_cannot_hide_same_customer_claim(conn, cfg, bad_first):
    header, paid = KLAR_PAID.splitlines()
    reference = "2026-10-0001 Müller GmbH"
    bad = paid.replace(",100,", ",bad,")
    competing = paid.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", reference)
    tid = direct_receipt(conn, reference)
    rejected = [bad, paid] if bad_first else [paid, bad]
    for rows in (rejected, [paid], [paid]):
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows, competing]), render=False)
        assert not result["created"] and result["errors"]
        assert core.get_transaction(conn, tid)["invoice_id"] is None
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["betriebseinnahmen"], report["umsatz_ust"]) == (119, 19)


@pytest.mark.parametrize("order", list(permutations(range(3))))
def test_sumup_unpaid_row_cannot_bypass_paid_conflict(conn, cfg, sumup_csv, order):
    header, paid, _ = sumup_csv.splitlines()
    conflict = paid.replace("Müller GmbH", "Beispiel AG")
    unpaid = paid.split("Vollständig bezahlt")[0] + "Unbezahlt;;Beispiel AG;1;;;DE;DE;Inland"
    rows = [paid, conflict, unpaid]
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    upload = "\n".join([header, *(rows[i] for i in order)])
    result = core.import_invoices_csv(conn, cfg, upload, render=False)
    assert not result["created"] and len(result["errors"]) == 3
    assert core.get_transaction(conn, tid)["invoice_id"] is None
    corrected = core.import_invoices_csv(conn, cfg, "\n".join([header, paid]), render=False)
    assert corrected["created"] == ["TEST-001"]
    assert core.get_transaction(conn, tid)["invoice_id"] == core.get_invoice_by_number(conn, "TEST-001")["id"]


@pytest.mark.parametrize("number,issue", [("TEST-001", "1.10.2026"), ("2026-10-0001", "2026-10-01")])
@pytest.mark.parametrize("reverse", [False, True])
def test_missing_issue_date_preserves_payment_claim(conn, cfg, sumup_csv, number, issue, reverse):
    header, paid, *_ = (sumup_csv if number == "TEST-001" else KLAR_PAID).splitlines()
    reference = f"{number} Müller GmbH"
    competing = paid.replace("Müller GmbH", "Beispiel AG").replace(number, reference)
    tid = direct_receipt(conn, reference)
    for row in (paid.replace(issue, "", 1), paid, paid):
        rows = [competing, row] if reverse else [row, competing]
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
        assert not result["created"] and len(result["errors"]) == 2
        assert core.get_transaction(conn, tid)["invoice_id"] is None
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"]) == (100, 19, 119)


@pytest.mark.parametrize("column", ["customer_vat_id", "customer_address", "unit", "quantity"])
@pytest.mark.parametrize("reverse", [False, True])
def test_truncated_klar_metadata_preserves_payment_claim(conn, cfg, column, reverse):
    header, paid = KLAR_PAID.splitlines()
    header += "," + column
    reference = "2026-10-0001 Müller GmbH"
    competing = paid.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", reference) + ","
    tid = direct_receipt(conn, reference)
    for row in (paid, paid + ",", paid + ","):
        rows = [competing, row] if reverse else [row, competing]
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
        assert not result["created"] and len(result["errors"]) == 2
        assert core.get_transaction(conn, tid)["invoice_id"] is None
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"]) == (100, 19, 119)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("case", ["missing_name", "blank_date", "supplied_date", "both_split", "missing_item"])
def test_rejected_klar_group_keeps_claims_with_uncertain_owner(conn, cfg, case, reverse):
    header, paid = KLAR_PAID.splitlines()
    number = "2026-10-0001"
    reference = f"{number} Müller GmbH"
    other = paid.replace("Müller GmbH", "Beispiel AG")
    competing = other.replace(number, reference)
    original = [paid]
    if case == "missing_item":
        blocks = [[paid.replace("Beratung", "")], [competing]]
    elif case == "missing_name":
        blocks = [[paid], [competing.replace("Beispiel AG", "")]]
    else:
        half = other.replace(",100,", ",50,")
        continuation = f"{number},,,,Beratung,50,19," + ("2026-10-10" if case == "supplied_date" else "")
        original = [paid.replace(",100,", ",50,"), continuation] if case == "both_split" else [paid]
        blocks = [original, [half, continuation], [competing]]
    if reverse:
        blocks.reverse()
    tid = direct_receipt(conn, reference)
    corrected = [*original, competing]
    for rows in ([line for block in blocks for line in block], corrected, corrected):
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
        assert not result["created"] and result["errors"]
        assert core.get_transaction(conn, tid)["invoice_id"] is None
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"]) == (100, 19, 119)
        assert core.vat_data(conn, cfg, 2026, 4)["ust19"] == 19


@pytest.mark.parametrize("invalid", ["date", "price", "quantity", "rate", "no_price", "no_description", "other_date", "other_name"])
@pytest.mark.parametrize("reverse", [False, True])
def test_bad_continuation_does_not_reduce_klar_claim(conn, cfg, invalid, reverse):
    header, paid = KLAR_PAID.splitlines()
    header += ",quantity"
    paid += ",1"
    reference = "2026-10-0001 Müller GmbH"
    competing = paid.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", reference)
    half = paid.replace(",100,", ",50,")
    broken = half.split(",")
    column, value = {
        "date": (7, "2026-10-40"), "price": (5, "bad"), "quantity": (8, "bad"), "rate": (6, "bad"),
        "no_price": (5, ""), "no_description": (4, ""), "other_date": (7, "2026-10-11"),
        "other_name": (3, "Beispiel AG"),
    }[invalid]
    broken[column] = value
    tid = direct_receipt(conn, reference)
    for line in (",".join(broken), half, half):
        rows = [half, line, competing]
        if reverse:
            rows.reverse()
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
        assert not result["created"] and result["errors"]
        assert core.get_transaction(conn, tid)["invoice_id"] is None
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"]) == (100, 19, 119)


@pytest.mark.parametrize("amount", ["119.000", "119,00"])
@pytest.mark.parametrize("unpaid", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_malformed_sumup_payment_keeps_claim(conn, cfg, sumup_csv, amount, unpaid, reverse):
    header, paid, _ = sumup_csv.splitlines()
    reference = "TEST-001 Müller GmbH"
    broken = paid.replace("119.00 EUR", f"{amount} EUR")
    competing = paid.replace("Müller GmbH", "Beispiel AG").replace("TEST-001", reference)
    other = paid.split("Vollständig bezahlt")[0] + "Unbezahlt;;Müller GmbH;1;;;DE;DE;Inland" if unpaid else competing
    tid = direct_receipt(conn, reference)
    rows = [other, broken] if reverse else [broken, other]
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
    assert not result["created"] and result["errors"]
    assert core.get_transaction(conn, tid)["invoice_id"] is None
    corrected = [paid] if unpaid else [paid, competing]
    for _ in range(2):
        core.import_invoices_csv(conn, cfg, "\n".join([header, *corrected]), render=False)
        assert bool(core.get_transaction(conn, tid)["invoice_id"]) == unpaid
        report = core.euer(conn, cfg, "2026-10-01", "2026-10-31")
        assert (report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"]) == (100, 19, 119)


def test_paid_klar_keeps_explicit_zero_price_item(conn, cfg):
    header, paid = KLAR_PAID.splitlines()
    tid = direct_receipt(conn, "2026-10-0001 Müller GmbH")
    upload = "\n".join([header, paid, paid.replace(",100,", ",0,")])
    result = core.import_invoices_csv(conn, cfg, upload, render=False)
    assert not result["errors"]
    invoice_id = core.get_transaction(conn, tid)["invoice_id"]
    assert len(core.get_invoice_items(conn, invoice_id)) == 2


def payment_snapshot(conn, cfg, tid):
    lo, hi, _ = core.period_bounds(2026, "month", 10)
    report = core.euer(conn, cfg, lo, hi)
    tx = core.get_transaction(conn, tid)
    return (tx["invoice_id"], tx["category"], len(core.list_ledger(conn, lo, hi)),
            report["income_net"], report["umsatz_ust"], report["betriebseinnahmen"],
            core.vat_data(conn, cfg, 2026, 4)["ust19"])


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("damage", ["Unbezahlt", "", "Bezahlt", "missing_name", "bad_total",
                                    "truncated_date", "missing_klar_name", "extra_column", "short_unpaid",
                                    "shift_klar", "shift_sumup", "conflicting_gross", "conflicting_tax"])
def test_corrected_pair_matches_fresh_ambiguous_import(conn, cfg, sumup_csv, damage, reverse):
    klar = damage in ("truncated_date", "missing_klar_name", "extra_column", "shift_klar")
    number = "2026-10-0001" if klar else "TEST-001"
    header, row, *_ = (KLAR_PAID if klar else sumup_csv).splitlines()
    ref = f"{number} Müller GmbH"
    rival = row.replace("Müller GmbH", "Beispiel AG").replace(number, ref)
    damaged = {
        "shift_sumup": row.replace(';"Transfer', ';;"Transfer'),
        "shift_klar": row.replace(",2026-10-10", ",,2026-10-10"),
        "short_unpaid": row.split("Vollständig bezahlt")[0] + "Unbezahlt",
        "missing_name": row.replace("Müller GmbH", ""),
        "missing_klar_name": row.replace("Müller GmbH", ""),
        "conflicting_gross": row.replace("119,00", "238,00").replace("119.00 EUR", "238.00 EUR"),
        "conflicting_tax": row.replace("19,00;119,00", "138,00;238,00").replace("119.00 EUR", "238.00 EUR"),
        "bad_total": row.replace("119.00 EUR", "238.00 EUR").replace("1.10.2026", ""),
        "truncated_date": row.rsplit(",", 1)[0],
        "extra_column": row + ",extra",
    }.get(damage, row.replace("Vollständig bezahlt", damage))
    tid = direct_receipt(conn, ref)

    def upload(ledger, line):
        rows = [rival, line] if reverse else [line, rival]
        return core.import_invoices_csv(ledger, cfg, "\n".join([header, *rows]), render=False)

    import sqlite3
    with sqlite3.connect(":memory:") as fresh:
        fresh.row_factory = sqlite3.Row
        conn.backup(fresh)
        assert not upload(fresh, row)["created"]
        expected = payment_snapshot(fresh, cfg, tid)
    fresh.close()
    assert expected == (None, "einnahme_ust19", 1, 100, 19, 119, 19)
    outcomes = []
    for line in (damaged, damaged, row, row):
        result = upload(conn, line)
        outcomes.append((len(result["errors"]), result["created"], payment_snapshot(conn, cfg, tid)))
    assert outcomes == [(2, [], expected)] * 4


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("status", ["Bezahlt", "", "Unbezahlt"])
def test_invalid_sumup_repeat_cannot_authorize_payment(conn, cfg, sumup_csv, status, reverse):
    header, row, unpaid = sumup_csv.splitlines()
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    rows = [row, row.replace("Vollständig bezahlt", status)]
    if reverse:
        rows.reverse()
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows, unpaid]), render=False)
    assert result["created"] == ["TEST-002"] and len(result["errors"]) == 2
    assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)
    for _ in range(2):
        core.import_invoices_csv(conn, cfg, sumup_csv, render=False)
        invoice = core.get_invoice_by_number(conn, "TEST-001")
        assert payment_snapshot(conn, cfg, tid) == (invoice["id"], "einnahme_rechnung", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("damage", ["date", "amount", "klar_date"])
def test_partial_payment_evidence_keeps_known_distinctions(conn, cfg, sumup_csv, damage):
    klar = damage == "klar_date"
    number = "2026-10-0001" if klar else "TEST-001"
    header, row, *_ = (KLAR_PAID if klar else sumup_csv).splitlines()
    ref = f"{number} Müller GmbH"
    rival = row.replace("Müller GmbH", "Beispiel AG").replace(number, ref)
    if damage == "amount":
        rival = rival.replace("119.00 EUR", "bad EUR").replace("2026-10-10", "2026-10-11")
    else:
        rival = rival.replace("2026-10-10", "bad").replace(",100,", ",200,")
        rival = rival.replace("100,00;19,00;119,00", "200,00;38,00;238,00").replace("119.00", "238.00")
    tid = direct_receipt(conn, ref)
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, rival, row]), render=False)
    assert result["created"] == [number] and len(result["errors"]) == 1
    assert core.get_transaction(conn, tid)["invoice_id"] == core.get_invoice_by_number(conn, number)["id"]


@pytest.mark.parametrize("reverse", [False, True])
def test_paid_klar_continuation_can_precede_header(conn, cfg, reverse):
    header, row = KLAR_PAID.splitlines()
    rows = [row.replace(",100,", ",50,"), "2026-10-0001,,,,Beratung,50,19,"]
    if reverse:
        rows.reverse()
    tid = direct_receipt(conn, "2026-10-0001 Müller GmbH")
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, *rows]), render=False)
    assert not result["errors"]
    invoice = core.get_invoice_by_number(conn, "2026-10-0001")
    assert payment_snapshot(conn, cfg, tid) == (invoice["id"], "einnahme_rechnung", 1, 100, 19, 119, 19)


def test_full_reference_uses_uploaded_customer_spelling(conn, cfg, sumup_csv):
    core.create_customer(conn, "MÜLLER GMBH", "", None)
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    core.import_invoices_csv(conn, cfg, sumup_csv, render=False)
    invoice = core.get_invoice_by_number(conn, "TEST-001")
    assert payment_snapshot(conn, cfg, tid) == (invoice["id"], "einnahme_rechnung", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("order", list(permutations(range(3))))
def test_customer_tax_conflict_cannot_change_claim_after_collection(conn, cfg, order):
    header, row = KLAR_PAID.splitlines()
    header += ",customer_vat_id"
    ref = "2026-10-0001 Müller GmbH"
    rival = row.replace("Müller GmbH", "Beispiel AG")
    unpaid = rival.replace("2026-10-0001", "2026-10-0002").replace("2026-10-10", "").replace(",100,", ",50,")
    rows = [unpaid + ",DE123456789", row + ",DE123456789", rival.replace("2026-10-0001", ref) + ",AT123456789"]
    tid = direct_receipt(conn, ref)
    for _ in range(2):
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *(rows[i] for i in order)]), render=False)
        assert not result["created"] and len(result["errors"]) == 3
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("reverse", [False, True])
def test_paid_claims_reject_conflicting_new_customer_tax_bases(conn, cfg, reverse):
    header, row = KLAR_PAID.splitlines()
    ref = "2026-10-0001 Müller GmbH"
    rows = [row + ",ATU12345678", row.replace("2026-10-0001", ref) + ",DE123456789"]
    if reverse:
        rows.reverse()
    tid = direct_receipt(conn, ref)
    for _ in range(2):
        result = core.import_invoices_csv(conn, cfg, "\n".join([header + ",customer_vat_id", *rows]), render=False)
        assert not result["created"] and len(result["errors"]) == 2
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)


def test_rejected_invoice_cannot_set_customer_tax_basis_for_retry(conn, cfg):
    header, row = KLAR_PAID.splitlines()
    header += ",customer_vat_id"
    tid = direct_receipt(conn, "2026-10-0001 Müller GmbH")
    malformed = row.replace(",100,", ",bad,") + ",ATU12345678"
    assert core.import_invoices_csv(conn, cfg, header + "\n" + malformed, render=False)["errors"]
    assert not core.list_customers(conn)
    for _ in range(2):
        core.import_invoices_csv(conn, cfg, header + "\n" + row + ",DE123456789", render=False)
        invoice = core.get_invoice_by_number(conn, "2026-10-0001")
        assert payment_snapshot(conn, cfg, tid) == (invoice["id"], "einnahme_rechnung", 1, 100, 19, 119, 19)


def test_duplicate_payment_column_cannot_hide_claim(conn, cfg):
    header, row = KLAR_PAID.splitlines()
    ref = "2026-10-0001 Müller GmbH"
    rival = row.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", ref)
    tid = direct_receipt(conn, ref)
    text = "\n".join([header + ",paid_date", row + ",", rival + ",2026-10-10"])
    result = core.import_invoices_csv(conn, cfg, text, render=False)
    assert result["errors"] and not result["created"]
    assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_unpaid_group_cannot_set_conflicting_tax_basis_on_retry(conn, cfg, reverse, split):
    header, row = KLAR_PAID.splitlines()
    header += ",customer_vat_id"
    ref = "2026-10-0001 Müller GmbH"
    tid = direct_receipt(conn, ref)
    if split:
        unpaid = "2026-10-0002,2026-10-01,domestic,Beispiel AG,Lizenz,20,19,,DE123456789"
        lines = [row + ",DE123456789", f"{ref},bad,domestic,Beispiel AG,Beratung,50,19,2026-10-10,",
                 f"{ref},,,,Beratung,50,19,,AT123456789"]
    else:
        unpaid = "2026-10-0002,2026-10-01,domestic,Müller GmbH,Lizenz,20,19,,ATU12345678"
        lines = [row + ",DE123456789"]
    for attempt in range(3):
        rows = [unpaid, *lines]
        if reverse:
            rows.reverse()
        text = "\n".join([header, *rows])
        if attempt:
            text = text.replace(",bad,", ",2026-10-01,")
        result = core.import_invoices_csv(conn, cfg, text, render=False)
        assert not result["created"] and result["errors"]
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)

    if not split:
        corrected = text.replace("ATU12345678", "DE123456789")
        for _ in range(2):
            assert not core.import_invoices_csv(conn, cfg, corrected, render=False)["errors"]
            invoice = core.get_invoice_by_number(conn, "2026-10-0001")
            assert payment_snapshot(conn, cfg, tid) == (invoice["id"], "einnahme_rechnung", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("issue", ["bad", "2026-10-01"])
def test_conflicting_klar_tax_evidence_keeps_competing_claim(conn, cfg, reverse, issue):
    header, row = KLAR_PAID.splitlines()
    ref = "2026-10-0001 Müller GmbH"
    rival = row.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", ref) + ",DE987654321"
    tid = direct_receipt(conn, ref)
    damaged = row.replace("2026-10-01", issue) + ",ATU12345678"
    corrected = row + ",DE123456789"
    for line in (damaged, corrected, corrected):
        rows = [rival, line] if reverse else [line, rival]
        text = "\n".join([header + ",customer_vat_id", *rows])
        result = core.import_invoices_csv(conn, cfg, text, render=False)
        assert not result["created"] and len(result["errors"]) == 2
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)


def test_unpaid_klar_invoice_uses_customer_created_by_paid_invoice(conn, cfg):
    header = KLAR_PAID.splitlines()[0] + ",customer_vat_id"
    paid = "2026-10-0001,2026-10-01,eu,Example Ltd,Advice,100,0,2026-10-10,ATU12345678"
    unpaid = "2026-10-0002,2026-10-02,,Example Ltd,Advice,100,19,,"
    result = core.import_invoices_csv(conn, cfg, "\n".join([header, paid, unpaid]), render=False)
    assert result["created"] == ["2026-10-0001", "2026-10-0002"]
    invoice = core.get_invoice_by_number(conn, "2026-10-0002")
    assert (invoice["kind"], invoice["customer_vat_id"], invoice["gross"]) == ("eu", "ATU12345678", 100)
    cfg["tax"]["taxation"] = "soll"
    assert core.vat_data(conn, cfg, 2026, 4)["ust19"] == 0


@pytest.mark.parametrize("reverse", [False, True])
def test_bad_klar_kind_cannot_hide_a_domestic_claim(conn, cfg, reverse):
    header, row = KLAR_PAID.splitlines()
    ref = "2026-10-0001 Müller GmbH"
    rival = row.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", ref) + ",DE987654321"
    tid = direct_receipt(conn, ref)
    for kind in ("bad", "domestic", "domestic"):
        line = row.replace("domestic", kind) + ",ATU12345678"
        rows = [rival, line] if reverse else [line, rival]
        text = "\n".join([header + ",customer_vat_id", *rows])
        result = core.import_invoices_csv(conn, cfg, text, render=False)
        assert not result["created"] and len(result["errors"]) == 2
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("order", list(permutations(range(3))))
def test_conflicting_klar_headers_cannot_fill_in_a_missing_customer(conn, cfg, order):
    header, row = KLAR_PAID.splitlines()
    ref = "2026-10-0001 Müller GmbH"
    known = row.replace("Müller GmbH", "Beispiel AG")
    rival = known.replace("2026-10-0001", ref)
    damaged = [row.replace("Müller GmbH", ""), known.replace("2026-10-01", "2026-10-02"), rival]
    tid = direct_receipt(conn, ref)
    corrected = [row if i == 0 else rival for i in order if i != 1]
    for lines in ([damaged[i] for i in order], corrected, corrected):
        result = core.import_invoices_csv(conn, cfg, "\n".join([header, *lines]), render=False)
        assert not result["created"] and len(result["errors"]) == 2
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("reverse", [False, True])
def test_registered_customer_cannot_hide_uploaded_klar_tax_evidence(conn, cfg, reverse):
    header, row = KLAR_PAID.splitlines()
    ref = "2026-10-0001 Müller GmbH"
    core.create_customer(conn, "Müller GmbH", "", "ATU12345678")
    rival = row.replace("Müller GmbH", "Beispiel AG").replace("2026-10-0001", ref) + ",DE222222222"
    tid = direct_receipt(conn, ref)
    for kind in ("eu", "domestic", "domestic"):
        line = row.replace("domestic", kind) + ",DE123456789"
        rows = [rival, line] if reverse else [line, rival]
        text = "\n".join([header + ",customer_vat_id", *rows])
        result = core.import_invoices_csv(conn, cfg, text, render=False)
        assert not result["created"] and len(result["errors"]) == 2
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)


def test_registered_domestic_customer_cannot_authorize_foreign_klar_claim(conn, cfg):
    header, row = KLAR_PAID.splitlines()
    core.create_customer(conn, "Müller GmbH", "", "DE123456789")
    tid = direct_receipt(conn, "2026-10-0001 Müller GmbH")
    for vat_id in ("ATU12345678", "DE123456789", "DE123456789"):
        text = header + ",customer_vat_id\n" + row + "," + vat_id
        result = core.import_invoices_csv(conn, cfg, text, render=False)
        if vat_id.startswith("AT"):
            assert result["errors"] and not result["created"]
            assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)
        else:
            invoice = core.get_invoice_by_number(conn, "2026-10-0001")
            assert payment_snapshot(conn, cfg, tid) == (invoice["id"], "einnahme_rechnung", 1, 100, 19, 119, 19)


def test_foreign_sumup_vat_id_cannot_claim_domestic_receipt(conn, cfg, sumup_csv):
    tid = direct_receipt(conn, "TEST-001 Müller GmbH")
    damaged = sumup_csv.replace("GmbH;1;;;DE", "GmbH;1;ATU12345678;;DE")
    result = core.import_invoices_csv(conn, cfg, damaged, render=False)
    assert result["errors"] and result["created"] == ["TEST-002"]
    assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 1, 100, 19, 119, 19)
    for _ in range(2):
        core.import_invoices_csv(conn, cfg, sumup_csv, render=False)
        invoice = core.get_invoice_by_number(conn, "TEST-001")
        assert payment_snapshot(conn, cfg, tid) == (invoice["id"], "einnahme_rechnung", 1, 100, 19, 119, 19)


@pytest.mark.parametrize("source", ["klar", "sumup"])
def test_paid_import_rechecks_customer_after_concurrent_registration(conn, cfg, sumup_csv, monkeypatch, source):
    header, row = KLAR_PAID.splitlines()
    other_text = (header + ",customer_vat_id\n"
                  "2026-10-0002,2026-10-01,eu,Müller GmbH,Advice,100,0,2026-10-10,ATU12345678")
    if source == "klar":
        number = "2026-10-0001"
        text = header + ",customer_vat_id\n" + row + ",DE123456789"
    else:
        number = "TEST-001"
        text = "\n".join(sumup_csv.splitlines()[:2])
    tid = direct_receipt(conn, f"{number} Müller GmbH")
    create = core.create_invoice

    def interleave(*args, **kwargs):
        monkeypatch.setattr(core, "create_invoice", create)
        other = core.db()
        try:
            assert core.import_invoices_csv(other, cfg, other_text, render=False)["created"] == ["2026-10-0002"]
        finally:
            other.close()
        return create(*args, **kwargs)

    monkeypatch.setattr(core, "create_invoice", interleave)
    for _ in range(2):
        result = core.import_invoices_csv(conn, cfg, text, render=False)
        assert result["errors"] and not result["created"]
        assert core.get_invoice_by_number(conn, number) is None
        assert payment_snapshot(conn, cfg, tid) == (None, "einnahme_ust19", 2, 200, 19, 219, 19)

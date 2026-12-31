"""Wechselkurse (aus dem Cache, ohne Netz) und Rechnungs-CSV-Import."""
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

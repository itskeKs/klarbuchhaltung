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

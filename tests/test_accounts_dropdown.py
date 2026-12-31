"""Regressions-Schutz: die Konten im Kategorien-Tab müssen exakt denen in den
Dropdowns (Buchungssatz-Auswahl) entsprechen – sonst kann man ein Konto sehen,
aber nicht buchen (oder umgekehrt)."""
import json
import re
from contextlib import closing, contextmanager
from datetime import date

from flask import template_rendered
import pytest

import app as flask_app
import core


FUEL_ACCOUNT = "4530 - Laufende Kfz-Betriebskosten"
SHIPPED_SETUP_ACCOUNTS = [
    "4920 - Telefon", "4925 - Internet / Telekommunikation", "4930 - Bürobedarf",
    "4940 - Fachliteratur", "4945 - Fortbildungskosten / Weiterbildung",
    "4210 - Miete / Arbeitszimmer", "4250 - Büromiete",
    "4360 - Versicherungen (betrieblich)", "4380 - Beiträge & Gebühren",
    "4600 - Werbekosten", "4650 - Bewirtungskosten", "4670 - Reisekosten",
    "4950 - Rechts- & Beratungskosten", "4955 - Buchführungskosten",
    "4909 - Bankgebühren / Nebenkosten Geldverkehr",
    "4980 - Software / SaaS / sonstiger Betriebsbedarf",
    "0480 - Geringwertige Wirtschaftsgüter (GWG)",
    "1525 - Kautionen (geleistet)", "4980 - Sonstiges",
]
SHIPPED_EXAMPLE_ACCOUNTS = [
    "4920 - Telefon", "4930 - Bürobedarf", "4945 - Fortbildungskosten",
    "4909 - Bankgebühren / Nebenkosten Geldverkehr",
    "4980 - Software / SaaS / sonstiger Betriebsbedarf", "4980 - Sonstiges",
]


@contextmanager
def _captured_context(app_):
    rec = []

    def record(sender, template, context, **extra):
        rec.append((template.name, context))

    template_rendered.connect(record, app_, weak=False)
    try:
        yield rec
    finally:
        template_rendered.disconnect(record, app_)


def _nums(accounts) -> set:
    """Buchungszahlen (SKR-Kontonummern) aus 'NNNN - Bezeichnung'-Einträgen."""
    out = set()
    for a in accounts or []:
        m = re.match(r"\s*(\d{3,4})", a or "")
        if m:
            out.add(m.group(1))
    return out


def test_kategorien_konten_stimmen_mit_dropdown_ueberein(sandbox):
    """Union aus Standard- + Eigenen Konten (Kategorien-Tab) == Dropdown-Kontenliste."""
    core.add_custom_account("1800 - Privatentnahmen allgemein")
    with _captured_context(flask_app.app) as rec:
        r = flask_app.app.test_client().get("/categories")
        assert r.status_code == 200
    ctx = next(c for name, c in rec if name == "categories.html")

    kategorien = _nums(ctx["accounts"]) | _nums(ctx["custom"])   # was der Tab anzeigt
    dropdown = _nums(ctx["expense_accounts"])                    # was die Dropdowns anbieten
    fehlt_im_dropdown = kategorien - dropdown
    fehlt_in_kategorien = dropdown - kategorien
    assert kategorien == dropdown, (
        f"Kontenlisten weichen ab – nur im Kategorien-Tab: {sorted(fehlt_im_dropdown)}; "
        f"nur im Dropdown: {sorted(fehlt_in_kategorien)}")
    assert "1800" in dropdown, "neu angelegtes Konto muss im Dropdown erscheinen"


def test_neutrales_privatkonto_wird_nicht_als_aufwand_gezaehlt(sandbox):
    """1800 (Bestandskonto) darf den EÜR-Gewinn nicht als Betriebsausgabe mindern."""
    assert core.is_neutral_account("1800 - Privatentnahmen allgemein")


def test_shared_presets_exclude_cases_requiring_dedicated_accounting(sandbox):
    accounts = _nums(core.expense_accounts({}))
    excluded = {
        "0480", "1525", "4138", "4360", "4380", "4510", "4520", "4650", "4668", "4670", "4750", "4910", "4970",
    }
    assert accounts & excluded == set()


@pytest.mark.parametrize("number, label", [
    ("4210", "Gewerbemiete mit ausgewiesener deutscher USt."),
    ("4240", "Gas, Strom, Wasser (Steuersatz laut Rechnung)"),
    ("4640", "Abziehbare Repräsentationskosten"),
    ("4969", "Gewerbliche Abfallentsorgung (mit USt.)"),
    ("4985", "Sofort abziehbare Werkzeuge und Kleingeräte"),
])
def test_shared_presets_identify_supported_booking_cases(sandbox, number, label):
    accounts = [account for account in core.expense_accounts({}) if account.startswith(f"{number} - ")]
    assert accounts == [f"{number} - {label}"]


def test_employee_travel_preset_identifies_invoiced_services(sandbox):
    travel = [account for account in core.expense_accounts({}) if account.startswith("4660 - ")]
    assert travel == ["4660 - Reisekosten Arbeitnehmer (Inlandsreise, Rechnung mit deutscher USt.)"]


@pytest.mark.parametrize("shipped", [SHIPPED_SETUP_ACCOUNTS, SHIPPED_EXAMPLE_ACCOUNTS],
                         ids=["setup", "example"])
def test_expense_presets_shared_by_fresh_and_existing_profiles(sandbox, shipped):
    app = flask_app.app
    client = app.test_client()
    config_text = core.CONFIG_PATH.read_text(encoding="utf-8")
    cfg = core.load_config()
    older = core.create_profile("Existing company")["slug"]
    fresh = core.create_profile("Fresh company")["slug"]
    core.use_profile(older)
    old_config = config_text.split("[bookkeeping]", 1)[0] + (
        "[bookkeeping]\nexpense_accounts = " + json.dumps(shipped, ensure_ascii=False) + "\n")
    old_config_path = core.CONFIG_PATH
    old_config_path.write_text(old_config, encoding="utf-8")
    profile_account = "4998 - Nur im bestehenden Profil"
    core.add_custom_account(profile_account)
    with closing(core.db()) as ledger:
        prior_id = core.create_manual_transaction(ledger, date.today().isoformat(), "Earlier payment", -10)
        old_label = "4945 - Fortbildungskosten"
        core.create_expense_from_tx(ledger, prior_id, old_label, 0)
        prior_expense = dict(core.list_expenses(ledger)[0])
        prior_tx = dict(core.get_transaction(ledger, prior_id))
    core.use_profile(fresh)
    core.write_config(cfg["business"], cfg["bank"], cfg["invoice"], cfg["tax"])

    expected_catalog = None
    for slug in (older, fresh):
        assert client.post(f"/profile/{slug}/oeffnen").status_code == 302
        with _captured_context(app) as rendered:
            assert client.get("/categories").status_code == 200
            payments = client.get("/zahlungen")
            assert payments.status_code == 200
        categories, picker = (context for _, context in rendered)
        assert FUEL_ACCOUNT in categories["accounts"]
        assert FUEL_ACCOUNT in payments.get_data(as_text=True)
        assert picker["expense_accounts"] == categories["accounts"] + categories["custom"]
        assert categories["custom"] == ([profile_account] if slug == older else [])
        if slug == older:
            assert f'data-cat="{old_label}"' in payments.get_data(as_text=True)
        if expected_catalog is None:
            expected_catalog = categories["accounts"]
        assert categories["accounts"] == expected_catalog

    core.use_profile(older)
    with closing(core.db()) as ledger:
        assert dict(core.list_expenses(ledger)[0]) == prior_expense
        assert dict(core.get_transaction(ledger, prior_id)) == prior_tx
    assert old_config_path.read_text(encoding="utf-8") == old_config


def test_edited_expense_catalog_keeps_order_and_profile_accounts(sandbox):
    app = flask_app.app
    client = app.test_client()
    config_text = core.CONFIG_PATH.read_text(encoding="utf-8")
    override = list(reversed(SHIPPED_EXAMPLE_ACCOUNTS))
    core.CONFIG_PATH.write_text(config_text.split("[bookkeeping]", 1)[0] + (
        "[bookkeeping]\nexpense_accounts = " + json.dumps(override, ensure_ascii=False) + "\n"),
        encoding="utf-8")
    own_account = "4998 - Profilkonto"
    core.add_custom_account(override[0])
    core.add_custom_account(own_account)
    assert core.base_expense_accounts(core.load_config()) == override
    with _captured_context(app) as rendered:
        assert client.get("/categories").status_code == 200
        assert client.get("/zahlungen").status_code == 200
    categories, picker = (context for _, context in rendered)
    assert categories["accounts"] == override
    assert picker["expense_accounts"] == [*override, own_account]


@pytest.mark.parametrize("small_business", [False, True])
def test_expense_vat_suggestions_cover_catalog_and_custom_accounts(sandbox, small_business):
    cfg = {"tax": {"small_business": small_business}}
    custom = "4210 - Gewerbemiete ohne USt. (eigenes Konto)"
    core.add_custom_account(custom)
    accounts = core.expense_accounts(cfg)
    suggestions = core.expense_vat_suggestions(cfg, accounts)

    assert set(suggestions) == set(accounts)
    for account in accounts:
        if small_business or account == custom:
            expected = 0
        elif account == "4940 - Fachliteratur":
            expected = 7
        else:
            expected = 19
        assert suggestions[account] == expected

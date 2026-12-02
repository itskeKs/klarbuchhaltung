"""Keep the chosen ledger root and packaged source assets independent."""
from pathlib import Path

import pytest

import core


@pytest.fixture
def sauber(monkeypatch):
    monkeypatch.delenv("BB_HOME", raising=False)
    return monkeypatch


def test_aus_dem_quellbaum_bleibt_alles_im_repo(sauber):
    assert core._benutzer_ablage() == core.ROOT


def test_bb_home_schlaegt_alles(sauber, tmp_path):
    sauber.setenv("BB_HOME", str(tmp_path / "woanders"))
    assert core._benutzer_ablage() == tmp_path / "woanders"


def test_bb_home_versteht_tilde(sauber):
    sauber.setenv("BB_HOME", "~/meine-buchhaltung")
    assert core._benutzer_ablage() == Path.home() / "meine-buchhaltung"


def test_bb_home_leer_wird_ignoriert(sauber):
    sauber.setenv("BB_HOME", "   ")
    assert core._benutzer_ablage() == core.ROOT


def test_invoice_fonts_live_with_the_source():
    assert core.FONT_DIR == core.ROOT / "fonts"
    assert core.FONT_DIR.is_dir()


def test_profile_haengen_an_der_ablage_nicht_am_quellordner():
    assert core.PROFILES_DIR.parent == core.HOME


def test_frische_installation_legt_die_ablage_an(monkeypatch, tmp_path):
    """The selected data root can include directories that do not exist yet."""
    neu = tmp_path / "gibt" / "es" / "noch" / "nicht"
    monkeypatch.setattr(core, "HOME", neu)
    monkeypatch.setattr(core, "DATA_DIR", neu / "data")
    monkeypatch.setattr(core, "DB_PATH", neu / "data" / "bookkeeping.db")
    monkeypatch.setattr(core, "STATEMENT_DIR", neu / "data" / "statements")
    monkeypatch.setattr(core, "DOC_DIR", neu / "data" / "documents")
    monkeypatch.setattr(core, "SETTINGS_PATH", neu / "data" / "settings.json")

    conn = core.db()
    assert (neu / "data" / "bookkeeping.db").exists()
    assert (neu / "data" / "documents").is_dir()
    conn.close()

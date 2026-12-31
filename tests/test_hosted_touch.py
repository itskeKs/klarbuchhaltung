"""Exercise populated hosted screens with real Chrome touch input."""

import json
import subprocess
from threading import Thread
from time import monotonic, sleep
from urllib.request import urlopen

import pytest
from simple_websocket import Client
from werkzeug.serving import make_server

import core
from test_hosted import hosted_chrome


VIEWPORTS = [(360, 740), (390, 844), (844, 390)]
DAY = "2026-03-10"
YEAR = "2026"


def wait_for(probe, description):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        result = probe()
        if result:
            return result
        sleep(0.04)
    pytest.fail(f"Browser did not show {description}")


class TouchPage:
    def __init__(self, socket):
        self.socket = socket
        self.sequence = 0

    def send(self, method, **params):
        self.sequence += 1
        self.socket.send(json.dumps({"id": self.sequence, "method": method, "params": params}))
        while True:
            message = json.loads(self.socket.receive(timeout=5))
            if message.get("id") == self.sequence:
                assert "error" not in message, message
                return message["result"]

    def evaluate(self, expression):
        response = self.send("Runtime.evaluate", expression=expression, returnByValue=True)
        assert "exceptionDetails" not in response, response
        return response["result"].get("value")

    def configure(self, origin, width, height):
        self.origin, self.width = origin, width
        self.send("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=True)
        self.send("Emulation.setTouchEmulationEnabled", enabled=True)

    def open(self, path):
        url = json.dumps(self.origin + path)
        self.send("Page.navigate", url=self.origin + path)
        self.wait(f"document.readyState === 'complete' && document.fonts.status === 'loaded' && location.href === {url} && !!document.querySelector('main')")

    def wait(self, expression):
        return wait_for(lambda: self.evaluate(expression), expression)

    def tap(self, selector):
        expression = r"""(([selector, width]) => {
          const target = document.querySelector(selector);
          if (!target) return {error: 'missing'};
          const initial = target.getBoundingClientRect();
          if (initial.left < -1 || initial.right > width + 1)
            return {error: 'outside viewport', left: initial.left, right: initial.right};
          const center = box => ({x: (box.left + box.right) / 2, y: (box.top + box.bottom) / 2});
          let point = center(initial);
          if (!target.contains(document.elementFromPoint(point.x, point.y))) {
            target.scrollIntoView({block: 'center', inline: 'nearest'});
            point = center(target.getBoundingClientRect());
          }
          const hit = document.elementFromPoint(point.x, point.y);
          return target.contains(hit) ? point : {error: 'covered or clipped', hit: hit?.outerHTML.slice(0, 120)};
        })"""
        position = self.evaluate(expression + "(" + json.dumps([selector, self.width]) + ")")
        assert "error" not in position, (selector, self.width, position)
        self.send("Input.dispatchTouchEvent", type="touchStart", touchPoints=[position])
        self.send("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])

    def tap_pdf(self, selector, path):
        self.tap(selector)
        wait_for(lambda: path in self.pdf_responses, f"the PDF from {path}")
        assert self.evaluate("document.querySelector('#dv')?.hidden === false")
        self.tap("#dv-x")
        assert self.evaluate("document.querySelector('#dv')?.hidden === true")

    def fill(self, selector, value):
        self.tap(selector)
        assert self.evaluate("document.activeElement.matches(" + json.dumps(selector) + ")")
        self.evaluate("document.activeElement.select()")
        self.send("Input.insertText", text=value)

    def text(self, selector):
        return self.evaluate("document.querySelector(" + json.dumps(selector) + ")?.innerText")

    def fits(self, selector, boundary):
        failed = self.evaluate(r"""(([selector, boundary]) => {
          const outer = document.querySelector(boundary).getBoundingClientRect();
          return Array.from(document.querySelectorAll(selector)).filter(element => {
            const box = element.getBoundingClientRect();
            return box.width && (box.left < outer.left - 1 || box.right > outer.right + 1 ||
              element.scrollWidth > element.clientWidth + 1);
          }).map(element => element.innerText || element.outerHTML.slice(0, 120));
        })(""" + json.dumps([selector, boundary]) + ")")
        assert not failed, (selector, self.width, failed)


@pytest.fixture(scope="module")
def chrome_touch(tmp_path_factory):
    profile = tmp_path_factory.mktemp("touch-chrome")
    with subprocess.Popen([hosted_chrome(), "--headless", "--disable-gpu", "--disable-background-networking",
                           "--no-first-run", "--remote-debugging-port=0", f"--user-data-dir={profile}",
                           "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            active = profile / "DevToolsActivePort"
            def debugging_port():
                assert process.poll() is None, "Chrome stopped before opening its debugging port"
                ports = active.read_text().splitlines() if active.is_file() else []
                return ports[0] if ports else None

            port = wait_for(debugging_port, "Chrome port")
            with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
                targets = json.load(response)
            endpoint = next(target["webSocketDebuggerUrl"] for target in targets if target["type"] == "page")
            socket = Client.connect(endpoint)
            try:
                yield TouchPage(socket)
            finally:
                socket.close()
        finally:
            process.terminate()
            process.wait(timeout=10)


@pytest.fixture(params=VIEWPORTS, ids=["360", "390", "landscape"])
def phone(request, chrome_touch, sandbox, monkeypatch):
    from app import app

    monkeypatch.setitem(app.config, "KLAR_HOSTED", True)
    monkeypatch.setitem(app.jinja_env.globals, "hosted_username", "Alex")
    monkeypatch.setitem(app.jinja_env.globals, "hosted_csrf", "fixture")
    pdf_responses = set()

    def serve(environ, start_response):
        def observe(status, headers, exc_info=None):
            if status.startswith("200 ") and dict(headers).get("Content-Type") == "application/pdf":
                pdf_responses.add(environ["PATH_INFO"])
            return start_response(status, headers, exc_info)

        return app(environ, observe)

    with make_server("127.0.0.1", 0, serve, threaded=True) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            chrome_touch.configure(f"http://127.0.0.1:{server.server_port}", *request.param)
            chrome_touch.pdf_responses = pdf_responses
            yield chrome_touch
        finally:
            server.shutdown()
            thread.join()


def test_touch_invoice_item_and_submit(phone, conn):
    phone.open("/invoices/new")
    phone.tap('button[onclick="addItem()"]')
    phone.fits("#items input, #items button", "#items")
    phone.tap("#items .item:last-child button")
    assert phone.evaluate("document.querySelectorAll('#items .item').length") == 1
    phone.fill('[name="new_name"]', "Studio Beispiel")
    phone.fill('[name="item_desc"]', "Beratung")
    phone.fill('[name="item_price"]', "100")
    assert phone.text("#total") == "€100,00"
    phone.tap('main button[type="submit"]')
    phone.wait("document.querySelector('.kl-flash.ok')?.innerText.includes('erstellt')")
    assert core.list_invoices(conn)[0]["gross"] == 119


def test_touch_assign_payment_keeps_filter_without_navigation(phone, conn):
    debit = core.create_manual_transaction(conn, DAY, "Büromaterial", -23)
    receipt = core.create_manual_transaction(conn, DAY, "Beratung", 119)
    core.create_manual_transaction(conn, "2026-04-01", "April", 10)
    phone.open("/zahlungen?p=2026-Q1")
    phone.tap('[data-filter="uncat"]')
    phone.evaluate("document.querySelectorAll('.txcheck').forEach(box => box.click())")
    before = phone.evaluate("performance.timeOrigin")
    phone.evaluate(f"""document.querySelector('.skr-assign[data-tid="{debit}"]').click()""")
    phone.tap('#ef-tax [data-k="domestic"][data-v="19"]')
    phone.tap('#edit-form button[type="submit"]')
    phone.wait("document.querySelector('.kl-flash.ok')?.innerText.includes('Betriebsausgabe')")

    assert phone.evaluate("performance.timeOrigin") == before
    assert phone.evaluate("document.querySelector('.chip--active').innerText") == "Nicht zugeordnet"
    assert "1 offen" in phone.text(".kl-pagehead .sub")
    assert "Beratung" in phone.text("#tx-list")
    assert "Büromaterial" not in phone.text("#tx-list")
    assert phone.evaluate("[...document.querySelectorAll('.txcheck:checked')].map(box => box.value)") == [str(receipt)]
    phone.tap('[data-filter="all"]')
    assert "Büromaterial" in phone.text("#tx-list")
    assert "April" not in phone.text("#tx-list")
    assert "96,00 €" in phone.text(".grid-3")
    assert len(core.list_expenses(conn)) == 1


def test_touch_assign_last_payment_and_keep_search(phone, conn):
    tid = core.create_manual_transaction(conn, DAY, "Beratung", 119)
    phone.open(f"/zahlungen?p={YEAR}")
    phone.tap('[data-filter="uncat"]')
    phone.fill("#tx-search", "Beratung")
    phone.evaluate("document.querySelector('.txcheck').click()")
    phone.evaluate(f"""document.querySelector('.skr-assign[data-tid="{tid}"]').click()""")
    phone.tap('#edit-form button[type="submit"]')
    phone.wait("!!document.querySelector('.kl-flash.ok')")
    assert phone.evaluate("document.querySelector('#tx-search').value") == "Beratung"
    assert "Keine Buchungen für diesen Filter." == phone.text("#tx-empty")
    assert not phone.text("#tx-list")
    assert not phone.evaluate("document.querySelector('.txcheck').checked")
    assert phone.evaluate("getComputedStyle(document.querySelector('#bulkbar')).display") == "none"
    assert "offen" not in phone.text(".kl-pagehead .sub")
    phone.tap('[data-filter="all"]')
    assert "Beratung" in phone.text("#tx-list")


def test_touch_rejected_assignment_keeps_payment_open(phone, conn):
    tid = core.create_manual_transaction(conn, DAY, "Beratung", 119)
    core.close_period("2026-Q1")
    phone.open(f"/zahlungen?p={YEAR}")
    phone.tap('[data-filter="uncat"]')
    phone.tap(f'.skr-assign[data-tid="{tid}"]')
    phone.tap("#ef-direct-income .kls-trigger")
    phone.tap(".kls-panel:not([hidden]) .kls-opt:nth-child(2)")
    phone.tap('#edit-form button[type="submit"]')
    phone.wait("document.querySelector('#kd[open]')?.innerText.includes('festgeschrieben')")
    phone.tap("#kd-ja")
    assert phone.evaluate("!document.querySelector('#edit-modal').hidden")
    assert phone.evaluate("document.querySelector('.chip--active').innerText") == "Nicht zugeordnet"
    assert "Beratung" in phone.text("#tx-list")
    assert core.get_transaction(conn, tid)["category"] == "offen"


def test_touch_reassign_booked_income(phone, conn, customer, make_invoice, cfg):
    invoice = make_invoice(customer=customer, issue_date=DAY,
                           items=[{"description": "Beratung", "unit_price": "100", "vat_rate": 19}])
    tid = core.create_manual_transaction(conn, DAY, "Beratung März", 119)
    core.set_tx_category(conn, tid, "einnahme_ust19")
    phone.open(f"/zahlungen?p={YEAR}")
    phone.tap(f'.bank-payment button.skrbox[data-tid="{tid}"]')
    phone.tap("#ef-inv-wrap .bs-trigger")
    phone.tap(f'#ef-inv-panel [data-id="{invoice["id"]}"]')
    phone.tap('#edit-form button[type="submit"]')
    phone.wait("document.querySelector('.kl-flash.ok')?.innerText.includes('als bezahlt markiert')")

    assert core.get_invoice(conn, invoice["id"])["paid_date"] == DAY
    lo, hi, _ = core.period_bounds(2026, "quarter", 1)
    result = core.euer(conn, cfg, lo, hi)
    assert (result["income_net"], result["umsatz_ust"], result["betriebseinnahmen"]) == (100, 19, 119)


@pytest.mark.parametrize("folder", ["out", "in"])
def test_touch_populated_invoice_folders(phone, conn, make_invoice, sandbox, folder):
    party = "Beispielgesellschaft für Kommunikationsdienstleistungen"
    receipt = sandbox / "receipt.pdf"
    if folder == "out":
        invoice = make_invoice(customer=core.adhoc_customer(party), issue_date=DAY, render=True)
        row = ".inv-row"
        actions = f"{row} a[title='PDF'], {row} button"
    else:
        receipt.write_bytes(b"%PDF-1.4\n")
        expense = core.create_expense(conn, date_=DAY, vendor=party, description="Telefon",
                                      category="4920 - Telefon", gross="1190", vat_rate=19,
                                      paid_date=DAY, receipt_src=str(receipt))
        row = f".card div:has(> a[href='/expenses/{expense['id']}/receipt'])"
        actions = f"{row} a[title='Beleg']"
    phone.open(f"/invoices?dir={folder}&year={YEAR}")
    assert party in phone.text(row)
    assert "1.190,00" in phone.text(row)
    phone.fits(f"{row} > *, {actions}", row)
    if folder == "out":
        assert "Offen" in phone.text(row)
        phone.tap_pdf(".inv-row a[title='PDF']", f"/invoices/{invoice['id']}/pdf")
        phone.tap(".inv-row button")
        phone.wait("document.querySelector('#del-modal')?.hidden === false")
        phone.tap("#del-modal button[type='button']")
    else:
        phone.tap_pdf(actions, f"/expenses/{expense['id']}/receipt")


def test_touch_populated_recurring_schedule(phone):
    party = "Beispielgesellschaft für Kommunikationsdienstleistungen"
    core.add_recurring(party, "Beratung", "monatlich", "100", DAY)
    phone.open("/recurring")
    row = ".card > div:has(input[value='toggle'])"
    for expected in (party, "monatlich", "10.03.2026", "100"):
        assert expected in phone.text(row)
    phone.fits(f"{row} > *, {row} button", row)
    phone.tap(f"{row} form:first-child button")
    phone.wait("document.querySelector('.card button')?.innerText === 'Aktiv'")
    phone.tap(f"{row} form:first-child button")
    phone.wait("document.querySelector('.card button')?.innerText === 'Pause'")
    phone.tap(f"{row} form:last-child button")
    phone.tap("#kd-ja")
    phone.wait("document.querySelector('.card')?.innerText.includes('Noch keine Zeitpläne')")


def test_touch_fuel_vat_suggestions_and_filter(phone, conn, cfg):
    config = core.CONFIG_PATH.read_text(encoding="utf-8").split("[bookkeeping]", 1)[0]
    core.CONFIG_PATH.write_text(config, encoding="utf-8")
    first = core.create_manual_transaction(conn, DAY, "Fuel without VAT", -119)
    second = core.create_manual_transaction(conn, DAY, "Domestic fuel", -119)
    phone.open("/zahlungen?p=2026-Q1")
    phone.tap('[data-filter="uncat"]')

    def choose_account(number):
        phone.tap("#ef-skr-trigger")
        phone.fill("#ef-skr-q", number)
        phone.tap(f'#ef-skr-list [data-no="{number}"]')
        assert phone.text("#ef-skr-no") == number

    def assign(tid):
        phone.tap(f'.skr-assign[data-tid="{tid}"]')
        choose_account("4530")
        assert phone.text('#ef-tax [aria-pressed="true"]') == "19% VSt."

    def save():
        phone.tap('#edit-form button[type="submit"]')
        phone.wait("document.querySelector('#edit-modal').hidden")
        assert phone.text(".chip--active") == "Nicht zugeordnet"

    assign(first)
    phone.tap('#ef-tax [data-v="0"]')
    choose_account("4530")
    assert phone.text('#ef-tax [aria-pressed="true"]') == "ohne USt."
    save()
    assert "Fuel without VAT" not in phone.text("#tx-list")
    assert "Domestic fuel" in phone.text("#tx-list")
    assign(second)
    save()
    phone.tap('[data-filter="all"]')
    expense_id = core.get_transaction(conn, first)["expense_id"]
    phone.tap(f'.skrbox[data-kind="expense"][data-eid="{expense_id}"]')
    assert phone.text('#ef-tax [aria-pressed="true"]') == "ohne USt."
    choose_account("4940")
    assert phone.text('#ef-tax [aria-pressed="true"]') == "7% VSt."

    expenses = core.list_expenses(conn)
    assert sorted((e["net"], e["vat"]) for e in expenses) == [(100, 19), (119, 0)]
    lo, hi, _ = core.period_bounds(2026, "quarter", 1)
    assert core.euer(conn, cfg, lo, hi)["by_cat"] == [("4530 - Laufende Kfz-Betriebskosten", 219)]
    assert core.vat_data(conn, cfg, 2026, 1)["vorsteuer"] == 19


def test_touch_small_business_expense_suggestions(phone, conn):
    config = core.CONFIG_PATH.read_text(encoding="utf-8").replace("small_business = false", "small_business = true")
    core.CONFIG_PATH.write_text(config, encoding="utf-8")
    core.create_manual_transaction(conn, DAY, "Fuel", -119)
    core.add_document(conn, b"%PDF-1.4\n", "Receipt.pdf", amount=119, doc_date=DAY, status="to_review")
    phone.open(f"/zahlungen?p={YEAR}")
    phone.tap(".skr-assign")
    assert phone.text('#ef-tax [aria-pressed="true"]') == "ohne USt."
    phone.tap('#ef-tax [data-k="domestic"][data-v="19"]')
    assert phone.text('#ef-tax [aria-pressed="true"]') == "19% VSt."
    phone.open("/files")
    phone.tap(".doc-row button")
    assert phone.text("#dm-single .kls:has([name=vat_rate]) .kls-label") == "ohne USt./VSt."
    phone.tap("#dm-split-btn")
    assert phone.text(".dm-split-row:last-child .kls:has(.sl-vat) .kls-label") == "ohne USt./VSt."


def test_touch_same_vendor_receipts_keep_explicit_zero(phone, conn, cfg):
    for name in ("first.pdf", "second.pdf"):
        core.add_document(conn, b"%PDF-1.4\n", name, vendor="Fixture",
                          amount=119, doc_date=DAY, status="to_review")
    phone.open("/files")
    phone.tap(".doc-row button")
    rate = "#dm-single .kls:has([name=vat_rate])"
    phone.tap(f"{rate} .kls-trigger")
    phone.tap(".kls-panel:not([hidden]) .kls-opt:nth-child(4)")
    phone.tap("#dm-book")
    phone.wait("document.querySelector('.doc-row').dataset.status === 'matched'")
    assert phone.text(f"{rate} .kls-label") == "ohne USt./VSt."
    assert phone.evaluate("document.querySelector('#dm-single [name=category]').value") == "4920 - Telefon"
    phone.tap("#dm-book")
    phone.wait("document.querySelectorAll('.doc-row[data-status=matched]').length === 2")
    assert [e["vat_rate"] for e in core.list_expenses(conn)] == [0, 0]
    assert core.vat_data(conn, cfg, 2026, 1)["vorsteuer"] == 0


def test_touch_split_imported_debit(phone, conn):
    imported = core.import_bank_csv(conn, (
        "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
        f"CARD_PAYMENT,Current,{DAY},{DAY},Büromaterial,-119,0,EUR,COMPLETED,500\n"
    ))
    assert imported["imported"] == 1
    tid = core.list_transactions(conn)[0]["id"]
    phone.open(f"/zahlungen?p={YEAR}")
    phone.tap(".bank-payment .txn__meta")
    phone.tap(f'.tx-detail button[onclick="openSplit(this)"][data-tid="{tid}"]')
    phone.fits(".split-row > *", "#split-rows")
    phone.tap(".split-row:last-child button")
    phone.tap("#split-form button[onclick='addSplitRow()']")
    phone.fill(".split-row:first-child input", "100")
    phone.fill(".split-row:last-child input", "19")
    assert "119,00" in phone.text("#split-sum")
    for row, option, rate in [("first-child", 2, "19%"), ("last-child", 4, "0%")]:
        selector = f".split-row:{row} .kls:has([name=split_vat])"
        assert phone.text(f"{selector} .kls-label") == "19%"
        phone.tap(f"{selector} .kls-trigger")
        phone.tap(f".kls-panel:not([hidden]) .kls-opt:nth-child({option})")
        assert phone.text(f"{selector} .kls-label") == rate
    phone.tap(".split-row:first-child .kls:has([name=split_category]) .kls-trigger")
    phone.tap(".kls-panel:not([hidden]) .kls-opt:nth-child(2)")
    first_rate = ".split-row:first-child .kls:has([name=split_vat])"
    assert phone.text(f"{first_rate} .kls-label") == "19%"
    phone.tap(f"{first_rate} .kls-trigger")
    phone.tap(".kls-panel:not([hidden]) .kls-opt:nth-child(2)")
    phone.tap("#split-form button[type='submit']")
    phone.wait("document.querySelector('.kl-flash.ok')?.innerText.includes('in 2 Positionen gesplittet')")
    assert sorted((item["gross"], item["vat_rate"]) for item in core.list_expenses(conn)) == [(19, 0), (100, 19)]


def test_touch_receipt_account_change_preserves_manual_rate_only_on_same_account(phone, conn):
    did = core.add_document(conn, b"%PDF-1.4\n", "Büromaterial.pdf", vendor="Fixture",
                            amount=119, doc_date=DAY, status="to_review")
    phone.open("/files")
    phone.tap(f".doc-row[data-id='{did}'] button")
    rate = "#dm-single .kls:has([name=vat_rate])"
    account = "#dm-single .kls:has([name=category])"
    panel = ".kls-panel:not([hidden])"
    assert phone.text(f"{rate} .kls-label") == "19% VSt."
    phone.tap(f"{rate} .kls-trigger")
    phone.tap(f"{panel} .kls-opt:nth-child(4)")
    phone.tap(f"{account} .kls-trigger")
    phone.tap(f"{panel} .kls-opt:nth-child(2)")
    assert phone.text(f"{rate} .kls-label") == "ohne USt./VSt."
    phone.tap(f"{account} .kls-trigger")
    phone.tap(f"{panel} .kls-opt:nth-child(3)")
    assert phone.text(f"{rate} .kls-label") == "19% VSt."
    phone.tap(f"{rate} .kls-trigger")
    phone.tap(f"{panel} .kls-opt:nth-child(4)")
    phone.tap('#dm-book')
    phone.wait("document.querySelector('.doc-row')?.dataset.status === 'matched'")
    expense, = core.list_expenses(conn)
    assert (expense["category"], expense["vat_rate"], expense["vat"]) == ("4930 - Bürobedarf", 0, 0)


def test_touch_split_unbooked_receipt(phone, conn):
    did = core.add_document(conn, b"%PDF-1.4\n", "Büromaterial.pdf", vendor="Fixture",
                            amount=119, doc_date=DAY, status="to_review")
    phone.open("/files")
    phone.tap(f".doc-row[data-id='{did}'] button")
    phone.tap("#dm-split-btn")
    phone.fits(".dm-split-row > *", "#dm-split")
    tax_labels = ".dm-split-row .kls:has(.sl-vat) .kls-label"
    assert phone.text(".dm-split-row:last-child .kls:has(.sl-vat) .kls-label") == "19% VSt."
    phone.fits(tax_labels, "#dm-split")
    phone.tap(".dm-split-row:last-child button")
    phone.tap("#dm-addline")
    phone.fill(".dm-split-row:first-child .sl-amt", "100")
    phone.fill(".dm-split-row:last-child .sl-amt", "19")
    vat_options = ".kls-panel:not([hidden])"
    for row, option in [("first-child", 4), ("last-child", 3)]:
        phone.tap(f".dm-split-row:{row} .kls:has(.sl-vat) .kls-trigger")
        phone.fits(vat_options, ".kl-shell")
        phone.tap(f"{vat_options} .kls-opt:nth-child({option})")
    phone.tap(".dm-split-row:last-child .kls:has(.sl-cat) .kls-trigger")
    phone.tap(f"{vat_options} .kls-opt:nth-child(3)")
    last_rate = ".dm-split-row:last-child .kls:has(.sl-vat)"
    assert phone.text(f"{last_rate} .kls-label") == "19% VSt."
    phone.tap(f"{last_rate} .kls-trigger")
    phone.tap(f"{vat_options} .kls-opt:nth-child(3)")
    assert phone.evaluate("document.querySelector('.dm-split-row:last-child .sl-vat').value") == "7"
    phone.fits(tax_labels, "#dm-split")
    assert "Summe €119,00 / Brutto €119,00" in phone.text("#dm-split-sum")
    phone.tap("#dm-book")
    phone.wait("document.querySelector('.doc-row')?.dataset.status === 'matched'")
    assert sorted((item["gross"], item["vat_rate"]) for item in core.list_expenses(conn)) == [(19, 7), (100, 0)]


@pytest.mark.parametrize("report", ["eur", "ustva"])
def test_touch_populated_report(phone, conn, report):
    tid = core.create_manual_transaction(conn, DAY, "Beratung März", 119)
    core.set_tx_category(conn, tid, "einnahme_ust19")
    phone.open("/reports?p=2026-Q1")
    phone.tap(f"main [onclick=\"openReport('{report}')\"]")
    phone.tap("#rm-form button")
    phone.wait("Boolean(document.querySelector('#rm-body') && !document.querySelector('#rm-body').hidden)")
    if report == "ustva":
        row = '.rep-body[data-r="ustva"] div:has(> span:nth-child(5)):has(> span:nth-child(2).num)'
        assert phone.text(f"{row} > span:nth-child(4)").strip() == ""
        for expected in ("Steuerpflichtige Umsätze 19 %", "81", "100,00 €", "19,00 €"):
            assert expected in phone.text(row)
        phone.fits(f"{row} > span", "#rep-modal .modal__body")
    phone.tap('#rep-modal .modal__head button')
    assert phone.evaluate("document.querySelector('#rep-modal').hidden")


def test_touch_payment_actions(phone, conn):
    tid = core.create_manual_transaction(conn, DAY, "Bankgebühr", -3)
    phone.open(f"/zahlungen?p={YEAR}")
    phone.fits(".kl-pagehead .row > *", ".kl-main")
    phone.tap(".kl-pagehead button[onclick=\"openModal('add-modal')\"]")
    phone.tap("#add-modal .modal__head button")
    phone.tap(f'.txcheck[value="{tid}"]')
    phone.fits("#bulkbar, #bulkbar > *:not(select)", ".kl-shell")
    phone.tap("#bulkbar button")
    phone.wait("!!document.querySelector('.kl-flash.ok')")
    assert core.get_transaction(conn, tid)["category"] == "privatentnahme"


def test_touch_settings_tabs(phone):
    phone.open("/settings?tab=appearance")
    phone.fits(".settab", ".kl-main")
    phone.tap(".settab[data-tab='profile']")
    assert phone.evaluate("!document.querySelector('[data-pane=profile]').hidden")


def test_touch_navigation_keeps_content_in_place(phone):
    phone.open("/")
    if phone.width > 700:
        phone.tap("#klar-navigation .kl-user")
        phone.wait("getComputedStyle(document.querySelector('.kl-menu')).opacity === '1'")
        phone.tap("#klar-navigation a[href='/settings']")
        phone.wait("document.querySelector('.settab[data-tab=profile]') !== null")
        return
    position = "[scrollY, document.querySelector('h1').getBoundingClientRect().top]"
    for scroll in (0, 120):
        phone.evaluate(f"window.scrollTo(0, {scroll})")
        before = phone.evaluate(position)
        assert before[0] == scroll
        phone.tap(".hosted-menu")
        assert phone.evaluate("!!document.querySelector('#klar-navigation').getClientRects().length")
        assert phone.evaluate(position) == before
        phone.tap(".hosted-menu")
        assert phone.evaluate("!document.querySelector('#klar-navigation').getClientRects().length")
        assert phone.evaluate(position) == before

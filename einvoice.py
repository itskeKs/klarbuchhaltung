"""Read the supported subset of UBL and CII outgoing invoices without file or network access."""

import io
import re
from datetime import date, datetime
from decimal import Decimal
from xml.etree.ElementTree import ParseError

from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException

UBL = "urn:oasis:names:specification:ubl:schema:xsd:"
CII = "urn:un:unece:uncefact:data:standard:"
NS = {
    "a": UBL + "CommonAggregateComponents-2",
    "b": UBL + "CommonBasicComponents-2",
    "x": CII + "CrossIndustryInvoice:100",
    "r": CII + "ReusableAggregateBusinessInformationEntity:100",
    "u": CII + "UnqualifiedDataType:100",
}
EN16931 = "urn:cen.eu:en16931:2017"
XRECHNUNG = re.compile(re.escape(EN16931 + "#compliant#urn:xeinkauf.de:kosit:xrechnung_") + r"[0-9]+\.[0-9]+")
ZUGFERD = {EN16931, "urn:factur-x.eu:1p0:basic", EN16931 + "#conformant#urn:factur-x.eu:1p0:extended",
           EN16931 + "#compliant#urn:factur-x.eu:1p0:basic", "urn:zugferd.de:2p0:en16931"}
INVALID = "Rechnungsdaten fehlen oder sind nicht eindeutig."
SCOPE = "Nur Inlandsrechnungen (DE) in EUR mit 19 % USt. ohne Zu- oder Abschläge werden unterstützt."


def one(node, path, optional=False):
    matches = node.findall(path, NS)
    if not matches and optional:
        return None
    if len(matches) != 1:
        raise ValueError(INVALID)
    return matches[0]


def text(node, path, optional=False):
    field = one(node, path, optional)
    if field is None:
        return ""
    if len(field) or not (field.text or "").strip():
        raise ValueError(INVALID)
    return field.text.strip()


def amount(node, path):
    value = text(node, path)
    if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,8})?", value):
        raise ValueError("Mengen und Beträge müssen positive Dezimalzahlen oder null sein.")
    return Decimal(value)


def require(condition):
    if not condition:
        raise ValueError(SCOPE)


def party(node, cii=False):
    if cii:
        name = text(node, "r:Name")
        address = one(node, "r:PostalTradeAddress")
        require(text(address, "r:CountryID") == "DE")
        fields = ["r:LineOne", "r:LineTwo", "r:LineThree", "r:PostcodeCode", "r:CityName"]
        vat = text(node, "r:SpecifiedTaxRegistration/r:ID[@schemeID='VA']", True)
    else:
        name = text(node, "a:PartyLegalEntity/b:RegistrationName", True) or text(node, "a:PartyName/b:Name")
        address = one(node, "a:PostalAddress")
        require(text(address, "a:Country/b:IdentificationCode") == "DE")
        fields = ["b:StreetName", "b:AdditionalStreetName", "a:AddressLine/b:Line", "b:PostalZone", "b:CityName"]
        vat = next((text(t, "b:CompanyID") for t in node.findall("a:PartyTaxScheme", NS)
                    if text(t, "a:TaxScheme/b:ID") == "VAT"), "")
    require(not vat or vat.startswith("DE"))
    parts = [text(address, key, True) for key in fields]
    if not cii:
        parts[0] = " ".join(filter(None, (parts[0], text(address, "b:BuildingNumber", True))))
    lines = [*parts[:-2], " ".join(parts[-2:]).strip(), "Deutschland"]
    return dict(name=name, address="\n".join(filter(None, lines)), vat_id=vat)


def item(product, price, quantity, tax, line_net, cii=False):
    if cii:
        name, desc = "r:Name", "r:Description"
        price_key, base = "r:ChargeAmount", "r:BasisQuantity"
    else:
        name, desc = "b:Name", "b:Description"
        price_key, base = "b:PriceAmount", "b:BaseQuantity"
    if one(price, base, True) is not None:
        require(amount(price, base) == 1)
    check_tax(tax, cii)
    label = text(product, name)
    detail = text(product, desc, True)
    unit = quantity.get("unitCode")
    if not unit:
        raise ValueError(INVALID)
    return dict(description=label + (" – " + detail if detail and detail != label else ""),
                quantity=amount(quantity, "."), unit=unit, unit_price=amount(price, price_key),
                vat_rate=19, line_net=line_net)


def check_tax(tax, cii):
    if cii:
        require(text(tax, "r:TypeCode") == "VAT" and text(tax, "r:CategoryCode") == "S"
                and amount(tax, "r:RateApplicablePercent") == 19)
    else:
        require(text(tax, "b:ID") == "S" and amount(tax, "b:Percent") == 19
                and text(tax, "a:TaxScheme/b:ID", True) in ("", "VAT"))


def ubl_date(node, path, optional=False):
    value = text(node, path, optional)
    if not value:
        return None
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError("Ungültiges Rechnungsdatum.") from None


def service_period(header, lines, delivery, cii=False):
    def period(node):
        node = one(node, "r:BillingSpecifiedPeriod" if cii else "a:InvoicePeriod", True)
        if node is None:
            return None
        if cii:
            dates = cii_date(node, "r:StartDateTime", True), cii_date(node, "r:EndDateTime", True)
        else:
            dates = ubl_date(node, "b:StartDate", True), ubl_date(node, "b:EndDate", True)
        if not dates[0]:
            raise ValueError("Für den Leistungszeitraum fehlt das Anfangsdatum.")
        return dates

    common = period(header)
    periods = {period(line) or common for line in lines}
    if common:
        periods.add(common)
    if len(periods) > 1:
        raise ValueError("Alle Positionen müssen denselben Leistungszeitraum wie die Rechnung haben.")
    start, end = common or next(iter(periods), None) or (None, None)
    if start and delivery and delivery not in (start, end):
        raise ValueError("Ein separates Lieferdatum neben dem Leistungszeitraum wird nicht unterstützt.")
    return start or delivery, end


def read_ubl(root):
    require(text(root, "b:InvoiceTypeCode") == "380" and text(root, "b:DocumentCurrencyCode") == "EUR")
    if not XRECHNUNG.fullmatch(text(root, "b:CustomizationID")):
        raise ValueError("Bitte eine XRechnung im UBL-Format wählen.")
    require(not root.findall(".//a:AllowanceCharge", NS))
    if root.findall(".//a:PrepaidPayment", NS):
        raise ValueError("Nur vollständig offene Rechnungen ohne Vorauszahlungen werden unterstützt.")
    tax = one(root, "a:TaxTotal")
    sub = one(tax, "a:TaxSubtotal")
    check_tax(one(sub, "a:TaxCategory"), False)
    totals = one(root, "a:LegalMonetaryTotal")
    for key in ("PrepaidAmount", "PayableRoundingAmount", "AllowanceTotalAmount", "ChargeTotalAmount"):
        if one(totals, "b:" + key, True) is not None:
            require(amount(totals, "b:" + key) == 0)
    lines = root.findall("a:InvoiceLine", NS)
    delivery = ubl_date(root, "a:Delivery/b:ActualDeliveryDate", True)
    start, end = service_period(root, lines, delivery)
    items = []
    for line in lines:
        entry = item(one(line, "a:Item"), one(line, "a:Price"), one(line, "b:InvoicedQuantity"),
                     one(line, "a:Item/a:ClassifiedTaxCategory"), amount(line, "b:LineExtensionAmount"))
        line_tax = one(line, "a:TaxTotal", True)
        if line_tax is not None:
            entry["total_vat"] = amount(line_tax, "b:TaxAmount")
            breakdown = one(line_tax, "a:TaxSubtotal", True)
            if breakdown is not None:
                check_tax(one(breakdown, "a:TaxCategory"), False)
                entry["basis"] = amount(breakdown, "b:TaxableAmount")
                entry["calculated_vat"] = amount(breakdown, "b:TaxAmount")
        items.append(entry)
    return dict(number=text(root, "b:ID"), issue_date=ubl_date(root, "b:IssueDate"),
                due_date=ubl_date(root, "b:DueDate"),
                service_from=start,
                service_to=end,
                issuer=party(one(root, "a:AccountingSupplierParty/a:Party")),
                customer=party(one(root, "a:AccountingCustomerParty/a:Party")), items=items,
                nets=[amount(totals, "b:LineExtensionAmount"), amount(totals, "b:TaxExclusiveAmount"),
                      amount(sub, "b:TaxableAmount")],
                taxes=[amount(tax, "b:TaxAmount"), amount(sub, "b:TaxAmount")],
                grosses=[amount(totals, "b:TaxInclusiveAmount"), amount(totals, "b:PayableAmount")])


def cii_date(node, path, optional=False):
    container = one(node, path, optional)
    if container is None:
        return None
    field = one(container, "u:DateTimeString")
    try:
        if len(container) != 1 or len(field) or field.get("format") != "102" or not re.fullmatch("[0-9]{8}", field.text or ""):
            raise ValueError
        return datetime.strptime(field.text, "%Y%m%d").date().isoformat()
    except ValueError:
        raise ValueError("Ungültiges Rechnungsdatum.") from None


def check_cii_balance(summary):
    for key in ("TotalPrepaidAmount", "RoundingAmount", "AllowanceTotalAmount", "ChargeTotalAmount"):
        if one(summary, "r:" + key, True) is not None and amount(summary, "r:" + key) != 0:
            raise ValueError("Nur vollständig offene Rechnungen ohne Vorauszahlungen oder Anpassungen werden unterstützt.")


def read_cii(root):
    doc = one(root, "x:ExchangedDocument")
    trade = one(root, "x:SupplyChainTradeTransaction")
    parties = one(trade, "r:ApplicableHeaderTradeAgreement")
    settlement = one(trade, "r:ApplicableHeaderTradeSettlement")
    require(text(doc, "r:TypeCode") == "380" and text(settlement, "r:InvoiceCurrencyCode") == "EUR")
    require(not trade.findall(".//r:SpecifiedTradeAllowanceCharge", NS)
            and not trade.findall(".//r:AppliedTradeAllowanceCharge", NS))
    tax = one(settlement, "r:ApplicableTradeTax")
    check_tax(tax, True)
    totals = one(settlement, "r:SpecifiedTradeSettlementHeaderMonetarySummation")
    check_cii_balance(totals)
    items = []
    details = []
    for line in trade.findall("r:IncludedSupplyChainTradeLineItem", NS):
        detail = one(line, "r:SpecifiedLineTradeSettlement")
        details.append(detail)
        tax_line = one(detail, "r:ApplicableTradeTax")
        summary = one(detail, "r:SpecifiedTradeSettlementLineMonetarySummation")
        if one(summary, "r:TaxBasisTotalAmount", True) is not None:
            if amount(summary, "r:TaxBasisTotalAmount") != amount(summary, "r:LineTotalAmount"):
                raise ValueError("Die Steuerbasis stimmt nicht mit dem Positionsbetrag überein.")
        check_cii_balance(summary)
        if one(summary, "r:DuePayableAmount", True) is not None:
            raise ValueError("Offene Beträge je Position werden nicht unterstützt.")
        entry = item(one(line, "r:SpecifiedTradeProduct"),
                     one(line, "r:SpecifiedLineTradeAgreement/r:NetPriceProductTradePrice"),
                     one(line, "r:SpecifiedLineTradeDelivery/r:BilledQuantity"),
                     tax_line, amount(summary, "r:LineTotalAmount"), True)
        gross_price = one(line, "r:SpecifiedLineTradeAgreement/r:GrossPriceProductTradePrice", True)
        if gross_price is not None:
            require(amount(gross_price, "r:ChargeAmount") == entry["unit_price"])
            if one(gross_price, "r:BasisQuantity", True) is not None:
                require(amount(gross_price, "r:BasisQuantity") == 1)
        for node, tag, key in ((tax_line, "r:BasisAmount", "basis"),
                               (tax_line, "r:CalculatedAmount", "calculated_vat"),
                               (summary, "r:TaxTotalAmount", "total_vat"),
                               (summary, "r:GrandTotalAmount", "gross")):
            if one(node, tag, True) is not None:
                entry[key] = amount(node, tag)
        items.append(entry)
    delivery = cii_date(trade, "r:ApplicableHeaderTradeDelivery/r:ActualDeliverySupplyChainEvent/r:OccurrenceDateTime", True)
    start, end = service_period(settlement, details, delivery, cii=True)
    return dict(number=text(doc, "r:ID"), issue_date=cii_date(doc, "r:IssueDateTime"),
                due_date=cii_date(settlement, "r:SpecifiedTradePaymentTerms/r:DueDateDateTime"),
                service_from=start,
                service_to=end,
                issuer=party(one(parties, "r:SellerTradeParty"), True),
                customer=party(one(parties, "r:BuyerTradeParty"), True), items=items,
                nets=[amount(totals, "r:LineTotalAmount"), amount(totals, "r:TaxBasisTotalAmount"),
                      amount(tax, "r:BasisAmount")],
                taxes=[amount(totals, "r:TaxTotalAmount"), amount(tax, "r:CalculatedAmount")],
                grosses=[amount(totals, "r:GrandTotalAmount"), amount(totals, "r:DuePayableAmount")])


def parse(raw):
    pdf = raw.startswith(b"%PDF-")
    if pdf:
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(raw))
            attachments = [entry.content for entry in reader.attachment_list
                           if entry.name.lower() in ("factur-x.xml", "zugferd-invoice.xml", "zugferd.xml", "xrechnung.xml")]
        except Exception as exc:
            raise ValueError("Die PDF-Datei ist nicht lesbar.") from exc
        if len(attachments) != 1:
            raise ValueError("Bitte ein ZUGFeRD-PDF mit genau einer eingebetteten Rechnungs-XML wählen.")
        raw = attachments[0]
    try:
        root = fromstring(raw, forbid_dtd=True)
    except (ParseError, DefusedXmlException, LookupError, ValueError):
        raise ValueError("Ungültige oder unsichere XML-Datei.") from None
    require(all(node.get("currencyID", "EUR") == "EUR" for node in root.iter()))
    if root.tag == "{" + NS["x"] + "}CrossIndustryInvoice":
        profile = text(root, "x:ExchangedDocumentContext/r:GuidelineSpecifiedDocumentContextParameter/r:ID")
        if not XRECHNUNG.fullmatch(profile) and not (pdf and profile in ZUGFERD):
            raise ValueError("Unbekanntes Rechnungsprofil. Bitte XRechnung oder ZUGFeRD wählen.")
        return read_cii(root)
    if not pdf and root.tag == "{" + UBL + "Invoice-2}Invoice":
        return read_ubl(root)
    raise ValueError("Bitte XRechnung (UBL oder CII) oder ZUGFeRD wählen.")

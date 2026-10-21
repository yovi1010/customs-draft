"""BG415A (MISV 5.07) XML writer: a ``Declaration`` as unsigned draft XML, in schema order.

Ported from the old ``misv/bg415a/xml_writer.py`` with the fixes in docs/porting.md: the
declarant is never dropped silently (a missing EORI is an export gap before writing), the
export country, importer and exporter are written, and texts are cut to the schema's
lengths. The XML carries no duty values (ARCHITECTURE.md §11). Values per item are the
statistical value and the customs valuation (method plus additions in the national currency).

An incomplete declaration is written too. A missing value's element is left out, never
written empty or with a placeholder: an empty element would read as a value and fail with a
format error, while a left-out one gives MISV and the XSD a plain "element missing". A
comment at the top lists what is missing, so the file says it is incomplete.
"""

from decimal import Decimal
from zoneinfo import ZoneInfo

from lxml import etree

from docuai.core.ids import stable_sha256
from docuai.export.declaration import Declaration, DocumentRef, ExportGap, Item

DRAFT_COMMENT = (
    "BG415A unsigned draft prepared by DocuAI for review; not submitted to MISV; not a filing."
)
MESSAGE_TYPE = "BG415A"


def write_bg415a(declaration: Declaration, gaps: tuple[ExportGap, ...] = ()) -> bytes:
    root = etree.Element("BG415A")
    _message(root, declaration)
    _dechea(root, declaration)
    _cusdec(root, declaration)
    root.addprevious(etree.Comment(DRAFT_COMMENT))
    if gaps:
        root.addprevious(etree.Comment(_incomplete(gaps)))
    return etree.tostring(
        etree.ElementTree(root), encoding="UTF-8", xml_declaration=True, pretty_print=True
    )


def message_reference(d: Declaration) -> str:
    """IntConRef and MessageId: stable for the same LRN and preparation time."""
    return stable_sha256([d.lrn or "", d.prepared_at.isoformat()])[:14].upper()


def prepared_local(d: Declaration) -> str:
    local = d.prepared_at.astimezone(ZoneInfo("Europe/Sofia")).replace(tzinfo=None)
    return local.isoformat(timespec="seconds")


def amount_text(value: Decimal | None) -> str | None:
    """Money keeps its two decimals (n..16.2)."""
    return None if value is None else f"{value:.2f}"


def number_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value.normalize(), "f")
    return "0" if text == "-0" else text


def clip(value: str | None, limit: int | None = None) -> str | None:
    """The text as written: trimmed, cut to the schema's length; None when empty."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    return text[:limit] if limit else text


def _message(root: etree._Element, d: Declaration) -> None:
    profile = d.profile
    reference = message_reference(d)
    _text(root, "Sender", profile.sender, 35)
    _text(root, "SenderCode", profile.sender_code, 35)
    _text(root, "Recipient", profile.recipient, 35)
    _text(root, "RecipientCode", profile.recipient_code, 35)
    _text(root, "preparationDateAndTime", prepared_local(d))
    _text(root, "IntConRef", reference)
    _text(root, "TestIndicator", profile.test_indicator)
    _text(root, "MessageId", reference)
    _text(root, "MessageType", MESSAGE_TYPE)


def _dechea(root: etree._Element, d: Declaration) -> None:
    element = etree.SubElement(root, "DECHEA")
    _text(element, "DeclarationCode", d.profile.declaration_code)
    _text(element, "Lrn", d.lrn, 22)
    _text(element, "DeclarationType", d.declaration_type)
    _text(element, "AddDeclarationType", d.additional_type)
    _amount(element, "TotalAmountInvoiced", d.total_invoiced)
    _text(element, "InvoiceCurrency", d.currency)
    _number(element, "TotalGrossMassKg", d.total_gross_kg)
    _text(element, "TotalNumberOfItems", str(len(d.items)))
    _text(element, "TotalPackages", None if d.total_packages is None else str(d.total_packages))


def _cusdec(root: etree._Element, d: Declaration) -> None:
    declarant = etree.SubElement(root, "DECLARANT")
    _text(declarant, "TIN", d.declarant_eori)
    if d.exporter_name:
        exporter = etree.SubElement(root, "EXPORTER")
        _text(exporter, "Name", d.exporter_name, 70)
    shipment = etree.SubElement(root, "GOODSSHIPMENT")
    if d.transport_documents:
        consignment = etree.SubElement(shipment, "CONSIGNMENT")
        for document in d.transport_documents:
            _transport_document(consignment, document)
    if d.country_of_dispatch:
        export_country = etree.SubElement(shipment, "EXPORTCOUNTRY")
        _text(export_country, "CountryOfDispatch", d.country_of_dispatch)
    for item in d.items:
        _item(shipment, item)
    importer = etree.SubElement(shipment, "IMPORTER")
    _text(importer, "Name", d.importer_name, 70)
    _text(importer, "TIN", d.importer_eori)
    if d.incoterm:
        terms = etree.SubElement(shipment, "DeliveryTerms")
        _text(terms, "incotermCode", d.incoterm)
        _text(terms, "location", d.incoterm_place, 35)
    for document in d.supporting_documents:
        supporting = etree.SubElement(shipment, "SupportingDocument")
        _text(supporting, "referenceNumber", document.reference, 70)
        _text(supporting, "type", document.code)
    office = etree.SubElement(root, "LODGINGOFFICE")
    _text(office, "CustOfficeCode", d.profile.lodging_office)


def _item(shipment: etree._Element, item: Item) -> None:
    element = etree.SubElement(shipment, "GOODITEM")
    _text(element, "GoodsItemNo", str(item.number))
    _amount(element, "StatisticalValue", item.statistical_value)
    commodity = etree.SubElement(element, "Commodity")
    _text(commodity, "descriptionOfGoods", item.description, 512)
    code = etree.SubElement(commodity, "CommodityCode")
    _text(code, "harmonizedSystemSubheadingCode", item.hs6)
    _text(code, "combinedNomenclatureCode", item.cn2)
    _text(code, "taricCode", item.taric2)
    measure = etree.SubElement(commodity, "GOODSMEASURE")
    _number(measure, "GrossMassKg", item.gross_kg)
    _number(measure, "NetMassKg", item.net_kg)
    _number(measure, "SupplementaryUnits", item.supplementary_units)
    if item.valuation_method:
        valuation = etree.SubElement(element, "CUSTOMSVALUATION")
        _text(valuation, "ValuationMethod", item.valuation_method)
        for adjustment in item.additions:
            entry = etree.SubElement(valuation, "AdditionsAndDeductions")
            _text(entry, "code", adjustment.code)
            _amount(entry, "amount", adjustment.amount)
    requested, previous, additional = item.procedure
    procedure = etree.SubElement(element, "Procedure")
    _text(procedure, "requestedProcedure", requested)
    _text(procedure, "previousProcedure", previous)
    for code_value in additional:
        _text(etree.SubElement(procedure, "AdditionalProcedure"), "additionalProcedure", code_value)
    if item.origin:
        _text(etree.SubElement(element, "ORIGIN"), "CountryOfOrigin", item.origin)
    packaging = etree.SubElement(element, "PACKAGING")
    _text(packaging, "NumberOfPackages", None if item.packages is None else str(item.packages))
    _text(packaging, "TypeOfPackages", item.package_kind)


def _incomplete(gaps: tuple[ExportGap, ...]) -> str:
    """One line per gap: the element and where to fix it. "--" may not appear in a comment."""
    lines = (f"  {g.element} {g.reason}: {g.target}".replace("--", "- -") for g in gaps)
    header = f" INCOMPLETE: {len(gaps)} value(s) to fill before MISV accepts this file:"
    return "\n".join((header, *lines, ""))


def _transport_document(parent: etree._Element, document: DocumentRef) -> None:
    element = etree.SubElement(parent, "TransportDocument")
    _text(element, "type", document.code)
    _text(element, "referenceNumber", document.reference, 70)


def _amount(parent: etree._Element, tag: str, value: Decimal | None) -> None:
    _text(parent, tag, amount_text(value))


def _number(parent: etree._Element, tag: str, value: Decimal | None) -> None:
    _text(parent, tag, number_text(value))


def _text(parent: etree._Element, tag: str, value: str | None, limit: int | None = None) -> None:
    text = clip(value, limit)
    if text is not None:
        etree.SubElement(parent, tag).text = text

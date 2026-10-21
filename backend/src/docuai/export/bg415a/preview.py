"""The BG415A XML as rows to review (DESIGN.md §6 Review XML): each value as it will be
written, where it comes from, and whether it is missing.

Built from the same ``Declaration`` and gaps the writer uses, with the writer's own
formatting, so the preview and the file never disagree. A goods item groups lines (step 7);
its section lists each line with its own draft values and paths, so an edit always goes to
one line, never to a combined value. A row's status comes from the export gaps: the gap
names the draft path or export input to fix and the element it fills.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from docuai.draft.model import DeclarationItem, DraftField, DraftState, GoodsLine
from docuai.export.bg415a.writer import (
    MESSAGE_TYPE,
    amount_text,
    clip,
    message_reference,
    number_text,
    prepared_local,
)
from docuai.export.declaration import Declaration, DocumentRef, ExportGap, Item


class Source(StrEnum):
    DRAFT = "draft"  # a draft field: path header.<name> or lines[<key>].<name>
    COMPANY = "company"  # a company MISV setting: path export.<name>
    LRN = "lrn"  # the LRN of this export: path export.lrn
    TEMPLATE = "template"  # the declaration template (profile.yaml) or the message format
    CALCULATED = "calculated"  # combined from other values: a goods item's lines, a count
    GENERATED = "generated"  # made when the file is written: time, message reference
    DOCUMENT = "document"  # a packet document's number (transport, supporting documents)


class RowStatus(StrEnum):
    OK = "ok"
    MISSING = "missing"
    FORMAT = "format"


class RowKind(StrEnum):
    """How the frontend formats the value (format.ts)."""

    TEXT = "text"
    CODE = "code"
    COMMODITY = "commodity"
    MONEY = "money"
    MASS = "mass"
    QUANTITY = "quantity"
    COUNT = "count"
    COUNTRY = "country"
    CURRENCY = "currency"
    DATETIME = "datetime"


class SectionKind(StrEnum):
    MESSAGE = "message"
    HEADER = "header"
    PARTIES = "parties"
    SHIPMENT = "shipment"
    ITEM = "item"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PreviewRow(_Model):
    element: str  # the BG415A element path, e.g. DECHEA/InvoiceCurrency
    label: str  # i18n key suffix
    value: str | None  # as written; None when the element is left out
    kind: RowKind
    source: Source
    path: str | None = None  # draft path or export.<name>; None when not editable
    document_id: str | None = None  # Source.DOCUMENT: the document it was read from
    unit: str | None = None  # the currency of a money value
    note: str | None = None  # a code written next to the value (document type, addition)
    status: RowStatus = RowStatus.OK


class PreviewLine(_Model):
    line_key: str
    number: int  # the line's position in the draft, as the goods table numbers it
    rows: tuple[PreviewRow, ...]


class PreviewSection(_Model):
    kind: SectionKind
    item_number: int | None = None
    rows: tuple[PreviewRow, ...]
    lines: tuple[PreviewLine, ...] = ()


class XmlPreview(_Model):
    sections: tuple[PreviewSection, ...]


# A line field, the item element it feeds, its kind, and the gap element that flags it.
LINE_ROWS: tuple[tuple[str, str, RowKind, str | None], ...] = (
    ("description", "GOODITEM/Commodity/descriptionOfGoods", RowKind.TEXT, "descriptionOfGoods"),
    ("commodity_code", "GOODITEM/Commodity/CommodityCode", RowKind.COMMODITY, "CommodityCode"),
    ("gross_mass_kg", "GOODITEM/Commodity/GOODSMEASURE/GrossMassKg", RowKind.MASS, "GrossMassKg"),
    ("net_mass_kg", "GOODITEM/Commodity/GOODSMEASURE/NetMassKg", RowKind.MASS, None),
    (
        "supplementary_units",
        "GOODITEM/Commodity/GOODSMEASURE/SupplementaryUnits",
        RowKind.QUANTITY,
        "SupplementaryUnits",
    ),
    ("amount", "GOODITEM/StatisticalValue", RowKind.MONEY, "StatisticalValue"),
    ("origin", "GOODITEM/ORIGIN/CountryOfOrigin", RowKind.COUNTRY, None),
    ("packages_count", "GOODITEM/PACKAGING/NumberOfPackages", RowKind.COUNT, None),
)


class _Rows:
    """Builds rows and looks up each one's status in the gaps."""

    def __init__(self, gaps: tuple[ExportGap, ...]) -> None:
        self.gaps = gaps

    def status(self, element: str | None, targets: Iterable[str]) -> RowStatus:
        wanted = set(targets)
        found = {g.reason for g in self.gaps if g.element == element and g.target in wanted}
        if RowStatus.FORMAT in found:
            return RowStatus.FORMAT
        return RowStatus.MISSING if RowStatus.MISSING in found else RowStatus.OK

    def company(self, element: str, name: str, value: str | None, limit: int = 35) -> PreviewRow:
        path = f"export.{name}"
        return PreviewRow(
            element=element, label=name, value=clip(value, limit), kind=RowKind.CODE,
            source=Source.COMPANY, path=path, status=self.status(name, [path]),
        )  # fmt: skip

    def draft(
        self, element: str, name: str, value: str | None, kind: RowKind, gap: str | None = None,
        unit: str | None = None,
    ) -> PreviewRow:  # fmt: skip
        path = f"header.{name}"
        return PreviewRow(
            element=element, label=name, value=value, kind=kind, source=Source.DRAFT, path=path,
            unit=unit, status=self.status(gap, [path]),
        )  # fmt: skip


def fixed(element: str, label: str, value: str | None, source: Source) -> PreviewRow:
    """A read-only row: template, generated or calculated."""
    kind = RowKind.DATETIME if label == "prepared_at" else RowKind.CODE
    return PreviewRow(element=element, label=label, value=value, kind=kind, source=source)


def build_preview(
    state: DraftState, declaration: Declaration, gaps: tuple[ExportGap, ...]
) -> XmlPreview:
    rows = _Rows(gaps)
    items = {item.number: item for item in state.draft.items}
    numbers = {line.line_key: n for n, line in enumerate(state.draft.lines, 1)}
    lines = {line.line_key: line for line in state.draft.lines}
    national = state.draft.valuation.currency if state.draft.valuation is not None else None
    sections = (
        _message(rows, declaration),
        _header(rows, state, declaration),
        _parties(rows, state, declaration),
        _shipment(rows, declaration),
        *(
            _item(rows, item, items[item.number], lines, numbers, declaration.currency, national)
            for item in declaration.items
            if item.number in items
        ),
    )
    return XmlPreview(sections=sections)


def _message(rows: _Rows, d: Declaration) -> PreviewSection:
    profile, reference = d.profile, message_reference(d)
    return PreviewSection(
        kind=SectionKind.MESSAGE,
        rows=(
            rows.company("Sender", "sender", profile.sender),
            rows.company("SenderCode", "sender_code", profile.sender_code),
            rows.company("Recipient", "recipient", profile.recipient),
            rows.company("RecipientCode", "recipient_code", profile.recipient_code),
            fixed("preparationDateAndTime", "prepared_at", prepared_local(d), Source.GENERATED),
            fixed("IntConRef", "message_reference", reference, Source.GENERATED),
            fixed("TestIndicator", "test_indicator", profile.test_indicator, Source.TEMPLATE),
            fixed("MessageId", "message_id", reference, Source.GENERATED),
            fixed("MessageType", "message_type", MESSAGE_TYPE, Source.TEMPLATE),
        ),
    )


def _header(rows: _Rows, state: DraftState, d: Declaration) -> PreviewSection:
    header = state.draft.header
    lrn_status = rows.status("Lrn", ["export.lrn"])
    return PreviewSection(
        kind=SectionKind.HEADER,
        rows=(
            fixed("DECHEA/DeclarationCode", "declaration_code", d.profile.declaration_code,
                  Source.TEMPLATE),
            PreviewRow(element="DECHEA/Lrn", label="lrn", value=clip(d.lrn, 22),
                       kind=RowKind.CODE, source=Source.LRN, path="export.lrn",
                       status=lrn_status),
            _template_or_draft(rows, header, "DECHEA/DeclarationType", "declaration_type",
                               d.declaration_type),
            _template_or_draft(rows, header, "DECHEA/AddDeclarationType",
                               "additional_declaration_type", d.additional_type),
            rows.draft("DECHEA/TotalAmountInvoiced", "invoice_total",
                       amount_text(d.total_invoiced), RowKind.MONEY, unit=d.currency),
            rows.draft("DECHEA/InvoiceCurrency", "invoice_currency", d.currency,
                       RowKind.CURRENCY, "InvoiceCurrency"),
            rows.draft("DECHEA/TotalGrossMassKg", "gross_mass_kg", number_text(d.total_gross_kg),
                       RowKind.MASS, "TotalGrossMassKg"),
            fixed("DECHEA/TotalNumberOfItems", "items_count", str(len(d.items)),
                  Source.CALCULATED),
            rows.draft("DECHEA/TotalPackages", "packages_count",
                       None if d.total_packages is None else str(d.total_packages),
                       RowKind.COUNT),
        ),
    )  # fmt: skip


def _template_or_draft(
    rows: _Rows, header: Mapping[str, DraftField], element: str, name: str, value: str
) -> PreviewRow:
    """The draft's value when it has one; otherwise the template's default."""
    if _value(header.get(name)) is not None:
        return rows.draft(element, name, value, RowKind.CODE)
    return fixed(element, name, value, Source.TEMPLATE)


def _parties(rows: _Rows, state: DraftState, d: Declaration) -> PreviewSection:
    from_draft = _value(state.draft.header.get("declarant_eori")) is not None
    declarant = (
        rows.draft("DECLARANT/TIN", "declarant_eori", d.declarant_eori, RowKind.CODE,
                   "DECLARANT/TIN")
        if from_draft or d.declarant_eori is None
        else PreviewRow(element="DECLARANT/TIN", label="declarant_eori", value=d.declarant_eori,
                        kind=RowKind.CODE, source=Source.COMPANY, path="export.declarant_eori",
                        status=rows.status("DECLARANT/TIN", ["header.declarant_eori"]))
    )  # fmt: skip
    return PreviewSection(
        kind=SectionKind.PARTIES,
        rows=(
            declarant,
            rows.draft("EXPORTER/Name", "exporter_name", clip(d.exporter_name, 70), RowKind.TEXT),
            rows.draft("GOODSSHIPMENT/IMPORTER/Name", "importer_name",
                       clip(d.importer_name, 70), RowKind.TEXT),
            rows.draft("GOODSSHIPMENT/IMPORTER/TIN", "importer_eori", d.importer_eori,
                       RowKind.CODE, "IMPORTER/TIN"),
            rows.company("LODGINGOFFICE/CustOfficeCode", "lodging_office",
                         d.profile.lodging_office),
        ),
    )  # fmt: skip


def _shipment(rows: _Rows, d: Declaration) -> PreviewSection:
    documents = (
        *(_document(ref, "CONSIGNMENT/TransportDocument", "transport_document")
          for ref in d.transport_documents),
        *(_document(ref, "SupportingDocument", "supporting_document")
          for ref in d.supporting_documents),
    )  # fmt: skip
    no_items = rows.status("GOODITEM", ["packet"])
    return PreviewSection(
        kind=SectionKind.SHIPMENT,
        rows=(
            rows.draft("GOODSSHIPMENT/EXPORTCOUNTRY/CountryOfDispatch", "country_of_dispatch",
                       d.country_of_dispatch, RowKind.COUNTRY),
            rows.draft("GOODSSHIPMENT/DeliveryTerms/incotermCode", "incoterm", d.incoterm,
                       RowKind.CODE),
            rows.draft("GOODSSHIPMENT/DeliveryTerms/location", "incoterm_place",
                       clip(d.incoterm_place, 35) if d.incoterm else None, RowKind.TEXT),
            *documents,
            *(
                (PreviewRow(element="GOODITEM", label="goods_items", value=None,
                            kind=RowKind.COUNT, source=Source.CALCULATED, status=no_items),)
                if no_items != RowStatus.OK else ()
            ),
        ),
    )  # fmt: skip


def _document(ref: DocumentRef, element: str, label: str) -> PreviewRow:
    return PreviewRow(
        element=f"GOODSSHIPMENT/{element}/referenceNumber", label=label,
        value=clip(ref.reference, 70), kind=RowKind.CODE, source=Source.DOCUMENT,
        document_id=ref.document_id, note=ref.code,
    )  # fmt: skip


def _item(
    rows: _Rows,
    item: Item,
    grouped: DeclarationItem,
    lines: dict[str, GoodsLine],
    numbers: dict[str, int],
    currency: str | None,
    national: str | None,
) -> PreviewSection:
    """The goods item's combined values (read-only), then each of its lines."""
    paths = {name: [f"lines[{key}].{name}" for key in grouped.line_keys]
             for name, *_ in LINE_ROWS}  # fmt: skip

    def combined(name: str, gap: str, extra: tuple[str, ...] = ()) -> RowStatus:
        return rows.status(gap, [*paths[name], *extra])

    calculated = Source.CALCULATED
    code = item.hs6 + item.cn2 + item.taric2
    measure = "GOODITEM/Commodity/GOODSMEASURE"
    item_rows = (
        fixed("GOODITEM/GoodsItemNo", "item_number", str(item.number), calculated),
        PreviewRow(element="GOODITEM/StatisticalValue", label="statistical_value",
                   value=amount_text(item.statistical_value), kind=RowKind.MONEY,
                   source=calculated, unit=national,
                   status=combined("amount", "StatisticalValue", ("header.invoice_currency",))),
        PreviewRow(element="GOODITEM/Commodity/descriptionOfGoods", label="description",
                   value=clip(item.description, 512), kind=RowKind.TEXT, source=calculated,
                   status=combined("description", "descriptionOfGoods")),
        PreviewRow(element="GOODITEM/Commodity/CommodityCode", label="commodity_code",
                   value=code or None, kind=RowKind.COMMODITY, source=calculated,
                   status=combined("commodity_code", "CommodityCode")),
        PreviewRow(element=f"{measure}/GrossMassKg", label="gross_mass_kg",
                   value=number_text(item.gross_kg), kind=RowKind.MASS, source=calculated,
                   status=combined("gross_mass_kg", "GrossMassKg")),
        PreviewRow(element=f"{measure}/NetMassKg", label="net_mass_kg",
                   value=number_text(item.net_kg), kind=RowKind.MASS, source=calculated),
        PreviewRow(element=f"{measure}/SupplementaryUnits", label="supplementary_units",
                   value=number_text(item.supplementary_units), kind=RowKind.QUANTITY,
                   source=calculated,
                   status=combined("supplementary_units", "SupplementaryUnits")),
        fixed("GOODITEM/CUSTOMSVALUATION/ValuationMethod", "valuation_method",
              item.valuation_method, calculated),
        *(PreviewRow(element="GOODITEM/CUSTOMSVALUATION/AdditionsAndDeductions/amount",
                     label="addition", value=amount_text(a.amount), kind=RowKind.MONEY,
                     source=calculated, unit=national, note=a.code)
          for a in item.additions),
        *_procedure(item),
        PreviewRow(element="GOODITEM/ORIGIN/CountryOfOrigin", label="origin",
                   value=item.origin, kind=RowKind.COUNTRY, source=calculated),
        PreviewRow(element="GOODITEM/PACKAGING/NumberOfPackages", label="packages_count",
                   value=None if item.packages is None else str(item.packages),
                   kind=RowKind.COUNT, source=calculated),
        rows.draft("GOODITEM/PACKAGING/TypeOfPackages", "packages_kind", item.package_kind,
                   RowKind.CODE, "TypeOfPackages"),
    )  # fmt: skip
    return PreviewSection(
        kind=SectionKind.ITEM,
        item_number=item.number,
        rows=item_rows,
        lines=tuple(
            _line(rows, lines[key], numbers[key], currency)
            for key in grouped.line_keys
            if key in lines
        ),
    )


def _procedure(item: Item) -> tuple[PreviewRow, ...]:
    requested, previous, additional = item.procedure
    at = "GOODITEM/Procedure"
    return (
        fixed(f"{at}/requestedProcedure", "requested_procedure", requested, Source.TEMPLATE),
        fixed(f"{at}/previousProcedure", "previous_procedure", previous, Source.TEMPLATE),
        *(
            fixed(f"{at}/AdditionalProcedure/additionalProcedure", "additional_procedure", code,
                  Source.TEMPLATE)
            for code in additional
        ),
    )  # fmt: skip


def _line(rows: _Rows, line: GoodsLine, number: int, currency: str | None) -> PreviewLine:
    """One goods line: its own draft values and paths, each editable on its own."""
    out: list[PreviewRow] = []
    for name, element, kind, gap in LINE_ROWS:
        path = f"lines[{line.line_key}].{name}"
        value = _value(line.fields.get(name))
        if kind == RowKind.COMMODITY and value is not None:
            value = "".join(ch for ch in value if ch.isdigit()) or None
        out.append(
            PreviewRow(
                element=element,
                label=name,
                value=value,
                kind=kind,
                source=Source.DRAFT,
                path=path,
                unit=currency if kind == RowKind.MONEY else None,
                status=rows.status(gap, [path]),
            )
        )
    return PreviewLine(line_key=line.line_key, number=number, rows=tuple(out))


def _value(field: DraftField | None) -> str | None:
    if field is None or field.value is None:
        return None
    if isinstance(field.value, Decimal):
        return number_text(field.value)
    return str(field.value).strip() or None

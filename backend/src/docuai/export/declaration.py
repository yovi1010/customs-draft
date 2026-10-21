"""The declaration as exported (ARCHITECTURE.md §11): built from the projected draft.

``build_declaration`` reads the draft and the export profile and returns the declaration
plus its gaps: mandatory values that are missing or can't be written (a commodity code
that isn't 10 digits, an EORI in the wrong format). Each gap names where to fix it: a
draft field (``header.…``, ``lines[…].…``) or an export input (``export.…``). The
declaration is built even with gaps (DocuAI is a helper, not a gate): a missing value stays
``None`` and the writer leaves its element out. Nothing is invented to fill one.
"""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.core.validators.eori import is_eori
from docuai.draft.model import DeclarationItem, DraftField, DraftState, GoodsLine

CENT = Decimal("0.01")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExportProfile(_Model):
    """The declaration template's export part plus the company's MISV settings."""

    declaration_code: str = "H1"
    requested_procedure: str = "40"
    previous_procedure: str = "00"
    additional_procedures: tuple[str, ...] = ("000",)
    test_indicator: str = "1"
    sender: str | None = None
    sender_code: str | None = None
    recipient: str | None = None
    recipient_code: str | None = None
    lodging_office: str | None = None
    declarant_eori: str | None = None


class ExportRequest(_Model):
    lrn: str | None = None
    prepared_at: datetime


class DocumentRef(_Model):
    code: str
    reference: str
    document_id: str | None = None  # the packet document it was read from


class ValueAdjustment(_Model):
    code: str  # DE 14 11, e.g. AK
    amount: Decimal  # national currency, 2 decimals


class Item(_Model):
    number: int
    description: str
    hs6: str
    cn2: str
    taric2: str
    gross_kg: Decimal | None
    net_kg: Decimal | None
    supplementary_units: Decimal | None
    item_price: Decimal | None
    statistical_value: Decimal | None
    valuation_method: str | None
    additions: tuple[ValueAdjustment, ...]
    origin: str | None
    packages: int | None
    package_kind: str | None
    procedure: tuple[str, str, tuple[str, ...]]


class Declaration(_Model):
    profile: ExportProfile
    lrn: str | None
    prepared_at: datetime
    declaration_type: str
    additional_type: str
    currency: str | None
    total_invoiced: Decimal | None
    total_gross_kg: Decimal | None
    total_packages: int | None
    declarant_eori: str | None
    exporter_name: str | None
    importer_name: str | None
    importer_eori: str | None
    incoterm: str | None
    incoterm_place: str | None
    country_of_dispatch: str | None
    transport_documents: tuple[DocumentRef, ...]
    supporting_documents: tuple[DocumentRef, ...]
    items: tuple[Item, ...]


class ExportGap(_Model):
    target: str  # where to fix it: a draft path, or "export.lrn" / "export.<profile field>"
    element: str  # the BG415A element it fills
    reason: str  # i18n key suffix: missing | format


class DocumentCode(_Model):
    code: str
    transport: bool = False


class _Codes(_Model):
    documents: Mapping[str, DocumentCode]


@lru_cache(maxsize=1)
def document_codes() -> Mapping[str, DocumentCode]:
    text = files(__package__).joinpath("codes.yaml").read_text(encoding="utf-8")
    return _Codes.model_validate(yaml.safe_load(text)).documents


@lru_cache(maxsize=1)
def default_profile() -> ExportProfile:
    text = files(__package__).joinpath("profile.yaml").read_text(encoding="utf-8")
    return ExportProfile.model_validate(yaml.safe_load(text))


class _Gaps:
    def __init__(self) -> None:
        self.found: list[ExportGap] = []

    def need(self, value: str | None, target: str, element: str) -> str | None:
        if not value:
            self.found.append(ExportGap(target=target, element=element, reason="missing"))
        return value or None

    def format(self, target: str, element: str) -> None:
        self.found.append(ExportGap(target=target, element=element, reason="format"))


def build_declaration(
    state: DraftState, profile: ExportProfile, request: ExportRequest
) -> tuple[Declaration, tuple[ExportGap, ...]]:
    """The declaration as far as it is known, and what is still missing or malformed."""
    header = state.draft.header
    gaps = _Gaps()
    company = (
        ("sender", profile.sender), ("sender_code", profile.sender_code),
        ("recipient", profile.recipient), ("recipient_code", profile.recipient_code),
        ("lodging_office", profile.lodging_office),
    )  # fmt: skip
    for name, value in company:
        gaps.need(value, f"export.{name}", name)
    lrn = gaps.need(request.lrn, "export.lrn", "Lrn")
    declarant = _text(header.get("declarant_eori")) or profile.declarant_eori
    gaps.need(declarant, "header.declarant_eori", "DECLARANT/TIN")
    if declarant and not is_eori(declarant):
        gaps.format("header.declarant_eori", "DECLARANT/TIN")
    importer_eori = _text(header.get("importer_eori"))
    if importer_eori and not is_eori(importer_eori):
        gaps.format("header.importer_eori", "IMPORTER/TIN")
    currency = gaps.need(
        _text(header.get("invoice_currency")), "header.invoice_currency", "InvoiceCurrency"
    )
    gross = _decimal(header.get("gross_mass_kg"))
    if gross is None:
        gaps.need(None, "header.gross_mass_kg", "TotalGrossMassKg")
    kind = gaps.need(_text(header.get("packages_kind")), "header.packages_kind", "TypeOfPackages")
    if not state.draft.lines:
        gaps.need(None, "packet", "GOODITEM")
    needs = {n.line_key for n in state.draft.supplementary_needs}
    for line in state.draft.lines:
        _check_line(line, gaps, line.line_key in needs)
    _check_value(state, gaps)
    method = state.draft.valuation.method if state.draft.valuation is not None else None
    items = tuple(_item(item, kind, profile, method) for item in state.draft.items)
    transport, supporting = _documents(state)
    packages = _decimal(header.get("packages_count"))
    total = _decimal(header.get("invoice_total"))
    declaration = Declaration(
        profile=profile,
        lrn=lrn,
        prepared_at=request.prepared_at,
        declaration_type=_text(header.get("declaration_type")) or "IM",
        additional_type=_text(header.get("additional_declaration_type")) or "A",
        currency=currency,
        total_invoiced=total.quantize(CENT) if total is not None else None,
        total_gross_kg=gross,
        total_packages=int(packages) if packages is not None else None,
        declarant_eori=declarant,
        exporter_name=_text(header.get("exporter_name")),
        importer_name=_text(header.get("importer_name")),
        importer_eori=importer_eori,
        incoterm=_text(header.get("incoterm")),
        incoterm_place=_text(header.get("incoterm_place")),
        country_of_dispatch=_text(header.get("country_of_dispatch")),
        transport_documents=transport,
        supporting_documents=supporting,
        items=items,
    )
    return declaration, tuple(gaps.found)


def _check_line(line: GoodsLine, gaps: _Gaps, need: bool) -> None:
    """Gaps are found per line, so "go to field" opens the line that needs the value."""
    at = f"lines[{line.line_key}]"
    gaps.need(_text(line.fields.get("description")), f"{at}.description", "descriptionOfGoods")
    code = _digits(_text(line.fields.get("commodity_code")))
    if not code:
        gaps.need(None, f"{at}.commodity_code", "CommodityCode")
    elif len(code) != 10:
        gaps.format(f"{at}.commodity_code", "CommodityCode")
    if _decimal(line.fields.get("gross_mass_kg")) is None:
        gaps.need(None, f"{at}.gross_mass_kg", "GrossMassKg")
    if need and _decimal(line.fields.get("supplementary_units")) is None:
        gaps.need(None, f"{at}.supplementary_units", "SupplementaryUnits")


def _check_value(state: DraftState, gaps: _Gaps) -> None:
    """The statistical value needs the customs value: a rate for every currency, line amounts."""
    valuation = state.draft.valuation
    if valuation is None or valuation.lines:
        return  # no currency (already a gap), or valued
    if valuation.missing_rates:
        gaps.need(None, "header.invoice_currency", "StatisticalValue")
    for line in state.draft.lines:
        if _decimal(line.fields.get("amount")) is None:
            gaps.need(None, f"lines[{line.line_key}].amount", "StatisticalValue")


def _item(
    item: DeclarationItem, kind: str | None, profile: ExportProfile, method: str | None
) -> Item:
    """One goods item per declaration item (lines grouped by code and origin, step 7).

    A code longer than 10 digits is left out rather than cut; a shorter one keeps the parts
    it has (an 8-digit CN code still fills HS6 and CN2).
    """
    code = _digits(item.commodity_code)
    code = code if len(code) <= 10 else ""
    return Item(
        number=item.number,
        description=item.description or "",
        hs6=code[:6],
        cn2=code[6:8],
        taric2=code[8:10],
        gross_kg=item.gross_mass_kg,
        net_kg=item.net_mass_kg,
        supplementary_units=item.supplementary_units,
        item_price=item.amount.quantize(CENT) if item.amount is not None else None,
        statistical_value=(
            item.statistical_value.quantize(CENT) if item.statistical_value is not None else None
        ),
        valuation_method=method if item.customs_value is not None else None,
        additions=_adjustments(item),
        origin=item.origin,
        packages=int(item.packages_count) if item.packages_count is not None else None,
        package_kind=kind,
        procedure=(
            profile.requested_procedure,
            profile.previous_procedure,
            profile.additional_procedures,
        ),
    )


def _adjustments(item: DeclarationItem) -> tuple[ValueAdjustment, ...]:
    """One entry per code: MISV takes a code once per item."""
    by_code: dict[str, Decimal] = {}
    for addition in item.additions:
        by_code[addition.code] = by_code.get(addition.code, Decimal(0)) + addition.amount
    return tuple(ValueAdjustment(code=c, amount=a.quantize(CENT)) for c, a in by_code.items())


def _digits(text: str | None) -> str:
    return "".join(ch for ch in text or "" if ch.isdigit())


def _documents(state: DraftState) -> tuple[tuple[DocumentRef, ...], tuple[DocumentRef, ...]]:
    codes = document_codes()
    transport: list[DocumentRef] = []
    supporting: list[DocumentRef] = []
    for document in state.draft.supporting_documents:
        code = codes.get(document.doc_type)
        if code is None or not document.number:
            continue  # no code for this type, or no number printed: not a document reference
        ref = DocumentRef(
            code=code.code, reference=document.number[:70], document_id=document.document_id
        )
        (transport if code.transport else supporting).append(ref)
    return tuple(transport), tuple(supporting)


def _text(field: DraftField | None) -> str | None:
    if field is None or field.value is None:
        return None
    return str(field.value).strip() or None


def _decimal(field: DraftField | None) -> Decimal | None:
    return field.value if field is not None and isinstance(field.value, Decimal) else None

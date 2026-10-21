"""BG415A export: a complete draft validates against the MISV 5.07 XSD; an incomplete one is
still written, with its gaps listed and its XSD errors reported."""

from datetime import UTC, datetime

from builders import doc, obs, row
from lxml import etree

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import SupplementaryUnit
from docuai.draft.template import load_template
from docuai.export.bg415a.validator import validation_errors
from docuai.export.bg415a.writer import write_bg415a
from docuai.export.declaration import (
    ExportProfile,
    ExportRequest,
    build_declaration,
    default_profile,
)
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL, CMR, COO = (
    doc("inv", "commercial_invoice"),
    doc("pl", "packing_list"),
    doc("cmr", "cmr"),
    doc("coo", "certificate_of_origin"),
)
FACTS = (
    obs("inv", "header.invoice_currency", "EUR"),
    obs("inv", "header.invoice_total", "48.320,00"),
    obs("inv", "header.incoterm", "FCA"),
    obs("inv", "header.incoterm_place", "Istanbul"),
    obs("inv", "header.exporter_name", "Anatolia Polymer Ltd"),
    obs("inv", "header.importer_name", "Balkan Trade OOD"),
    obs("inv", "header.importer_eori", "BG126705405"),
    obs("pl", "header.gross_mass_kg", "3570", normalized="3570"),
    obs("pl", "header.packages_count", "10"),
    obs("pl", "header.packages_kind", "pallets"),
    obs("cmr", "header.country_of_dispatch", "Turkey"),
    obs("coo", "document.number", "C-1916808"),
    obs("inv", "row.description", "Ball valve DN50", row_number=1),
    obs("inv", "row.amount", "18.240,00", row_number=1),
    obs("inv", "row.commodity_code", "8481 80 81 90", row_number=1),
    obs("inv", "row.origin", "Turkey", row_number=1),
    obs("inv", "row.gross_mass_kg", "1180", row_number=1, normalized="1180"),
    obs("inv", "row.net_mass_kg", "1100", row_number=1, normalized="1100"),
    obs("inv", "row.packages_count", "4", row_number=1),
    obs("inv", "row.description", "Gate valve DN80", row_number=2),
    obs("inv", "row.amount", "30.080,00", row_number=2),
    obs("inv", "row.commodity_code", "8481808199", row_number=2),
    obs("inv", "row.origin", "Turkey", row_number=2),
    obs("inv", "row.gross_mass_kg", "2390", row_number=2, normalized="2390"),
    obs("inv", "row.packages_count", "6", row_number=2),
)
COMPANY = default_profile().model_copy(
    update={
        "sender": "DocuAI test", "sender_code": "BG999999999", "recipient": "BG Customs",
        "recipient_code": "BGCUST", "lodging_office": "BG005800", "declarant_eori": "BG999999999",
    }
)  # fmt: skip
REQUEST = ExportRequest(
    lrn="260917000000001H000001", prepared_at=datetime(2026, 9, 17, 9, 0, tzinfo=UTC)
)


def state(facts: tuple[Observation, ...] = FACTS) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV, PL, CMR, COO),
            observations=facts,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            template=load_template(),
        )
    )


def test_a_complete_draft_is_valid_bg415a() -> None:
    declaration, gaps = build_declaration(state(), COMPANY, REQUEST)
    assert gaps == ()
    xml = write_bg415a(declaration)
    assert validation_errors(xml) == ()
    root = etree.fromstring(xml)
    assert root.findtext("DECHEA/TotalNumberOfItems") == "2"
    assert root.findtext("DECHEA/TotalAmountInvoiced") == "48320.00"
    item = root.find("GOODSSHIPMENT/GOODITEM")
    assert item is not None
    assert item.findtext("Commodity/CommodityCode/harmonizedSystemSubheadingCode") == "848180"
    assert item.findtext("Commodity/CommodityCode/taricCode") == "90"
    assert item.findtext("ORIGIN/CountryOfOrigin") == "TR"
    assert item.findtext("PACKAGING/TypeOfPackages") == "PX"
    assert root.findtext("GOODSSHIPMENT/EXPORTCOUNTRY/CountryOfDispatch") == "TR"
    assert root.findtext("GOODSSHIPMENT/SupportingDocument/type") == "N861"


def test_missing_values_are_gaps_with_where_to_fix_them() -> None:
    incomplete = tuple(
        o for o in FACTS if o.field_key != "row.commodity_code" or o.row_id != row("inv", 2)
    )
    _, gaps = build_declaration(
        state(incomplete), default_profile(), REQUEST.model_copy(update={"lrn": None})
    )
    targets = {g.target for g in gaps}
    assert {"export.lrn", "export.lodging_office", "header.declarant_eori"} <= targets
    assert f"lines[{row('inv', 2)}].commodity_code" in targets


def test_an_incomplete_draft_still_exports_with_the_gaps_left_out() -> None:
    no_code = tuple(
        o for o in FACTS if o.field_key != "row.commodity_code" or o.row_id != row("inv", 2)
    )
    declaration, gaps = build_declaration(state(no_code), default_profile(), REQUEST)
    xml = write_bg415a(declaration, gaps)
    root = etree.fromstring(xml)
    # Known values are written; missing ones are left out, never empty or a placeholder.
    assert root.findtext("DECHEA/Lrn") == REQUEST.lrn
    assert root.findtext("DECHEA/InvoiceCurrency") == "EUR"
    assert root.find("Sender") is None
    assert root.find("LODGINGOFFICE/CustOfficeCode") is None
    assert root.find("DECLARANT/TIN") is None
    second = root.findall("GOODSSHIPMENT/GOODITEM")[1]
    assert second.find("Commodity/CommodityCode/harmonizedSystemSubheadingCode") is None
    assert second.findtext("Commodity/GOODSMEASURE/GrossMassKg") == "2390"
    assert b"<Sender></Sender>" not in xml
    assert b"<Sender/>" not in xml
    # The file says it is incomplete, and the XSD errors are reported, not raised.
    assert f"INCOMPLETE: {len(gaps)} value(s)".encode() in xml
    errors = validation_errors(xml)
    assert errors
    assert any("Sender" in error for error in errors)


def test_a_missing_line_mass_is_left_out_not_written_as_zero() -> None:
    no_mass = tuple(
        o for o in FACTS if o.field_key != "row.gross_mass_kg" or o.row_id != row("inv", 1)
    )
    declaration, gaps = build_declaration(state(no_mass), COMPANY, REQUEST)
    assert f"lines[{row('inv', 1)}].gross_mass_kg" in {g.target for g in gaps}
    first = etree.fromstring(write_bg415a(declaration, gaps)).find("GOODSSHIPMENT/GOODITEM")
    assert first is not None
    assert first.find("Commodity/GOODSMEASURE/GrossMassKg") is None


def test_a_wrong_format_is_a_gap_too() -> None:
    eight_digits = tuple(
        obs("inv", "row.commodity_code", "84818081", row_number=1)
        if o.field_key == "row.commodity_code" and o.row_id == row("inv", 1)
        else o
        for o in FACTS
    )
    _, gaps = build_declaration(state(eight_digits), COMPANY, REQUEST)
    assert [(g.target, g.reason) for g in gaps] == [
        (f"lines[{row('inv', 1)}].commodity_code", "format")
    ]


def test_profile_defaults_are_the_template() -> None:
    profile: ExportProfile = default_profile()
    assert (profile.declaration_code, profile.requested_procedure) == ("H1", "40")
    assert profile.additional_procedures == ("000",)


def test_customs_value_is_written_per_item_and_validates() -> None:
    freight = (obs("fr", "document.amount", "357,00"), obs("fr", "document.currency", "EUR"))
    valued = project(
        ProjectionInputs(
            documents=(INV, PL, CMR, COO, doc("fr", "freight_invoice")),
            observations=(*FACTS, *freight),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            template=load_template(),
        )
    )
    declaration, gaps = build_declaration(valued, COMPANY, REQUEST)
    assert gaps == ()
    xml = write_bg415a(declaration)
    assert validation_errors(xml) == ()
    first, second = etree.fromstring(xml).findall("GOODSSHIPMENT/GOODITEM")
    # FCA: freight 357.00 spread by gross mass 1180 : 2390, added to the price under AK.
    assert first.findtext("StatisticalValue") == "18358.00"
    assert first.findtext("CUSTOMSVALUATION/ValuationMethod") == "1"
    assert first.findtext("CUSTOMSVALUATION/AdditionsAndDeductions/code") == "AK"
    assert first.findtext("CUSTOMSVALUATION/AdditionsAndDeductions/amount") == "118.00"
    assert second.findtext("StatisticalValue") == "30319.00"


def test_a_currency_without_a_rate_is_a_gap_for_the_statistical_value() -> None:
    dollars = tuple(
        obs("inv", "header.invoice_currency", "USD") if o.field_key == "header.invoice_currency"
        else o
        for o in FACTS
    )  # fmt: skip
    _, gaps = build_declaration(state(dollars), COMPANY, REQUEST)
    assert [(g.target, g.element) for g in gaps] == [
        ("header.invoice_currency", "StatisticalValue")
    ]


def test_supplementary_units_are_written_and_a_missing_one_is_a_gap() -> None:
    needs_items = (
        SupplementaryUnit(code="8481808190", reference_date="2026-10-15", unit="NAR", source="t"),
    )
    quantity = (
        obs("inv", "row.quantity", "40", row_number=1),
        obs("inv", "row.unit", "pcs", row_number=1),
    )

    def with_units(facts: tuple[Observation, ...]) -> DraftState:
        return project(
            ProjectionInputs(
                documents=(INV, PL, CMR, COO),
                observations=facts,
                commands=(),
                precedence=load_precedence(),
                tolerances=load_tolerances(),
                template=load_template(),
                supplementary_units=needs_items,
            )
        )

    declaration, gaps = build_declaration(with_units((*FACTS, *quantity)), COMPANY, REQUEST)
    assert gaps == ()
    xml = write_bg415a(declaration)
    assert validation_errors(xml) == ()
    first = etree.fromstring(xml).find("GOODSSHIPMENT/GOODITEM")
    assert first is not None
    assert first.findtext("Commodity/GOODSMEASURE/SupplementaryUnits") == "40"
    _, gaps = build_declaration(with_units(FACTS), COMPANY, REQUEST)
    assert [(g.target, g.element) for g in gaps] == [
        (f"lines[{row('inv', 1)}].supplementary_units", "SupplementaryUnits")
    ]

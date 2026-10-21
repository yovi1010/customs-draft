"""The XML preview: the BG415A declaration as rows with their sources, matching the file."""

from datetime import UTC, datetime

from builders import doc, obs, row
from lxml import etree

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.template import load_template
from docuai.export.bg415a.preview import (
    PreviewRow,
    PreviewSection,
    RowStatus,
    SectionKind,
    Source,
    XmlPreview,
    build_preview,
)
from docuai.export.bg415a.writer import write_bg415a
from docuai.export.declaration import ExportRequest, build_declaration, default_profile
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL = doc("inv", "commercial_invoice"), doc("pl", "packing_list")
VALVES = "8481 80 81 90"
# Lines 1-3 share code and origin: one XML goods item. Line 4 is an item of its own.
LINES = (
    ("Ball valve DN50", "1.000,00", VALVES, "1180", "1100", "4"),
    ("Ball valve DN65", "2.000,00", VALVES, "1200", "1110", "3"),
    ("Ball valve DN80", "3.000,00", VALVES, "1300", "1210", "2"),
    ("Pump housing", "4.000,00", "8413 91 00 00", "900", "850", "1"),
)
FACTS = (
    obs("inv", "header.invoice_currency", "EUR"),
    obs("inv", "header.invoice_total", "10.000,00"),
    obs("inv", "header.importer_name", "Balkan Trade OOD"),
    obs("pl", "header.gross_mass_kg", "4580", normalized="4580"),
    obs("pl", "header.packages_count", "10"),
    obs("pl", "header.packages_kind", "pallets"),
    *(
        fact
        for n, (text, amount, code, gross, net, packages) in enumerate(LINES, 1)
        for fact in (
            obs("inv", "row.description", text, row_number=n),
            obs("inv", "row.amount", amount, row_number=n),
            obs("inv", "row.commodity_code", code, row_number=n),
            obs("inv", "row.origin", "Turkey", row_number=n),
            obs("inv", "row.gross_mass_kg", gross, row_number=n, normalized=gross),
            obs("inv", "row.net_mass_kg", net, row_number=n, normalized=net),
            obs("inv", "row.packages_count", packages, row_number=n),
        )
    ),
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
            documents=(INV, PL),
            observations=facts,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            template=load_template(),
        )
    )


def preview(facts: tuple[Observation, ...] = FACTS, company: bool = True) -> XmlPreview:
    draft = state(facts)
    declaration, gaps = build_declaration(draft, COMPANY if company else default_profile(), REQUEST)
    return build_preview(draft, declaration, gaps)


def section(result: XmlPreview, kind: SectionKind, item: int | None = None) -> PreviewSection:
    return next(s for s in result.sections if s.kind == kind and s.item_number == item)


def by_label(rows: tuple[PreviewRow, ...], label: str) -> PreviewRow:
    return next(r for r in rows if r.label == label)


def test_a_goods_item_of_three_lines_lists_each_line_with_its_own_values_and_paths() -> None:
    first = section(preview(), SectionKind.ITEM, 1)
    assert [line.number for line in first.lines] == [1, 2, 3]
    for line, (text, _, _, gross, net, packages) in zip(first.lines, LINES, strict=False):
        at = f"lines[{row('inv', line.number)}]"
        assert line.line_key == row("inv", line.number)
        assert by_label(line.rows, "description").value == text
        assert by_label(line.rows, "description").path == f"{at}.description"
        assert by_label(line.rows, "commodity_code").value == "8481808190"
        assert by_label(line.rows, "gross_mass_kg").value == gross
        assert by_label(line.rows, "net_mass_kg").value == net
        assert by_label(line.rows, "packages_count").value == packages
        assert by_label(line.rows, "origin").value == "TR"
        assert by_label(line.rows, "amount").unit == "EUR"
        assert {r.source for r in line.rows} == {Source.DRAFT}
        assert all(r.status == RowStatus.OK for r in line.rows)
    # The item's combined values are calculated and read-only (no path to edit).
    gross = by_label(first.rows, "gross_mass_kg")
    assert (gross.value, gross.source, gross.path) == ("3680", Source.CALCULATED, None)
    assert by_label(first.rows, "packages_count").value == "9"
    assert by_label(first.rows, "commodity_code").value == "8481808190"
    second = section(preview(), SectionKind.ITEM, 2)
    assert [line.number for line in second.lines] == [4]


def test_every_written_value_matches_the_xml() -> None:
    draft = state()
    declaration, gaps = build_declaration(draft, COMPANY, REQUEST)
    root = etree.fromstring(write_bg415a(declaration, gaps))
    items = root.findall("GOODSSHIPMENT/GOODITEM")
    result = build_preview(draft, declaration, gaps)
    checked = 0
    for part in result.sections:
        for r in part.rows:
            if r.source == Source.DOCUMENT or "AdditionsAndDeductions" in r.element:
                continue  # repeated elements, written with their code
            if part.kind == SectionKind.ITEM:
                assert part.item_number is not None
                element, path = items[part.item_number - 1], r.element.removeprefix("GOODITEM/")
            else:
                element, path = root, r.element
            if r.label == "commodity_code":
                code = element.find(path)
                assert code is not None
                assert "".join(text.strip() for text in code.itertext()) == r.value
            else:
                assert element.findtext(path) == r.value, r.element
            checked += 1
    assert checked > 30


def test_sources_name_where_each_value_comes_from() -> None:
    result = preview()
    header = section(result, SectionKind.HEADER)
    currency = by_label(header.rows, "invoice_currency")
    assert (currency.source, currency.path, currency.value) == (
        Source.DRAFT, "header.invoice_currency", "EUR",
    )  # fmt: skip
    assert by_label(header.rows, "lrn").source == Source.LRN
    assert by_label(header.rows, "declaration_code").source == Source.TEMPLATE
    assert by_label(header.rows, "items_count").value == "2"
    message = section(result, SectionKind.MESSAGE)
    sender = by_label(message.rows, "sender")
    assert (sender.source, sender.path) == (Source.COMPANY, "export.sender")
    assert by_label(message.rows, "message_id").source == Source.GENERATED
    declarant = by_label(section(result, SectionKind.PARTIES).rows, "declarant_eori")
    assert (declarant.source, declarant.path) == (Source.COMPANY, "export.declarant_eori")
    procedure = by_label(section(result, SectionKind.ITEM, 1).rows, "requested_procedure")
    assert (procedure.value, procedure.source) == ("40", Source.TEMPLATE)


def test_a_gap_marks_the_line_and_its_item_but_not_the_other_lines() -> None:
    no_mass = tuple(
        o for o in FACTS if o.field_key != "row.gross_mass_kg" or o.row_id != row("inv", 2)
    )
    first = section(preview(no_mass), SectionKind.ITEM, 1)
    statuses = [by_label(line.rows, "gross_mass_kg").status for line in first.lines]
    assert statuses == [RowStatus.OK, RowStatus.MISSING, RowStatus.OK]
    combined = by_label(first.rows, "gross_mass_kg")
    assert (combined.value, combined.status) == (None, RowStatus.MISSING)
    assert by_label(
        section(preview(no_mass), SectionKind.ITEM, 2).rows, "gross_mass_kg"
    ).status == (RowStatus.OK)


def test_missing_company_settings_are_missing_rows_with_their_setting() -> None:
    message = section(preview(company=False), SectionKind.MESSAGE)
    sender = by_label(message.rows, "sender")
    assert (sender.value, sender.status, sender.path) == (None, RowStatus.MISSING, "export.sender")
    declarant = by_label(
        section(preview(company=False), SectionKind.PARTIES).rows, "declarant_eori"
    )
    assert (declarant.status, declarant.path) == (RowStatus.MISSING, "header.declarant_eori")


def test_a_malformed_code_is_a_format_row() -> None:
    short = tuple(
        obs("inv", "row.commodity_code", "84818081", row_number=1)
        if o.field_key == "row.commodity_code" and o.row_id == row("inv", 1)
        else o
        for o in FACTS
    )
    result = preview(short)
    alone = next(s for s in result.sections if s.lines and s.lines[0].number == 1)
    assert by_label(alone.lines[0].rows, "commodity_code").status == RowStatus.FORMAT
    assert by_label(alone.rows, "commodity_code").status == RowStatus.FORMAT

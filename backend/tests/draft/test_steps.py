from decimal import Decimal

from builders import T0, doc, obs, row

from docuai.draft.commands import ExcludeDocument, Revert, SetDocumentType
from docuai.draft.documents import effective_commands, resolve_documents
from docuai.draft.field_keys import ValueKind
from docuai.draft.lines import driver_rows
from docuai.draft.model import OutcomeStatus
from docuai.draft.slots import build_slots, normalize, normalize_value

INV = doc("inv", "commercial_invoice")
PL = doc("pl", "packing_list")


def exclude(cid: str, document_id: str) -> ExcludeDocument:
    return ExcludeDocument(
        command_id=cid,
        packet_id="p",
        actor="usr-1",
        created_at=T0,
        target=f"documents[{document_id}]",
    )


def revert(cid: str, target_id: str) -> Revert:
    return Revert(
        command_id=cid, packet_id="p", actor="usr-1", created_at=T0, target="header.incoterm",
        reverted_command_id=target_id,
    )  # fmt: skip


def test_revert_disables_and_reverted_revert_reenables() -> None:
    first = exclude("c1", "pl")
    assert effective_commands([first, revert("c2", "c1")]) == ()
    assert effective_commands([first, revert("c2", "c1"), revert("c3", "c2")]) == (first,)


def test_document_commands_apply_or_orphan() -> None:
    retype = SetDocumentType(
        command_id="c1", packet_id="p", actor="usr-1", created_at=T0,
        target="documents[pl].type", doc_type="cmr",
    )  # fmt: skip
    docs, outcomes = resolve_documents(
        [INV, PL], [retype, exclude("c2", "inv"), exclude("c3", "gone")]
    )
    assert {d.document_id: (d.doc_type, d.usable) for d in docs} == {
        "inv": ("commercial_invoice", False),
        "pl": ("cmr", True),
    }
    assert [o.status for o in outcomes] == [
        OutcomeStatus.APPLIED,
        OutcomeStatus.APPLIED,
        OutcomeStatus.ORPHANED,
    ]


def test_numbers_use_the_document_separator_and_never_guess() -> None:
    assert normalize(ValueKind.MASS, obs("pl", "header.gross_mass_kg", "1.226,50"), ",") == Decimal(
        "1226.50"
    )
    assert normalize(ValueKind.MASS, obs("pl", "header.gross_mass_kg", "1.226"), None) is None
    assert normalize(ValueKind.COUNT, obs("pl", "header.packages_count", "10,5"), ",") is None
    normalized = obs("pl", "header.gross_mass_kg", "1.226 t", normalized="1226")
    assert normalize(ValueKind.MASS, normalized, ",") == Decimal(1226)


def test_codes_and_units_are_normalised() -> None:
    assert (
        normalize(ValueKind.CODE, obs("inv", "row.commodity_code", "8481 80 81"), None)
        == "84818081"
    )
    assert normalize(ValueKind.UNIT, obs("inv", "row.unit", "pcs"), None) == "PCE"
    assert (
        normalize(ValueKind.PACKAGE_KIND, obs("pl", "header.packages_kind", "Pallets"), None)
        == "PX"
    )
    assert normalize(ValueKind.PACKAGE_KIND, obs("pl", "header.packages_kind", "pcs"), None) is None
    dispatch = obs("cmr", "header.country_of_dispatch", "GAZIANTEP/TURKEY")
    assert normalize(ValueKind.COUNTRY, dispatch, None) == "TR"  # a place with its country
    assert (
        normalize(ValueKind.COUNTRY, obs("cmr", "header.country_of_dispatch", "IZMIR"), None)
        is None
    )


def test_slots_skip_unusable_documents_and_unknown_keys() -> None:
    observations = [
        obs("inv", "header.invoice_total", "48.320,00"),
        obs("inv", "header.supplier_brand", "ACME"),
        obs("pl", "header.gross_mass_kg", "1.226,00"),
    ]
    docs, _ = resolve_documents([INV, PL], [exclude("c1", "pl")])
    slots = build_slots(observations, [INV, PL], docs)
    assert set(slots.header) == {"invoice_total"}
    assert slots.header["invoice_total"][0].value == Decimal("48320.00")


def test_lines_come_from_driver_rows_in_document_order() -> None:
    observations = [
        obs("inv", "row.description", "Valve B", row_number=2),
        obs("pl", "row.description", "Valve A", row_number=1),
        obs("inv", "row.description", "Valve A", row_number=1, page=1),
        obs("inv", "row.amount", "1.000,00", row_number=1),
    ]
    docs, _ = resolve_documents([INV, PL], [])
    slots = build_slots(observations, [INV, PL], docs)
    rows = driver_rows(slots, ["commercial_invoice", "proforma_invoice"])
    assert [r.row_id for r in rows] == [row("inv", 2), row("inv", 1)]
    assert set(rows[1].fields) == {"description", "amount"}
    assert driver_rows(slots, ["proforma_invoice"]) == ()


def test_candidates_carry_their_evidence() -> None:
    observation = obs("inv", "header.invoice_total", "48.320,00", page=2)
    docs, _ = resolve_documents([INV], [])
    candidate = build_slots([observation], [INV], docs).header["invoice_total"][0]
    assert candidate.evidence is not None
    assert (candidate.evidence.page_number, candidate.evidence.printed) == (2, "48.320,00")
    assert candidate.evidence.file_sha256 == observation.source.file_sha256


def test_a_number_that_reads_one_way_survives_a_wrong_document_separator() -> None:
    assert normalize_value(ValueKind.AMOUNT, "1250.00", ",") == Decimal("1250.00")
    assert normalize_value(ValueKind.AMOUNT, "20.250,00", ",") == Decimal("20250.00")
    assert normalize_value(ValueKind.MASS, "1.226", None) is None  # ambiguous stays unread


def test_a_count_printed_with_a_word_keeps_its_number() -> None:
    assert normalize_value(ValueKind.COUNT, "935 PACKAGES", None) == Decimal(935)
    assert normalize_value(ValueKind.COUNT, "935 BAGS", None) == Decimal(935)
    assert normalize_value(ValueKind.COUNT, "935BAGS", None) == Decimal(935)
    assert normalize_value(ValueKind.COUNT, "1.250 Kolli", ",") == Decimal(1250)
    assert normalize_value(ValueKind.COUNT, "40 big bags", None) == Decimal(40)
    # A word that is a mass or volume unit is not a count; two numbers are not one count.
    assert normalize_value(ValueKind.COUNT, "935 KGS", None) is None
    assert normalize_value(ValueKind.COUNT, "935 MTS", None) is None  # tonnes or metres
    assert normalize_value(ValueKind.COUNT, "935 BAGS ON 33 PALLETS", None) is None
    assert normalize_value(ValueKind.COUNT, "PACKAGES", None) is None
    assert normalize_value(ValueKind.AMOUNT, "935 BAGS", None) is None  # only counts

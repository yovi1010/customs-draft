"""A sign several currencies print ("$") is read from the evidence on its own document."""

from decimal import Decimal

from builders import doc, obs

from docuai.core.currencies import shared_sign
from docuai.draft.currency_signs import SignBasis, currency_signs
from docuai.draft.documents import resolve_documents
from docuai.draft.services import load_service_rules, service_charges
from docuai.draft.slots import build_slots
from docuai.draft.supporting import supporting_documents

INV = doc("inv", "commercial_invoice")
FRT = doc("frt", "freight_invoice")


def test_only_shared_signs_are_shared() -> None:
    assert shared_sign(" $ ") == "$"
    assert shared_sign("USD") is None
    assert shared_sign("US$") is None  # one currency: read directly


def test_a_code_printed_on_the_same_document_settles_the_sign() -> None:
    signs = currency_signs(
        [
            obs("frt", "service.currency", "$", row_number=1),
            obs("frt", "document.currency", "CAD"),
            obs("inv", "header.invoice_currency", "USD"),  # another document: no evidence
        ]
    )
    reading = signs.read("$", "frt")
    assert reading is not None
    assert (reading.code, reading.basis) == ("CAD", SignBasis.PRINTED)


def test_without_a_code_the_issuers_country_settles_it() -> None:
    signs = currency_signs(
        [
            obs("inv", "header.invoice_currency", "$"),
            obs("inv", "header.exporter_name", "Resinas del Golfo SA de CV, Altamira, Mexico"),
        ]
    )
    reading = signs.read("$", "inv")
    assert reading is not None
    assert (reading.code, reading.basis) == ("MXN", SignBasis.ISSUER_COUNTRY)


def test_a_seller_whose_country_prints_no_dollar_leaves_the_convention() -> None:
    signs = currency_signs(
        [
            obs("inv", "header.invoice_currency", "$"),
            obs("inv", "header.exporter_name", "Perlit Madencilik, Izmir, Turkey"),
        ]
    )
    reading = signs.read("$", "inv")
    assert reading is not None
    assert (reading.code, reading.basis) == ("USD", SignBasis.CONVENTION)


def test_two_dollar_codes_on_one_document_do_not_settle_it() -> None:
    signs = currency_signs(
        [
            obs("frt", "service.currency", "$", row_number=1),
            obs("frt", "service.currency", "USD", row_number=2),
            obs("frt", "document.currency", "AUD"),
        ]
    )
    reading = signs.read("$", "frt")
    assert reading is not None
    assert reading.basis is SignBasis.CONVENTION


def test_an_explicit_code_is_never_reinterpreted() -> None:
    assert currency_signs([obs("inv", "header.invoice_currency", "US$")]).read("US$", "inv") is None


def test_the_invoice_currency_from_a_sign_is_a_low_confidence_candidate() -> None:
    observations = [obs("inv", "header.invoice_currency", "$")]
    docs, _ = resolve_documents([INV], [])
    (candidate,) = build_slots(observations, [INV], docs).header["invoice_currency"]
    assert candidate.value == "USD"
    assert candidate.confidence <= Decimal("0.50")  # status check: the user confirms it


def test_the_invoice_currency_printed_elsewhere_keeps_its_confidence() -> None:
    observations = [
        obs("inv", "header.invoice_currency", "$"),
        obs("inv", "header.invoice_currency", "USD", line_ids=("L9",)),
    ]
    docs, _ = resolve_documents([INV], [])
    found = build_slots(observations, [INV], docs).header["invoice_currency"]
    assert [(c.value, c.confidence) for c in found] == [
        ("USD", Decimal("0.95")),
        ("USD", Decimal("0.95")),
    ]


def test_service_lines_and_supporting_documents_read_the_sign_too() -> None:
    observations = [
        obs("frt", "service.description", "Ocean freight", row_number=1),
        obs("frt", "service.amount", "1.200,00", row_number=1),
        obs("frt", "service.currency", "$", row_number=1),
        obs("frt", "document.amount", "1.200,00"),
        obs("frt", "document.currency", "$"),
        obs("frt", "document.issuer", "Northern Lines Ltd, Vancouver, Canada"),
    ]
    docs, _ = resolve_documents([FRT], [])
    (charge,) = service_charges(observations, [FRT], docs, load_service_rules())
    assert charge.currency == "CAD"
    (supporting,) = supporting_documents(observations, [FRT], docs)
    assert supporting.currency == "CAD"

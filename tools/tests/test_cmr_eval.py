from datetime import UTC, datetime
from decimal import Decimal

import pytest

from docuai.core.recording import CallRecord
from tools.cmr_eval_report import (
    Call,
    CmrResult,
    GoldCmr,
    LlamaValue,
    Reading,
    result_rows,
    summary_text,
    usage_summary,
)
from tools.cmr_eval_score import (
    fold,
    gold_expected,
    name_similarity,
    norm_name,
    score_field,
    to_number,
)


@pytest.mark.parametrize(
    ("text", "folded"),
    [
        ("Müller & Söhne GmbH", "muller sohne gmbh"),
        ("Acme S.R.L.", "acme srl"),
        ("Nowak Sp. z o.o.", "nowak spzoo"),
        ("Nowak sp.z o.o", "nowak spzoo"),
        ("Roechling", "rochling"),
        ("Straße 5", "strasse 5"),
        ("a.b.c", "abc"),
    ],
)
def test_fold(text: str, folded: str) -> None:
    assert fold(text) == folded


def test_norm_name_drops_legal_forms() -> None:
    assert norm_name("Nowak Sp. z o.o.") == "nowak"
    assert norm_name("The Acme Trading B.V.") == "acme trading"


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("21.026", Decimal(21026)),
        ("6.179,01", Decimal("6179.01")),
        ("18 450 kg", Decimal(18450)),
        ("2,500", Decimal(2500)),
        ("0,5", Decimal("0.5")),
        ("1.5", Decimal("1.5")),
        ("12'000", Decimal(12000)),
        ("1,234,567", Decimal(1234567)),
        ("approx. 33 pallets", Decimal(33)),
        ("none", None),
        (Decimal("1.500"), Decimal("1.500")),  # a draft value is already a number
    ],
)
def test_to_number(text: str | Decimal, number: Decimal | None) -> None:
    assert to_number(text) == number


def test_names_score_by_similarity_and_token_cover() -> None:
    assert score_field("sender_name", "Acme Trading GmbH", "ACME TRADING")[0]
    ok, similarity = score_field("sender_name", "Acme", "Acme Industrial Parts")
    assert ok
    assert similarity == Decimal("0.950")
    assert not score_field("consignee_name", "Acme", "Borealis")[0]
    assert name_similarity("Donelli Alexo", "Danelli Alexo") >= Decimal("0.85")


def test_numbers_have_a_tolerance() -> None:
    assert score_field("gross_weight_kg", "21026", Decimal("21030"))[0]  # within 0.2 %
    assert not score_field("gross_weight_kg", "21026", Decimal("21100"))[0]
    assert score_field("packages_count", "33", "33 pallets")[0]
    assert not score_field("packages_count", "33", "34")[0]


def test_countries_compare_iso_codes() -> None:
    assert score_field("sender_country", "DE", "de")[0]
    assert score_field("sender_country", "GB", "UK")[0]
    assert score_field("sender_country", "IT", "Italy")[0]
    assert not score_field("sender_country", "IT", "FR")[0]


def test_blank_gold_needs_an_empty_reading() -> None:
    assert score_field("packages_count", None, None)[0]
    assert score_field("packages_count", None, " ")[0]
    assert not score_field("packages_count", None, "12")[0]
    assert not score_field("packages_count", "12", None)[0]


def test_gold_expected_skips_illegible() -> None:
    fields: dict[str, str | None] = {
        "sender_name": "Acme",
        "consignee_name": "?",
        "gross_weight_kg": "",
    }
    assert gold_expected(fields) == {"sender_name": "Acme", "gross_weight_kg": None}


def _gold(**kw: object) -> GoldCmr:
    fields = {
        "sender_name": {"value": "Acme Trading"},
        "consignee_name": {"value": "Borealis"},
        "consignee_country": {"value": "IT"},
        "gross_weight_kg": {"value": "1200"},
        "packages_count": {"value": "?"},
    }
    data = {"case": "c1", "file": "f.pdf", "doc_type": "cmr", "page_images": ["p.jpg"]}
    return GoldCmr.model_validate({**data, "fields": fields, **kw})


def test_rows_score_flag_and_compare_with_llama() -> None:
    gold = _gold(handwritten=["consignee_name"], reviewed=True)
    result = CmrResult(
        case="c1",
        file="f.pdf",
        reviewed=True,
        status="scored",
        readings={
            "sender_name": Reading(value="ACME TRADING GMBH", flagged=False),
            "consignee_name": Reading(value="Zenith", flagged=True),
            "gross_weight_kg": Reading(value=Decimal(1500), flagged=False),
        },
    )
    llama = {("c1", "gross_weight_kg"): LlamaValue(got="1200", correct=True, flagged=False)}
    rows = {r.field: r for r in result_rows([result], {"c1": gold}, llama)}
    assert set(rows) == {"sender_name", "consignee_name", "consignee_country", "gross_weight_kg"}
    assert rows["sender_name"].correct is True
    assert rows["consignee_name"].correct is False
    assert rows["consignee_name"].flagged
    assert rows["consignee_name"].handwritten
    assert rows["consignee_country"].status == "not_extracted"
    assert rows["consignee_country"].correct is None
    assert rows["gross_weight_kg"].correct is False
    assert rows["gross_weight_kg"].llama_correct is True
    text = summary_text("t", {}, [result], list(rows.values()), {}, llama=True)
    assert "silent errors 1" in text  # the weight: wrong and not flagged
    assert "consignee_country    not extracted by DocuAI" in text


def test_unreviewed_handwriting_comes_from_the_hint() -> None:
    hw, source = _gold(hw_hint=["sender_name"]).handwritten_fields()
    assert source == "hint"
    assert hw == {"sender_name", "sender_country"}


def test_error_counts_as_wrong_and_missing_recording_is_not_scored() -> None:
    gold = {"c1": _gold()}
    error = CmrResult(case="c1", file="f.pdf", reviewed=False, status="error")
    missing = CmrResult(case="c1", file="f.pdf", reviewed=False, status="not_recorded")
    assert all(r.correct is False for r in result_rows([error], gold, {}))
    assert all(r.correct is None for r in result_rows([missing], gold, {}))


def test_usage_counts_live_and_replayed_calls() -> None:
    at = datetime(2026, 1, 1, tzinfo=UTC)
    llm = CallRecord(
        kind="llm",
        key="k1",
        request={"provider": "mistral", "model": "m"},
        response={"text": "{}", "usage": {"input_tokens": 100, "output_tokens": 7}},
        recorded_at=at,
    )
    ocr = CallRecord(
        kind="ocr",
        key="k2",
        request={"provider": "mistral", "model": "ocr", "pages": [1, 2]},
        response={},
        recorded_at=at,
    )
    calls = [Call.from_record(llm, live=True), Call.from_record(ocr, live=False)]
    result = CmrResult(case="c", file="f", reviewed=False, status="scored", calls=calls)
    usage = usage_summary([result])
    assert usage["llm mistral:m"]["live_calls"] == 1
    assert usage["llm mistral:m"]["live_input_tokens"] == 100
    assert usage["ocr mistral:ocr"]["pages"] == 2
    assert usage["ocr mistral:ocr"]["live_pages"] == 0

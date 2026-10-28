from decimal import Decimal

import pytest

from docuai.core.numbers import (
    DecimalSeparator,
    ExactCustomsNumber,
    document_separator,
    number_and_word,
    reads_two_ways,
    settled_separator,
)


@pytest.mark.parametrize(
    ("token", "separator", "expected"),
    [
        ("1.226,50", None, "1226.50"),
        ("1,226.50", None, "1226.50"),
        ("1 226,5", None, "1226.5"),
        ("1\u202f226,5", ",", "1226.5"),
        ("48320.00", None, "48320.00"),
        ("1,5", None, "1.5"),
        ("1,234,567", None, "1234567"),
        ("1.234.567", None, "1234567"),
        ("1.226", ",", "1226"),
        ("1,226", ".", "1226"),
        ("1.226", ".", "1.226"),
        ("1226,5", ",", "1226.5"),
        ("(1,234.00)", None, "-1234.00"),
        ("-12", None, "-12"),
    ],
)
def test_parse_reads_unambiguous_tokens(token: str, separator: str | None, expected: str) -> None:
    number = ExactCustomsNumber.parse(token, decimal_separator=separator)  # type: ignore[arg-type]
    assert not number.ambiguous
    assert number.value == Decimal(expected)
    assert number.canonical == expected


@pytest.mark.parametrize(
    ("token", "separator"),
    [
        ("1.226", None),  # 1.226 kg or 1226 kg
        ("1,226", None),
        ("12.5", ","),  # the old parser read this as 125
        ("1,5", "."),  # the old parser read this as 15
        ("1.226,50", "."),  # contradicts the stated separator
    ],
)
def test_parse_marks_unclear_tokens_ambiguous(token: str, separator: str | None) -> None:
    number = ExactCustomsNumber.parse(token, decimal_separator=separator)  # type: ignore[arg-type]
    assert number.ambiguous
    assert number.value is None


@pytest.mark.parametrize("token", ["abc", "", "12kg", "1..2"])
def test_parse_rejects_non_numbers(token: str) -> None:
    with pytest.raises(ValueError, match="not a customs number"):
        ExactCustomsNumber.parse(token, decimal_separator=None)


def test_scale_and_currency_are_kept() -> None:
    number = ExactCustomsNumber.parse("48.320,00", decimal_separator=",", currency="EUR")
    assert number.scale == 2
    assert number.currency == "EUR"


def test_quantize_rounds_half_up_and_records_it() -> None:
    number = ExactCustomsNumber.parse("2.345", decimal_separator=".", currency="EUR")
    rounded = number.quantize(Decimal("0.01"), currency="USD")
    assert rounded.value == Decimal("2.35")
    assert rounded.rounding_applied
    assert rounded.currency_mismatch
    assert number.value == Decimal("2.345")  # the original is unchanged


@pytest.mark.parametrize(
    ("printed", "stated", "decided"),
    [
        (["240.000", "18,240.00"], ",", "."),  # the amount settles it; the model was wrong
        (["1.250,00", "20.250,00"], ".", ","),
        (["240.000", "1.226"], ",", ","),  # nothing settles it: the stated one stands
        (["18,240.00", "1.250,00"], ".", "."),  # the document contradicts itself: stated
        ([], None, None),
    ],
)  # fmt: skip
def test_the_documents_own_numbers_decide_its_separator(
    printed: list[str], stated: DecimalSeparator | None, decided: DecimalSeparator | None
) -> None:
    assert document_separator(printed, stated) == decided


@pytest.mark.parametrize(
    ("printed", "settled"),
    [
        (["18,240.00", "30,080.00"], "."),
        (["240", "22,5"], ","),
        (["22.000", "1.226"], None),  # a single group of three settles nothing
        (["18,240.00", "1.250,00"], None),  # the numbers contradict each other
        (["240", "10"], None),
        ([], None),
    ],
)  # fmt: skip
def test_numbers_settle_a_separator_only_when_they_agree(
    printed: list[str], settled: DecimalSeparator | None
) -> None:
    assert settled_separator(printed) == settled


@pytest.mark.parametrize(
    ("token", "two_ways"),
    [
        ("22.000", True),  # 22 or 22 000
        ("1,226", True),
        ("(1.226)", True),
        ("22.000,00", False),
        ("22000", False),
        ("22.5", False),
        ("1.234.567", False),
        ("abc", False),
    ],
)
def test_a_single_group_of_three_reads_two_ways(token: str, two_ways: bool) -> None:
    assert reads_two_ways(token) is two_ways


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("935 PACKAGES", ("935", "PACKAGES")),
        ("935BAGS", ("935", "BAGS")),
        ("1.250 big bags", ("1.250", "big bags")),
        ("935", None),
        ("PACKAGES", None),
        ("935 BAGS ON 33 PALLETS", None),
        ("BAGS 935", None),
    ],
)
def test_number_and_word(text: str, expected: tuple[str, str] | None) -> None:
    assert number_and_word(text) == expected

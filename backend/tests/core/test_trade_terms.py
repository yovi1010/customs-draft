import pytest

from docuai.core.countries import place_without_country
from docuai.core.currencies import currency_code
from docuai.core.incoterms import incoterm_code


@pytest.mark.parametrize(
    ("printed", "code"),
    [
        ("EUR", "EUR"), ("eur", "EUR"), ("EURO", "EUR"), ("euros", "EUR"), ("евро", "EUR"),
        ("€", "EUR"), ("US$", "USD"), ("US dollars", "USD"), ("лв.", "BGN"), ("BGN", "BGN"),
        ("$", None),  # USD, CAD, AUD, MXN … all print it
        ("TL", "TRY"), ("RMB", "CNY"),
        ("CIF", None), ("", None),
    ],
)  # fmt: skip
def test_currencies(printed: str, code: str | None) -> None:
    assert currency_code(printed) == code


@pytest.mark.parametrize(
    ("printed", "code"),
    [
        ("FCA", "FCA"), ("fca", "FCA"), ("EXWORKS", "EXW"), ("Ex Works", "EXW"),
        ("Cost, Insurance and Freight", "CIF"), ("C&F", "CFR"), ("Delivered at Place", "DAP"),
        ("FOO", None),
    ],
)  # fmt: skip
def test_incoterms(printed: str, code: str | None) -> None:
    assert incoterm_code(printed) == code


@pytest.mark.parametrize(
    ("printed", "place"),
    [
        ("Varna, Bulgaria", "Varna"), ("SOFIA,BULGARIA", "SOFIA"),
        ("Port of Varna / BULGARIA", "Port of Varna"),
        ("Izmir, Turkey", "Izmir"), ("ISTANBUL", "ISTANBUL"), ("Bulgaria", "Bulgaria"),
        ("Hamburg, Halle 4", "Hamburg, Halle 4"),
    ],
)  # fmt: skip
def test_a_trailing_country_is_dropped_from_a_place(printed: str, place: str) -> None:
    assert place_without_country(printed) == place

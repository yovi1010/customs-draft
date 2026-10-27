import pytest

from docuai.core.countries import country_code, country_of_place, is_country_code


@pytest.mark.parametrize(
    ("printed", "code"),
    [
        ("TR", "TR"),
        ("tr", "TR"),
        ("Turkey", "TR"),
        ("Türkiye", "TR"),
        ("TÜRKİYE", "TR"),
        ("Турция", "TR"),
        ("Republic of Türkiye", "TR"),
        ("Germany", "DE"),
        ("Deutschland", "DE"),
        ("Германия", "DE"),
        ("Belgique", "BE"),
        ("P.R. China", "CN"),
        ("中国", "CN"),
        ("Mexico", "MX"),
        ("México", "MX"),
        ("United States of America", "US"),
        ("Hong Kong", "HK"),
        ("Republic of Korea", "KR"),
        ("Taiwan R.O.C.", "TW"),
        ("R.O.C.", "TW"),
        ("Made in Taiwan R.O.C.", "TW"),
        ("Made in Turkey", "TR"),
        ("Macedonia", "MK"),
        ("T.C.", "TR"),  # Türkiye Cumhuriyeti
    ],
)
def test_printed_names_map_to_iso_codes(printed: str, code: str) -> None:
    assert country_code(printed) == code


@pytest.mark.parametrize(
    "printed", ["EU", "European Union", "Europe", "XX", "Atlantis", "", "Made in"]
)
def test_unknown_or_non_country_names_are_not_guessed(printed: str) -> None:
    assert country_code(printed) is None


def test_codes_are_iso_alpha2() -> None:
    assert is_country_code("bg")
    assert not is_country_code("EU")


@pytest.mark.parametrize(
    ("printed", "code"),
    [
        ("GAZİANTEP/TURKEY", "TR"), ("Varna, Bulgaria", "BG"), ("İSTANBUL/ TR", "TR"),
        ("MERSIN/TUR\u041aEY", "TR"),  # OCR put a Cyrillic KA into a Latin word
        ("TÜRKİYE", "TR"), ("ISTANBUL", None), ("Hamburg, Halle 4", None), ("", None),
    ],
)  # fmt: skip
def test_the_country_of_a_printed_place(printed: str, code: str | None) -> None:
    assert country_of_place(printed) == code

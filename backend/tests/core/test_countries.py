import pytest

from docuai.core.countries import country_code, is_country_code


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
    ],
)
def test_printed_names_map_to_iso_codes(printed: str, code: str) -> None:
    assert country_code(printed) == code


@pytest.mark.parametrize("printed", ["EU", "European Union", "Europe", "XX", "Atlantis", ""])
def test_unknown_or_non_country_names_are_not_guessed(printed: str) -> None:
    assert country_code(printed) is None


def test_codes_are_iso_alpha2() -> None:
    assert is_country_code("bg")
    assert not is_country_code("EU")

from decimal import Decimal

import pytest

from docuai.core.units import UnitFamily, canonical_unit, to_kg, unit_family


@pytest.mark.parametrize(
    ("token", "code", "family"),
    [
        ("KGS", "KGM", UnitFamily.MASS),
        (" kg ", "KGM", UnitFamily.MASS),
        ("PCS", "PCE", UnitFamily.COUNT),
        ("Pallets", "PX", UnitFamily.PACKAGES),
        ("Big Bags", "JB", UnitFamily.PACKAGES),
        ("m³", "MTQ", UnitFamily.VOLUME),
        # Turkish, German and Bulgarian tokens (Part 3 of the 2026-10-21 review)
        ("to", "TNE", UnitFamily.MASS),
        ("tn", "TNE", UnitFamily.MASS),
        ("кг", "KGM", UnitFamily.MASS),
        ("т", "TNE", UnitFamily.MASS),
        ("ADET", "PCE", UnitFamily.COUNT),
        ("Stück", "PCE", UnitFamily.COUNT),
        ("KOLİ", "CT", UnitFamily.PACKAGES),
        ("KAP", "PK", UnitFamily.PACKAGES),
        ("JUMBO BAG", "JB", UnitFamily.PACKAGES),
        ("rolls", "RO", UnitFamily.PACKAGES),
    ],
)
def test_aliases_map_to_code_and_family(token: str, code: str, family: UnitFamily) -> None:
    assert canonical_unit(token) == code
    assert unit_family(token) is family


def test_pieces_and_pallets_are_different_families() -> None:
    # The old declaration_lines.py grouped PCS with PALLETS; they must never compare.
    assert unit_family("pcs") is not unit_family("pallet")


# "MTS" is metric tons on a bulk invoice and metres on a fabric one: never guessed alone.
@pytest.mark.parametrize("token", ["13300.00KGS", "ABC-123", "", "MTS"])
def test_unknown_tokens_are_not_guessed(token: str) -> None:
    assert canonical_unit(token) is None
    assert unit_family(token) is UnitFamily.UNKNOWN


def test_to_kg_converts_mass_only() -> None:
    assert to_kg(Decimal("1.5"), "t") == Decimal("1500.0")
    assert to_kg(Decimal(500), "g") == Decimal("0.500")
    assert to_kg(Decimal(10), "pcs") is None
    assert to_kg(Decimal("1.226"), "т") == Decimal("1226.000")


@pytest.mark.parametrize(
    ("token", "dimension", "code"),
    [
        ("MTS", UnitFamily.MASS, "TNE"),
        ("mts.", UnitFamily.MASS, "TNE"),
        ("MTS", UnitFamily.LENGTH, "MTR"),
        ("MTS", UnitFamily.VOLUME, None),  # no reading on a field of another kind
        ("MT", UnitFamily.LENGTH, "TNE"),  # an unambiguous token keeps its own meaning
        ("KGS", None, "KGM"),
    ],
)
def test_a_two_way_token_is_read_by_the_field_it_is_on(
    token: str, dimension: UnitFamily | None, code: str | None
) -> None:
    assert canonical_unit(token, dimension) == code


def test_metres_are_length() -> None:
    assert canonical_unit("m") == "MTR"
    assert unit_family("metres") is UnitFamily.LENGTH
    assert unit_family("MTS", UnitFamily.MASS) is UnitFamily.MASS
    assert unit_family("MTS", UnitFamily.LENGTH) is UnitFamily.LENGTH


def test_to_kg_reads_mts_as_tonnes() -> None:
    assert to_kg(Decimal("23.375"), "MTS") == Decimal("23375.000")

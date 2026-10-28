"""Field-key registry: every header and line field the draft knows (ARCHITECTURE.md §6.2).

Observations use the same names as the draft: ``header.<name>`` for packet-level
values and ``row.<name>`` for goods-row values. A key outside this registry is
rejected when an observation is written.

``eucdm`` is the 12-digit EUCDM data element (docs/porting.md fixes applied:
declaration type is 11 01, the TARIC code is 18 09 058). ``None`` means not yet
verified, or not a declaration element (e.g. the invoiced unit).
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ValueKind(StrEnum):
    AMOUNT = "amount"  # Decimal, in the invoice currency
    MASS = "mass"  # Decimal kg
    QUANTITY = "quantity"  # Decimal, with a unit field next to it
    COUNT = "count"  # whole number, stored as Decimal
    TEXT = "text"
    PLACE = "place"  # a place name, without a trailing country
    CODE = "code"  # declaration codes, CN/TARIC codes, EORI
    CURRENCY = "currency"  # ISO 4217
    COUNTRY = "country"  # ISO 3166 alpha-2
    INCOTERM = "incoterm"
    UNIT = "unit"  # UN/ECE Rec. 20
    PACKAGE_KIND = "package_kind"  # CL017 / Rec. 21

    @property
    def is_numeric(self) -> bool:
        return self in {ValueKind.AMOUNT, ValueKind.MASS, ValueKind.QUANTITY, ValueKind.COUNT}


class Scope(StrEnum):
    HEADER = "header"
    LINE = "line"


class FieldSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    scope: Scope
    kind: ValueKind
    eucdm: str | None = None
    required_for_xml: bool = False

    @property
    def observation_key(self) -> str:
        return f"{'header' if self.scope is Scope.HEADER else 'row'}.{self.name}"


def _h(name: str, kind: ValueKind, eucdm: str | None = None, required: bool = False) -> FieldSpec:
    return FieldSpec(
        name=name, scope=Scope.HEADER, kind=kind, eucdm=eucdm, required_for_xml=required
    )


def _l(name: str, kind: ValueKind, eucdm: str | None = None, required: bool = False) -> FieldSpec:
    return FieldSpec(name=name, scope=Scope.LINE, kind=kind, eucdm=eucdm, required_for_xml=required)


HEADER_FIELDS: tuple[FieldSpec, ...] = (
    _h("declaration_type", ValueKind.CODE, "11 01 000 000", required=True),
    _h("additional_declaration_type", ValueKind.CODE, "11 02 000 000", required=True),
    _h("invoice_currency", ValueKind.CURRENCY, "14 05 000 000", required=True),
    _h("invoice_total", ValueKind.AMOUNT, "14 06 000 000", required=True),
    _h("incoterm", ValueKind.INCOTERM, "14 01 000 000"),  # delivery terms; verify sub-element
    _h("incoterm_place", ValueKind.PLACE),  # verify DE
    _h("gross_mass_kg", ValueKind.MASS, "18 04 000 000", required=True),
    _h("packages_count", ValueKind.COUNT, "18 06 004 000", required=True),
    _h("packages_kind", ValueKind.PACKAGE_KIND, "18 06 003 000"),
    _h("country_of_dispatch", ValueKind.COUNTRY, "16 06 000 000"),
    _h("exporter_name", ValueKind.TEXT),  # verify DE
    _h("importer_name", ValueKind.TEXT, "13 04 016 000"),
    _h("importer_eori", ValueKind.CODE, "13 04 017 000"),
    _h("declarant_eori", ValueKind.CODE, "13 05 017 000", required=True),
)

LINE_FIELDS: tuple[FieldSpec, ...] = (
    _l("description", ValueKind.TEXT, "18 05 000 000", required=True),
    _l("article_no", ValueKind.TEXT),
    _l("quantity", ValueKind.QUANTITY),
    _l("unit", ValueKind.UNIT),
    _l("amount", ValueKind.AMOUNT),  # item price; verify DE
    _l("net_mass_kg", ValueKind.MASS, "18 01 000 000", required=True),
    _l("gross_mass_kg", ValueKind.MASS, "18 04 000 000", required=True),
    _l("commodity_code", ValueKind.CODE, "18 09 058 000", required=True),
    _l("origin", ValueKind.COUNTRY, "16 08 000 000", required=True),
    _l("preference", ValueKind.CODE, "14 11 000 000"),  # e.g. 100 none, 300 tariff preference
    _l("packages_count", ValueKind.COUNT, "18 06 004 000"),
    _l("supplementary_units", ValueKind.QUANTITY, "18 02 000 000"),
)

_BY_OBSERVATION_KEY: dict[str, FieldSpec] = {
    spec.observation_key: spec for spec in (*HEADER_FIELDS, *LINE_FIELDS)
}
_HEADER: dict[str, FieldSpec] = {spec.name: spec for spec in HEADER_FIELDS}
_LINE: dict[str, FieldSpec] = {spec.name: spec for spec in LINE_FIELDS}


def spec_for_observation_key(field_key: str) -> FieldSpec | None:
    return _BY_OBSERVATION_KEY.get(field_key)


def header_spec(name: str) -> FieldSpec | None:
    return _HEADER.get(name)


def line_spec(name: str) -> FieldSpec | None:
    return _LINE.get(name)


# Invoice-level adjustments: observed, but not draft fields. Projection step 6 allocates them.
ADJUSTMENT_KEYS = frozenset({"adjustment.deduction", "adjustment.charge"})


# Key fields of supporting documents (tier 2, ARCHITECTURE.md §4.1): observed per document,
# used by checks, by origin (document.origin) and by the declaration's document list (M3).
DOCUMENT_KEYS = frozenset(
    {
        "document.number", "document.date", "document.issuer", "document.origin",
        "document.invoice_ref", "document.amount", "document.currency", "document.shipper",
        "document.consignee", "document.vat_rate", "document.origin_statement",
    }
)  # fmt: skip

# Service lines of a service invoice (transport, handling, storage ...): observed per row,
# classified into customs value, VAT base or neither by projection step 6 (draft/services.py).
SERVICE_KEYS = frozenset(
    {"service.description", "service.amount", "service.currency", "service.from_place",
     "service.to_place"}
)  # fmt: skip


# A mass printed in a unit the lexicon can't read ("1,226 Ztr") is kept as a fact under its
# field key plus this suffix: never a kilogram value, but shown to the user (MASS-04).
UNIT_UNREAD = ".unit_unread"


def unit_unread_key(field_key: str) -> str:
    return f"{field_key}{UNIT_UNREAD}"


def spec_for_unit_unread_key(field_key: str) -> FieldSpec | None:
    """The field an unread-unit observation would have filled; None for any other key."""
    if not field_key.endswith(UNIT_UNREAD):
        return None
    return spec_for_observation_key(field_key.removesuffix(UNIT_UNREAD))


# A second look at a read page (extract/second_look.py) that sees another value than the
# first reading is kept as a fact under the first one's key plus this suffix: never a
# candidate itself, compared with the first reading by the projection (READ-01).
SECOND_READING = ".second_reading"


def second_reading_key(field_key: str) -> str:
    return f"{field_key}{SECOND_READING}"


def first_reading_key(field_key: str) -> str | None:
    """The key a second reading checks; None for any other key."""
    return field_key.removesuffix(SECOND_READING) if field_key.endswith(SECOND_READING) else None


def is_registered(field_key: str) -> bool:
    field_key = first_reading_key(field_key) or field_key
    return (
        field_key in _BY_OBSERVATION_KEY
        or field_key in ADJUSTMENT_KEYS
        or field_key in DOCUMENT_KEYS
        or field_key in SERVICE_KEYS
    )

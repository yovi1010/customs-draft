"""A currency sign several currencies print ("$"), read from its own document's evidence.

Facts stay as printed; this reading is derived in the projection, by code, in this order:

1. The same document prints exactly one ISO code that uses the sign (a "Currency: CAD"
   field, a total in "USD"): that one.
2. Otherwise the country of the document's seller or issuer, when its currency uses the
   sign (a Mexican seller's "$" is MXN).
3. Otherwise the trade convention for the sign (core/currencies.py SIGN_CONVENTION: USD).

Readings 2 and 3 are inferences: the value they give is a candidate with low confidence,
so the field is shown as "check". Which currencies print a sign is data (SHARED_SIGNS).
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from docuai.core.countries import country_of_place
from docuai.core.currencies import (
    SHARED_SIGNS,
    SIGN_CONVENTION,
    country_currencies,
    currency_code,
    shared_sign,
)
from docuai.facts.observations import Observation

# Where a document prints a currency, and where it names its seller or issuer.
CURRENCY_KEYS = frozenset({"header.invoice_currency", "document.currency", "service.currency"})
ISSUER_KEYS = ("header.exporter_name", "document.issuer", "document.shipper")
INFERRED_CONFIDENCE = Decimal("0.50")  # below the check threshold: the user confirms it


class SignBasis(StrEnum):
    PRINTED = "printed"  # the document prints the code elsewhere
    ISSUER_COUNTRY = "issuer_country"
    CONVENTION = "convention"


class SignReading(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    basis: SignBasis

    @property
    def inferred(self) -> bool:
        return self.basis is not SignBasis.PRINTED


class CurrencySigns(BaseModel):
    """The reading of each shared sign on each document that prints one."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    readings: Mapping[str, Mapping[str, SignReading]] = {}  # document id -> sign -> reading

    def read(self, printed: str, document_id: str) -> SignReading | None:
        sign = shared_sign(printed)
        return None if sign is None else self.readings.get(document_id, {}).get(sign)

    def code(self, printed: str, document_id: str) -> str | None:
        """ISO code of a printed currency: read directly, else from its document's sign."""
        reading = self.read(printed, document_id)
        return currency_code(printed) or (reading.code if reading is not None else None)


def currency_signs(observations: Iterable[Observation]) -> CurrencySigns:
    codes: dict[str, set[str]] = {}
    signs: dict[str, set[str]] = {}
    countries: dict[str, str] = {}
    for observation in observations:
        document_id = observation.source.document_id
        if observation.field_key in CURRENCY_KEYS:
            if (code := currency_code(observation.raw_value)) is not None:
                codes.setdefault(document_id, set()).add(code)
            elif (sign := shared_sign(observation.raw_value)) is not None:
                signs.setdefault(document_id, set()).add(sign)
        elif observation.field_key in ISSUER_KEYS:
            country = country_of_place(observation.raw_value)
            if country is not None:
                countries.setdefault(document_id, country)
    readings: dict[str, dict[str, SignReading]] = {}
    for document_id, found in signs.items():
        for sign in sorted(found):
            reading = _read(sign, codes.get(document_id, set()), countries.get(document_id))
            if reading is not None:
                readings.setdefault(document_id, {})[sign] = reading
    return CurrencySigns(readings=readings)


def _read(sign: str, printed: set[str], country: str | None) -> SignReading | None:
    using = SHARED_SIGNS[sign]
    stated = sorted(printed & using)
    if len(stated) == 1:
        return SignReading(code=stated[0], basis=SignBasis.PRINTED)
    local = [code for code in country_currencies(country) if code in using] if country else []
    if local:
        return SignReading(code=local[0], basis=SignBasis.ISSUER_COUNTRY)
    convention = SIGN_CONVENTION.get(sign)
    return None if convention is None else SignReading(code=convention, basis=SignBasis.CONVENTION)

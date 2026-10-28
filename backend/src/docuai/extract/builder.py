"""Answers -> observations, shared by every extractor (code decides, the model perceives).

Checks each citation against its line (extract/citations.py), converts masses to kg
(the unit is only known here; a mass in a unit it can't read is kept under its key's
``.unit_unread`` twin, never as kg), and records the lineage of values code derives from
printed ones. Numbers are read per family: amounts with the separator the amounts settle,
quantities and masses with the one they settle (an invoice may print "18,240.00 USD" and
"22.000,50 KG"). A number that reads two ways ("22.000") in a family nothing settles is read
with the document's separator, with low confidence, and flagged for NUM-01. A citation to a
line that doesn't exist is dropped and reported; one that doesn't match its line is kept with
low confidence.
"""

from collections.abc import Callable, Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.core.numbers import (
    DecimalSeparator,
    ExactCustomsNumber,
    document_separator,
    reads_two_ways,
    settled_separator,
)
from docuai.core.units import UnitFamily, to_kg, unit_family
from docuai.draft.field_keys import is_registered, unit_unread_key
from docuai.extract.citations import Citation, cite
from docuai.extract.evidence import DocumentPages, Evidence
from docuai.extract.schemas.cited import CitedAmount, CitedQuantity, Value
from docuai.facts.observations import (
    ExtractionSourceRowIdentity,
    Observation,
    ObservationDerivation,
    ObservationSource,
    build_extraction_source_row_id,
)
from docuai.llm.client import CallTrace

MASS_KEYS = {"header.gross_mass_kg", "row.net_mass_kg", "row.gross_mass_kg"}
ONLY_ROW = "total_of_its_only_row"
TWO_WAYS_CONFIDENCE = Decimal("0.50")  # a number nothing in its family settles: check it

# Document-level values a row takes when it prints none itself: (row key, operation).
type RowDefault = tuple[Observation, str]


class ExtractionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    observations: tuple[Observation, ...]
    decimal_separator: DecimalSeparator | None
    extractor_version: str
    trace: CallTrace
    problems: tuple[str, ...]  # e.g. citations to lines that don't exist


class Separators(BaseModel):
    """Decimal separators per value family. ``amounts`` and ``quantities`` are what each
    family's own numbers settle (None when nothing does); ``document`` is the fallback, and
    what the projection reads amounts with."""

    model_config = ConfigDict(frozen=True)

    document: DecimalSeparator | None
    amounts: DecimalSeparator | None = None
    quantities: DecimalSeparator | None = None

    @classmethod
    def of(cls, answer: BaseModel, stated: DecimalSeparator | None) -> "Separators":
        amounts = printed_numbers(answer, CitedAmount)
        quantities = printed_numbers(answer, CitedQuantity)
        settled = settled_separator(amounts)
        return cls(
            document=settled or document_separator([*amounts, *quantities], stated),
            amounts=settled,
            quantities=settled_separator(quantities),
        )


def printed_numbers(
    answer: BaseModel, family: type[CitedQuantity] | type[CitedAmount]
) -> list[str]:
    """Every number of one family (quantities or amounts) the answer cites."""
    found: list[str] = []
    for _, value in answer:
        for item in value if isinstance(value, list | tuple) else (value,):
            if isinstance(item, family):
                found.append(item.value)
            elif isinstance(item, BaseModel) and not isinstance(item, CitedQuantity | CitedAmount):
                found.extend(printed_numbers(item, family))
    return found


class ObservationBuilder:
    def __init__(
        self,
        document: DocumentPages,
        evidence: Evidence,
        separators: Separators,
        *,
        extractor: str,
        version: str,
        config: str,
    ) -> None:
        self.document = document
        self.evidence = evidence
        self.separators = separators
        self.extractor = extractor
        self.version = version
        self.config = config
        self.observations: list[Observation] = []
        self.problems: list[str] = []

    def add(
        self,
        key: str,
        cited: Value,
        row_id: str | None = None,
        emit: bool = True,
        reading: str | None = None,
    ) -> Observation | None:
        """``reading``: the model's reading of the printed value (a service kind, a country),
        kept as the normalised value next to the printed one."""
        if cited is None or not is_registered(key):
            return None
        citation = cite(self.evidence, cited.line, cited.value)
        if citation is None:
            self.problems.append(f"{key}: cited line {cited.line} does not exist")
            return None
        normalized, confidence = self._normalize(key, cited, citation)
        normalized = reading if reading is not None else normalized
        two_ways = self._reads_two_ways(cited)
        if two_ways:
            confidence = min(confidence, TWO_WAYS_CONFIDENCE)
        raw = cited.value
        if isinstance(cited, CitedQuantity) and cited.unit and self._unit_unread(key, cited):
            # Never kilograms: kept as printed, with its unit, and shown to the user (MASS-04).
            key, raw = unit_unread_key(key), f"{cited.value} {cited.unit}"
        observation = self._observation(
            key, raw, normalized, confidence, citation, row_id, two_ways
        )
        if emit:
            self.observations.append(observation)
        if isinstance(cited, CitedQuantity) and cited.unit and key == "row.quantity":
            unit_citation = self._cite_unit(key, cited)
            if unit_citation is not None:
                self.observations.append(
                    self._observation(
                        "row.unit",
                        cited.unit,
                        None,
                        unit_citation.confidence,
                        unit_citation,
                        row_id,
                    )
                )
        return observation

    def defaults(self, rows: int, table: Sequence[tuple[str, Value, str]]) -> list[RowDefault]:
        """Parents for (row key, document value, operation); ONLY_ROW ones need one row."""
        found: list[RowDefault] = []
        for key, value, operation in table:
            if operation == ONLY_ROW and rows != 1:
                continue
            parent = self.add(key, value, row_id=None, emit=False)
            if parent is not None:
                found.append((parent, operation))
        return found

    def add_row[R](
        self,
        row: R,
        lines: list[str],
        fields: Sequence[tuple[str, Callable[[R], Value]]],
        quantity: CitedQuantity | None,
        defaults: Sequence[RowDefault],
    ) -> None:
        row_id = self.row_id(lines)
        if row_id is None:
            self.problems.append(f"row at {lines[:1]}: no existing line cited")
            return
        start = len(self.observations)
        for key, read in fields:
            self.add(key, read(row), row_id=row_id)
        printed = {o.field_key for o in self.observations[start:]}
        # A quantity in a mass unit is the row's net mass (row data before document totals),
        # in a unit that is a mass on its own: "MTS" on a quantity may be metres.
        unit = quantity.unit if quantity else None
        if "row.net_mass_kg" not in printed and (not unit or unit_family(unit) is UnitFamily.MASS):
            mass = self.add("row.net_mass_kg", quantity, row_id=row_id, emit=False)
            if mass is not None and mass.normalized_value is not None:
                self.derive(mass, row_id, "row_quantity_in_mass_unit")
                printed.add("row.net_mass_kg")
        # A quantity counted in packages (bags, pallets...) is the row's package count.
        if (
            "row.packages_count" not in printed
            and unit
            and unit_family(unit) is UnitFamily.PACKAGES
        ):
            count = self.add("row.packages_count", quantity, row_id=row_id, emit=False)
            if count is not None:
                self.derive(count, row_id, "row_quantity_in_packages")
                printed.add("row.packages_count")
        for parent, operation in defaults:
            if parent.field_key not in printed:
                self.derive(parent, row_id, operation)

    def derive(self, parent: Observation, row_id: str, operation: str) -> None:
        self.observations.append(
            Observation.create(
                source=parent.source,
                field_key=parent.field_key,
                row_id=row_id,
                raw_value=parent.raw_value,
                normalized_value=parent.normalized_value,
                confidence=parent.confidence,
                verified=parent.verified,
                ambiguous_number=parent.ambiguous_number,
                extractor=self.extractor,
                extractor_version=self.version,
                config_sha256=self.config,
                derivation=ObservationDerivation(
                    parent_observation_ids=(parent.observation_id,),
                    operation=operation,
                    version="1",
                ),
            )
        )

    def row_id(self, lines: list[str]) -> str | None:
        for short in lines:
            line = self.evidence.lines.get(short)
            if line is not None:
                return build_extraction_source_row_id(
                    ExtractionSourceRowIdentity(
                        document_id=self.document.document_id,
                        page_number=self.evidence.page_numbers[short],
                        line_number=int(line.line_id.rsplit(":L", 1)[1]),
                    )
                )
        return None

    def result(self, trace: CallTrace) -> ExtractionResult:
        return ExtractionResult(
            observations=tuple(self.observations),
            decimal_separator=self.separators.document,
            extractor_version=self.version,
            trace=trace,
            problems=tuple(self.problems),
        )

    def _cite_unit(self, key: str, cited: CitedQuantity) -> Citation | None:
        """The unit on its own line: next to the number, or in its column heading."""
        if not cited.unit:
            return None
        line = cited.unit_line or cited.line
        citation = cite(self.evidence, line, cited.unit)
        problem = f"{key}: cited unit line {line} does not exist"
        if citation is None and problem not in self.problems:
            self.problems.append(problem)
        return citation

    def _unit_unread(self, key: str, cited: CitedQuantity) -> bool:
        """A mass whose printed unit is not a mass unit we know, or is cited on no line."""
        if key not in MASS_KEYS:
            return False
        line = cited.unit_line or cited.line
        return (
            unit_family(cited.unit or "", UnitFamily.MASS) is not UnitFamily.MASS
            or line not in self.evidence.lines
        )

    def _normalize(self, key: str, cited: Value, citation: Citation) -> tuple[str | None, Decimal]:
        """Quantities are read here with their family's separator, and masses become kg,
        because the unit is only known at extraction. Amounts are read in the projection."""
        confidence = citation.confidence
        if not isinstance(cited, CitedQuantity):
            return None, confidence
        unit = cited.unit if key in MASS_KEYS else None
        if unit:
            unit_citation = self._cite_unit(key, cited)
            if unit_citation is None or unit_family(unit, UnitFamily.MASS) is not UnitFamily.MASS:
                return None, min(confidence, Decimal("0.50"))
            confidence = min(confidence, unit_citation.confidence)
        try:
            number = self._quantity(cited.value)
        except ValueError:
            return None, min(confidence, Decimal("0.50")) if unit else confidence
        if number is None:
            return None, confidence
        if not unit:  # a count, or a mass whose unit isn't printed: as printed, in kg
            return format(number, "f"), confidence
        kg = to_kg(number, unit)
        return (format(kg.normalize(), "f") if kg is not None else None), confidence

    def _quantity(self, text: str) -> Decimal | None:
        """With the quantities' separator (else the document's); a number that doesn't fit
        it but reads only one way on its own is read that way. Raises on a non-number."""
        separator = self.separators.quantities or self.separators.document
        value = ExactCustomsNumber.parse(text, decimal_separator=separator).value
        if value is None and separator is not None:
            value = ExactCustomsNumber.parse(text, decimal_separator=None).value
        return value

    def _reads_two_ways(self, cited: Value) -> bool:
        """A single group of three ("22.000") in a family whose numbers settle nothing."""
        if isinstance(cited, CitedQuantity):
            settled = self.separators.quantities
        elif isinstance(cited, CitedAmount):
            settled = self.separators.amounts
        else:
            return False
        return settled is None and reads_two_ways(cited.value)

    def _observation(
        self,
        key: str,
        raw: str,
        normalized: str | None,
        confidence: Decimal,
        citation: Citation,
        row_id: str | None,
        ambiguous_number: bool = False,
    ) -> Observation:
        line = citation.line
        return Observation.create(
            source=ObservationSource(
                file_id=self.document.file_id,
                file_sha256=self.document.file_sha256,
                document_id=self.document.document_id,
                page_id=line.page_id,
                page_number=citation.page_number,
                line_ids=(line.line_id,),
                character_span=citation.span,
                source_text_length=max(len(line.text), citation.span[1]),
                polygon=citation.polygon or None,
            ),
            field_key=key,
            row_id=row_id,
            raw_value=raw,
            normalized_value=normalized,
            confidence=confidence,
            verified=citation.verified,
            ambiguous_number=ambiguous_number,
            extractor=self.extractor,
            extractor_version=self.version,
            config_sha256=self.config,
        )

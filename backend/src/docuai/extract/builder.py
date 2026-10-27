"""Answers -> observations, shared by every extractor (code decides, the model perceives).

Checks each citation against its line (extract/citations.py), converts masses to kg
(the unit is only known here; a mass in a unit it can't read is kept under its key's
``.unit_unread`` twin, never as kg), and records the lineage of values code derives from
printed ones. A citation to a line that doesn't exist is dropped and reported; one that
doesn't match its line is kept with low confidence.
"""

from collections.abc import Callable, Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.core.numbers import DecimalSeparator, ExactCustomsNumber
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

# Document-level values a row takes when it prints none itself: (row key, operation).
type RowDefault = tuple[Observation, str]


class ExtractionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    observations: tuple[Observation, ...]
    decimal_separator: DecimalSeparator | None
    extractor_version: str
    trace: CallTrace
    problems: tuple[str, ...]  # e.g. citations to lines that don't exist


def printed_numbers(answer: BaseModel) -> list[str]:
    """Every number the answer cites (quantities and amounts), for document_separator()."""
    found: list[str] = []
    for _, value in answer:
        for item in value if isinstance(value, list | tuple) else (value,):
            if isinstance(item, CitedQuantity | CitedAmount):
                found.append(item.value)
            elif isinstance(item, BaseModel):
                found.extend(printed_numbers(item))
    return found


class ObservationBuilder:
    def __init__(
        self,
        document: DocumentPages,
        evidence: Evidence,
        separator: DecimalSeparator | None,
        *,
        extractor: str,
        version: str,
        config: str,
    ) -> None:
        self.document = document
        self.evidence = evidence
        self.separator = separator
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
        raw = cited.value
        if isinstance(cited, CitedQuantity) and cited.unit and self._unit_unread(key, cited):
            # Never kilograms: kept as printed, with its unit, and shown to the user (MASS-04).
            key, raw = unit_unread_key(key), f"{cited.value} {cited.unit}"
        observation = self._observation(key, raw, normalized, confidence, citation, row_id)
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
        # A quantity in a mass unit is the row's net mass (row data before document totals).
        if "row.net_mass_kg" not in printed:
            mass = self.add("row.net_mass_kg", quantity, row_id=row_id, emit=False)
            if mass is not None and mass.normalized_value is not None:
                self.derive(mass, row_id, "row_quantity_in_mass_unit")
                printed.add("row.net_mass_kg")
        # A quantity counted in packages (bags, pallets...) is the row's package count.
        unit = quantity.unit if quantity else None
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

    def result(self, separator: DecimalSeparator | None, trace: CallTrace) -> ExtractionResult:
        return ExtractionResult(
            observations=tuple(self.observations),
            decimal_separator=separator,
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
            unit_family(cited.unit or "") is not UnitFamily.MASS or line not in self.evidence.lines
        )

    def _normalize(self, key: str, cited: Value, citation: Citation) -> tuple[str | None, Decimal]:
        """Masses become kg here, because the unit is only known at extraction."""
        confidence = citation.confidence
        if key not in MASS_KEYS or not isinstance(cited, CitedQuantity) or not cited.unit:
            return None, confidence
        unit_citation = self._cite_unit(key, cited)
        if unit_citation is None or unit_family(cited.unit) is not UnitFamily.MASS:
            return None, min(confidence, Decimal("0.50"))
        confidence = min(confidence, unit_citation.confidence)
        try:
            number = ExactCustomsNumber.parse(cited.value, decimal_separator=self.separator)
        except ValueError:
            return None, min(confidence, Decimal("0.50"))
        kg = to_kg(number.value, cited.unit) if number.value is not None else None
        return (format(kg.normalize(), "f") if kg is not None else None), confidence

    def _observation(
        self,
        key: str,
        raw: str,
        normalized: str | None,
        confidence: Decimal,
        citation: Citation,
        row_id: str | None,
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
            extractor=self.extractor,
            extractor_version=self.version,
            config_sha256=self.config,
        )

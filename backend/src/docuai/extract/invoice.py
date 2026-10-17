"""Invoice extraction: one structured LLM call, citation-checked, turned into observations.

The model perceives (printed values + line ids); this code decides: which registry field
a value feeds, unit conversion to kg, and the lineage of derived values. A citation to a
line that doesn't exist is dropped and reported; one that doesn't match its line is kept
with low confidence (extract/citations.py).
"""

from collections.abc import Callable
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.core.ids import stable_sha256
from docuai.core.numbers import DecimalSeparator, ExactCustomsNumber
from docuai.core.units import UnitFamily, to_kg, unit_family
from docuai.draft.field_keys import is_registered
from docuai.extract.citations import Citation, cite
from docuai.extract.evidence import DocumentPages, Evidence, build_evidence
from docuai.extract.schemas.invoice import (
    Cited,
    CitedAmount,
    CitedQuantity,
    InvoiceAdjustment,
    InvoiceExtraction,
    InvoiceHeader,
    InvoiceRow,
)
from docuai.facts.observations import (
    ExtractionSourceRowIdentity,
    Observation,
    ObservationDerivation,
    ObservationSource,
    build_extraction_source_row_id,
)
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

PROMPT = "extract_invoice.v2"
EXTRACTOR = "extract_invoice"
PARAMS = GenerationParams(max_output_tokens=32000)

type Value = Cited | CitedQuantity | CitedAmount | None

# Which answer field feeds which registry key: typed accessors, no name-based lookups.
HEADER_FIELDS: tuple[tuple[str, Callable[[InvoiceHeader], Value]], ...] = (
    ("header.invoice_currency", lambda h: h.currency),
    ("header.invoice_total", lambda h: h.total_amount),
    ("header.incoterm", lambda h: h.incoterm),
    ("header.incoterm_place", lambda h: h.incoterm_place),
    ("header.gross_mass_kg", lambda h: h.gross_mass),
    ("header.packages_count", lambda h: h.packages_count),
    ("header.packages_kind", lambda h: h.packages_kind),
)
ROW_FIELDS: tuple[tuple[str, Callable[[InvoiceRow], Value]], ...] = (
    ("row.description", lambda r: r.description),
    ("row.article_no", lambda r: r.article_no),
    ("row.quantity", lambda r: r.quantity),
    ("row.amount", lambda r: r.amount),
    ("row.net_mass_kg", lambda r: r.net_mass),
    ("row.gross_mass_kg", lambda r: r.gross_mass),
    ("row.commodity_code", lambda r: r.commodity_code),
    ("row.origin", lambda r: r.origin),
    ("row.packages_count", lambda r: r.packages_count),
)
MASS_KEYS = {"header.gross_mass_kg", "row.net_mass_kg", "row.gross_mass_kg"}

# Invoice-level values a row takes when it prints none itself, with lineage (code decides).
# Origin applies to every row; totals describe a row only when it is the invoice's only one.
ROW_DEFAULTS: tuple[tuple[str, Callable[[InvoiceHeader], Value], str], ...] = (
    ("row.origin", lambda h: h.country_of_origin, "invoice_origin_applies_to_rows"),
    ("row.gross_mass_kg", lambda h: h.gross_mass, "invoice_total_of_its_only_row"),
    ("row.net_mass_kg", lambda h: h.net_mass, "invoice_total_of_its_only_row"),
    ("row.packages_count", lambda h: h.packages_count, "invoice_total_of_its_only_row"),
)
ONLY_ROW = "invoice_total_of_its_only_row"


class InvoiceResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    observations: tuple[Observation, ...]
    decimal_separator: DecimalSeparator | None
    extractor_version: str
    trace: CallTrace
    problems: tuple[str, ...]  # e.g. citations to lines that don't exist


def extractor_version(model: str) -> tuple[str, str]:
    """(version label, config hash): changes whenever the prompt, schema or model changes."""
    prompt = load_prompt(PROMPT)
    config = stable_sha256(
        {
            "prompt": prompt.sha256,
            "schema": schema_hash(strict_schema(InvoiceExtraction)),
            "model": model,
        }
    )
    return f"{PROMPT}:{config[:12]}", config


async def extract_invoice(document: DocumentPages, client: LlmClient, model: str) -> InvoiceResult:
    evidence = build_evidence(document)
    prompt = load_prompt(PROMPT)
    answer, trace = await client.structured(
        model=model,
        system=prompt.text,
        user=(TextPart(text=f"BEGIN_DOCUMENT\n{evidence.text}\nEND_DOCUMENT"),),
        response_model=InvoiceExtraction,
        params=PARAMS,
    )
    version, config = extractor_version(model)
    builder = _Builder(document, evidence, answer.decimal_separator, version, config)
    for key, read in HEADER_FIELDS:
        builder.add(key, read(answer.header))
    defaults: list[tuple[Observation, str]] = []
    for key, read, operation in ROW_DEFAULTS:
        if operation == ONLY_ROW and len(answer.rows) != 1:
            continue
        parent = builder.add(key, read(answer.header), row_id=None, emit=False)
        if parent is not None:
            defaults.append((parent, operation))
    for row in answer.rows:
        builder.add_row(row, defaults)
    for adjustment in answer.adjustments:
        builder.add_adjustment(adjustment)
    return InvoiceResult(
        observations=tuple(builder.observations),
        decimal_separator=answer.decimal_separator,
        extractor_version=version,
        trace=trace,
        problems=tuple(builder.problems),
    )


class _Builder:
    def __init__(
        self,
        document: DocumentPages,
        evidence: Evidence,
        separator: DecimalSeparator | None,
        version: str,
        config: str,
    ) -> None:
        self.document = document
        self.evidence = evidence
        self.separator = separator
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
    ) -> Observation | None:
        if cited is None or not is_registered(key):
            return None
        citation = cite(self.evidence, cited.line, cited.value)
        if citation is None:
            self.problems.append(f"{key}: cited line {cited.line} does not exist")
            return None
        normalized, confidence = self._normalize(key, cited, citation)
        observation = self._observation(key, cited.value, normalized, confidence, citation, row_id)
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

    def add_row(self, row: InvoiceRow, defaults: list[tuple[Observation, str]]) -> None:
        row_id = self._row_id([*row.lines, row.description.line])
        if row_id is None:
            self.problems.append(f"row {row.description.value!r}: no existing line cited")
            return
        start = len(self.observations)
        for key, read in ROW_FIELDS:
            self.add(key, read(row), row_id=row_id)
        printed = {o.field_key for o in self.observations[start:]}
        # A quantity in a mass unit is the row's net mass (row data before invoice totals).
        if "row.net_mass_kg" not in printed:
            mass = self.add("row.net_mass_kg", row.quantity, row_id=row_id, emit=False)
            if mass is not None and mass.normalized_value is not None:
                self._derive(mass, row_id, "row_quantity_in_mass_unit")
                printed.add("row.net_mass_kg")
        # A quantity counted in packages (bags, pallets...) is the row's package count.
        unit = row.quantity.unit if row.quantity else None
        if (
            "row.packages_count" not in printed
            and unit
            and unit_family(unit) is UnitFamily.PACKAGES
        ):
            count = self.add("row.packages_count", row.quantity, row_id=row_id, emit=False)
            if count is not None:
                self._derive(count, row_id, "row_quantity_in_packages")
                printed.add("row.packages_count")
        for parent, operation in defaults:
            if parent.field_key not in printed:
                self._derive(parent, row_id, operation)

    def _derive(self, parent: Observation, row_id: str, operation: str) -> None:
        self.observations.append(
            Observation.create(
                source=parent.source,
                field_key=parent.field_key,
                row_id=row_id,
                raw_value=parent.raw_value,
                normalized_value=parent.normalized_value,
                confidence=parent.confidence,
                extractor=EXTRACTOR,
                extractor_version=self.version,
                config_sha256=self.config,
                derivation=ObservationDerivation(
                    parent_observation_ids=(parent.observation_id,),
                    operation=operation,
                    version="1",
                ),
            )
        )

    def add_adjustment(self, adjustment: InvoiceAdjustment) -> None:
        """Recorded as printed; projection step 6 allocates it to lines (code decides)."""
        row_id = self._row_id([adjustment.amount.line, adjustment.label.line])
        if row_id is None:
            self.problems.append(f"adjustment {adjustment.label.value!r}: no existing line cited")
            return
        self.add(f"adjustment.{adjustment.kind}", adjustment.amount, row_id=row_id)

    def _row_id(self, lines: list[str]) -> str | None:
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

    def _normalize(
        self, key: str, cited: Cited | CitedQuantity | CitedAmount, citation: Citation
    ) -> tuple[str | None, Decimal]:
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
            extractor=EXTRACTOR,
            extractor_version=self.version,
            config_sha256=self.config,
        )

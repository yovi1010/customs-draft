"""Invoice extraction: one structured LLM call, citation-checked, turned into observations.

The model perceives (printed values + line ids); extract/builder.py decides which registry
field a value feeds, converts masses to kg and records the lineage of derived values.
"""

from collections.abc import Callable

from docuai.core.ids import stable_sha256
from docuai.core.numbers import document_separator
from docuai.extract.builder import ONLY_ROW, ExtractionResult, ObservationBuilder, printed_numbers
from docuai.extract.evidence import DocumentPages, build_evidence
from docuai.extract.schemas.cited import Value
from docuai.extract.schemas.invoice import (
    InvoiceAdjustment,
    InvoiceExtraction,
    InvoiceHeader,
    InvoiceRow,
)
from docuai.llm.client import LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

PROMPT = "extract_invoice.v3"
EXTRACTOR = "extract_invoice"
PARAMS = GenerationParams(max_output_tokens=32000)

# Which answer field feeds which registry key: typed accessors, no name-based lookups.
HEADER_FIELDS: tuple[tuple[str, Callable[[InvoiceHeader], Value]], ...] = (
    ("header.invoice_currency", lambda h: h.currency),
    ("header.invoice_total", lambda h: h.total_amount),
    ("header.incoterm", lambda h: h.incoterm),
    ("header.incoterm_place", lambda h: h.incoterm_place),
    ("header.gross_mass_kg", lambda h: h.gross_mass),
    ("header.packages_count", lambda h: h.packages_count),
    ("header.packages_kind", lambda h: h.packages_kind),
    ("header.exporter_name", lambda h: h.seller_name),
    ("header.importer_name", lambda h: h.buyer_name),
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


def _row_defaults(header: InvoiceHeader) -> tuple[tuple[str, Value, str], ...]:
    """Invoice values a row takes when it prints none: origin always, totals for one row."""
    return (
        ("row.origin", header.country_of_origin, "invoice_origin_applies_to_rows"),
        ("row.gross_mass_kg", header.gross_mass, ONLY_ROW),
        ("row.net_mass_kg", header.net_mass, ONLY_ROW),
        ("row.packages_count", header.packages_count, ONLY_ROW),
    )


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


async def extract_invoice(
    document: DocumentPages, client: LlmClient, model: str
) -> ExtractionResult:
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
    separator = document_separator(printed_numbers(answer), answer.decimal_separator)
    builder = ObservationBuilder(
        document, evidence, separator,
        extractor=EXTRACTOR, version=version, config=config,
    )  # fmt: skip
    for key, read in HEADER_FIELDS:
        builder.add(key, read(answer.header))
    # The invoice's own reference: it is the reference of an origin statement printed on it.
    builder.add("document.number", answer.header.invoice_number)
    builder.add("document.date", answer.header.invoice_date)
    builder.add("document.origin_statement", answer.header.origin_statement)
    defaults = builder.defaults(len(answer.rows), _row_defaults(answer.header))
    for row in answer.rows:
        lines = [*row.lines, row.description.line]
        builder.add_row(row, lines, ROW_FIELDS, row.quantity, defaults)
    for adjustment in answer.adjustments:
        _add_adjustment(builder, adjustment)
    return builder.result(separator, trace)


def _add_adjustment(builder: ObservationBuilder, adjustment: InvoiceAdjustment) -> None:
    """Recorded as printed; projection step 6 allocates it to lines (code decides)."""
    row_id = builder.row_id([adjustment.amount.line, adjustment.label.line])
    if row_id is None:
        builder.problems.append(f"adjustment {adjustment.label.value!r}: no existing line cited")
        return
    builder.add(f"adjustment.{adjustment.kind}", adjustment.amount, row_id=row_id)

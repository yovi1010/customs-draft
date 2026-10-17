"""Packing-list extraction: shipment totals and goods rows with weights and packages.

Same path as the invoice (extract/builder.py): the model perceives, code decides. Its
rows become goods-line values once projection step 3 matches them to invoice rows.
"""

from collections.abc import Callable

from docuai.core.ids import stable_sha256
from docuai.core.numbers import document_separator
from docuai.extract.builder import ONLY_ROW, ExtractionResult, ObservationBuilder, printed_numbers
from docuai.extract.evidence import DocumentPages, build_evidence
from docuai.extract.schemas.cited import Value
from docuai.extract.schemas.packing_list import (
    PackingListExtraction,
    PackingListHeader,
    PackingListRow,
)
from docuai.llm.client import LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

PROMPT = "extract_packing_list.v1"
EXTRACTOR = "extract_packing_list"
PARAMS = GenerationParams(max_output_tokens=32000)

HEADER_FIELDS: tuple[tuple[str, Callable[[PackingListHeader], Value]], ...] = (
    ("header.gross_mass_kg", lambda h: h.gross_mass),
    ("header.packages_count", lambda h: h.packages_count),
    ("header.packages_kind", lambda h: h.packages_kind),
)
ROW_FIELDS: tuple[tuple[str, Callable[[PackingListRow], Value]], ...] = (
    ("row.description", lambda r: r.description),
    ("row.article_no", lambda r: r.article_no),
    ("row.quantity", lambda r: r.quantity),
    ("row.net_mass_kg", lambda r: r.net_mass),
    ("row.gross_mass_kg", lambda r: r.gross_mass),
    ("row.packages_count", lambda r: r.packages_count),
)


def extractor_version(model: str) -> tuple[str, str]:
    prompt = load_prompt(PROMPT)
    config = stable_sha256(
        {
            "prompt": prompt.sha256,
            "schema": schema_hash(strict_schema(PackingListExtraction)),
            "model": model,
        }
    )
    return f"{PROMPT}:{config[:12]}", config


async def extract_packing_list(
    document: DocumentPages, client: LlmClient, model: str
) -> ExtractionResult:
    evidence = build_evidence(document)
    prompt = load_prompt(PROMPT)
    answer, trace = await client.structured(
        model=model,
        system=prompt.text,
        user=(TextPart(text=f"BEGIN_DOCUMENT\n{evidence.text}\nEND_DOCUMENT"),),
        response_model=PackingListExtraction,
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
    header = answer.header
    defaults = builder.defaults(
        len(answer.rows),
        (
            ("row.gross_mass_kg", header.gross_mass, ONLY_ROW),
            ("row.net_mass_kg", header.net_mass, ONLY_ROW),
            ("row.packages_count", header.packages_count, ONLY_ROW),
        ),
    )
    for row in answer.rows:
        lines = [*row.lines, row.description.line]
        builder.add_row(row, lines, ROW_FIELDS, row.quantity, defaults)
    return builder.result(separator, trace)

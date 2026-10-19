"""Service invoices (freight, forwarding, port, storage ...): each service line as printed.

Same path as the other extractors (extract/builder.py). A line's description carries the
kind of service the model named, and each place the country the model read for it, as
the normalised value next to the printed text. Whether a line goes into the customs
value, the VAT base or neither is decided in code (draft/services.py), never here.
"""

from docuai.core.countries import is_country_code
from docuai.core.ids import stable_sha256
from docuai.core.numbers import document_separator
from docuai.extract.builder import ExtractionResult, ObservationBuilder, printed_numbers
from docuai.extract.evidence import DocumentPages, build_evidence
from docuai.extract.schemas.cited import Cited
from docuai.extract.schemas.services import ServiceLine, ServicesExtraction
from docuai.llm.client import LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

PROMPT = "extract_services.v1"
EXTRACTOR = "extract_services"
PARAMS = GenerationParams(max_output_tokens=8000)


def extractor_version(model: str) -> tuple[str, str]:
    prompt = load_prompt(PROMPT)
    config = stable_sha256(
        {
            "prompt": prompt.sha256,
            "schema": schema_hash(strict_schema(ServicesExtraction)),
            "model": model,
        }
    )
    return f"{PROMPT}:{config[:12]}", config


async def extract_services(
    document: DocumentPages, client: LlmClient, model: str
) -> ExtractionResult:
    evidence = build_evidence(document)
    prompt = load_prompt(PROMPT)
    answer, trace = await client.structured(
        model=model,
        system=prompt.text,
        user=(TextPart(text=f"BEGIN_DOCUMENT\n{evidence.text}\nEND_DOCUMENT"),),
        response_model=ServicesExtraction,
        params=PARAMS,
    )
    version, config = extractor_version(model)
    separator = document_separator(printed_numbers(answer), answer.decimal_separator)
    builder = ObservationBuilder(
        document, evidence, separator,
        extractor=EXTRACTOR, version=version, config=config,
    )  # fmt: skip
    builder.add("document.number", answer.document_number)
    builder.add("document.date", answer.document_date)
    builder.add("document.issuer", answer.issuer)
    builder.add("document.amount", answer.total_amount)
    if answer.total_amount is not None and answer.total_amount.currency:
        total = answer.total_amount
        builder.add("document.currency", Cited(value=total.currency or "", line=total.line))
    builder.add("document.vat_rate", answer.vat_rate)
    for line in answer.services:
        _add_line(builder, line)
    return builder.result(separator, trace)


def _add_line(builder: ObservationBuilder, line: ServiceLine) -> None:
    row_id = builder.row_id([*line.lines, line.description.line])
    if row_id is None:
        builder.problems.append(f"service at {line.lines[:1]}: no existing line cited")
        return
    builder.add("service.description", line.description, row_id, reading=line.kind)
    builder.add("service.amount", line.amount, row_id)
    if line.amount is not None and line.amount.currency:
        currency = Cited(value=line.amount.currency, line=line.amount.line)
        builder.add("service.currency", currency, row_id)
    builder.add("service.from_place", line.from_place, row_id, reading=_country(line.from_country))
    builder.add("service.to_place", line.to_place, row_id, reading=_country(line.to_country))


def _country(code: str) -> str | None:
    """The model's country for a place, when it is a country code at all."""
    stripped = code.strip().upper()
    return stripped if len(stripped) == 2 and is_country_code(stripped) else None

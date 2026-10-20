"""Tier-2 extraction: key fields of supporting documents (ARCHITECTURE.md §4.1).

One extractor for every tier-2 type the registry names: certificates of origin, EUR.1,
A.TR, freight and insurance invoices, transit documents … Number, date, issuer and the
invoices covered feed the declaration's document list (M3) and the checks; an origin
feeds the goods lines (draft/slots.py, precedence group "origin"), and so does a goods
entry's commodity code where the line's invoice prints none (group "commodity_code");
masses and package counts are lower-ranked candidates for the cross-document checks.
"""

from collections.abc import Callable

from docuai.core.ids import stable_sha256
from docuai.core.numbers import document_separator
from docuai.extract.builder import ExtractionResult, ObservationBuilder, printed_numbers
from docuai.extract.evidence import DocumentPages, build_evidence
from docuai.extract.schemas.cited import Cited, Value
from docuai.extract.schemas.key_fields import KeyFieldsExtraction, KeyFieldsGoods
from docuai.llm.client import LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

PROMPT = "extract_key_fields.v2"
EXTRACTOR = "extract_key_fields"
PARAMS = GenerationParams(max_output_tokens=16000)

GOODS_FIELDS: tuple[tuple[str, Callable[[KeyFieldsGoods], Value]], ...] = (
    ("row.description", lambda g: g.description),
    ("row.origin", lambda g: g.origin),
    ("row.commodity_code", lambda g: g.commodity_code),
)


def extractor_version(model: str) -> tuple[str, str]:
    prompt = load_prompt(PROMPT)
    config = stable_sha256(
        {
            "prompt": prompt.sha256,
            "schema": schema_hash(strict_schema(KeyFieldsExtraction)),
            "model": model,
        }
    )
    return f"{PROMPT}:{config[:12]}", config


async def extract_key_fields(
    document: DocumentPages, client: LlmClient, model: str
) -> ExtractionResult:
    evidence = build_evidence(document)
    prompt = load_prompt(PROMPT)
    answer, trace = await client.structured(
        model=model,
        system=prompt.text,
        user=(TextPart(text=f"BEGIN_DOCUMENT\n{evidence.text}\nEND_DOCUMENT"),),
        response_model=KeyFieldsExtraction,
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
    builder.add("document.amount", answer.amount)
    if answer.amount is not None and answer.amount.currency:
        currency = Cited(value=answer.amount.currency, line=answer.amount.line)
        builder.add("document.currency", currency)
    builder.add("header.gross_mass_kg", answer.gross_mass)
    builder.add("header.packages_count", answer.packages_count)
    for invoice in answer.invoices:
        builder.add("document.invoice_ref", invoice)
    origin: tuple[tuple[str, Value, str], ...] = ()
    if any(goods.origin for goods in answer.goods):
        origin = (("row.origin", answer.origin, "document_origin_applies_to_goods"),)
    else:
        builder.add("document.origin", answer.origin)  # applies to every goods line
    if not answer.goods:
        return builder.result(separator, trace)
    defaults = builder.defaults(len(answer.goods), origin)
    for goods in answer.goods:
        lines = [*goods.lines, goods.description.line]
        builder.add_row(goods, lines, GOODS_FIELDS, None, defaults)
    return builder.result(separator, trace)

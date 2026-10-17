"""Transport-document extraction (CMR, bill of lading, sea waybill): dispatch and totals.

Same path as the invoice (extract/builder.py): the model perceives, code decides. The
model copies the places of taking over and loading as printed; code picks the first one
whose country it can read (core/countries.py) as the country of dispatch.
"""

from docuai.core.countries import country_of_place
from docuai.core.ids import stable_sha256
from docuai.core.numbers import document_separator
from docuai.extract.builder import ExtractionResult, ObservationBuilder, printed_numbers
from docuai.extract.evidence import DocumentPages, build_evidence
from docuai.extract.schemas.cited import Cited
from docuai.extract.schemas.transport import TransportExtraction, TransportHeader
from docuai.llm.client import LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

PROMPT = "extract_transport.v2"
EXTRACTOR = "extract_transport"
PARAMS = GenerationParams(max_output_tokens=4000)


def dispatch_source(header: TransportHeader) -> Cited | None:
    """Taking over before loading; in each, a country printed apart before the place."""
    for cited in (
        header.taking_over_country,
        header.taking_over_place,
        header.loading_country,
        header.loading_place,
    ):
        if cited is not None and country_of_place(cited.value) is not None:
            return cited
    return None


def extractor_version(model: str) -> tuple[str, str]:
    prompt = load_prompt(PROMPT)
    config = stable_sha256(
        {
            "prompt": prompt.sha256,
            "schema": schema_hash(strict_schema(TransportExtraction)),
            "model": model,
        }
    )
    return f"{PROMPT}:{config[:12]}", config


async def extract_transport(
    document: DocumentPages, client: LlmClient, model: str
) -> ExtractionResult:
    evidence = build_evidence(document)
    prompt = load_prompt(PROMPT)
    answer, trace = await client.structured(
        model=model,
        system=prompt.text,
        user=(TextPart(text=f"BEGIN_DOCUMENT\n{evidence.text}\nEND_DOCUMENT"),),
        response_model=TransportExtraction,
        params=PARAMS,
    )
    version, config = extractor_version(model)
    separator = document_separator(printed_numbers(answer), answer.decimal_separator)
    builder = ObservationBuilder(
        document, evidence, separator,
        extractor=EXTRACTOR, version=version, config=config,
    )  # fmt: skip
    header = answer.header
    builder.add("header.country_of_dispatch", dispatch_source(header))
    builder.add("header.gross_mass_kg", header.gross_mass)
    builder.add("header.packages_count", header.packages_count)
    builder.add("header.packages_kind", header.packages_kind)
    builder.add("document.shipper", header.shipper)  # for upstream detection (draft/upstream.py)
    builder.add("document.consignee", header.consignee)
    return builder.result(separator, trace)

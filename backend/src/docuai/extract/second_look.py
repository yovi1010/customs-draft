"""Second look at read pages (ARCHITECTURE.md §8.1): key fields read again from the image.

A page without a usable text layer was read by a vision model (OCR), and a plausible
misread ("1 355" for "1 655", the carrier's name for the consignee's) passes every other
check. So after extraction, the key fields of such a document (second_look.yaml, per
document type) are read once more, straight from the page images plus a zoomed view around
each field's line. The model is not shown the first reading, so it can't just agree with
it, and it compares nothing: each reading is stored as a fact of its own under the field's
``.second_reading`` key, never changing the first one. The projection compares the two
(draft/slots.py) and raises READ-01 when they really differ. LLMs perceive, code decides.
"""

from collections.abc import Mapping, Sequence
from functools import lru_cache
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict, Field

from docuai.core.ids import stable_sha256
from docuai.draft.field_keys import second_reading_key
from docuai.extract.builder import ExtractionResult
from docuai.extract.evidence import DocumentPages
from docuai.facts.observations import Observation
from docuai.llm.client import LlmClient
from docuai.llm.interface import GenerationParams, ImagePart, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

PROMPT = "second_look.v1"
EXTRACTOR = "second_look"
PARAMS = GenerationParams(max_output_tokens=4000)


class SecondLookFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    fields: Mapping[str, str]  # field key -> what the model is told it is
    types: Mapping[str, tuple[str, ...]]  # document type -> keys that get a second look


@lru_cache(maxsize=1)
def load_fields() -> SecondLookFields:
    text = files(__package__).joinpath("second_look.yaml").read_text(encoding="utf-8")
    return SecondLookFields.model_validate(yaml.safe_load(text))


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FieldReading(_Answer):
    id: str = Field(description="The field's id from the list, e.g. v1.")
    page_shows: str | None = Field(
        description="The value exactly as the page prints it for the field, a number without "
        "its unit; null when the page doesn't give it or it can't be read."
    )


class SecondLook(_Answer):
    readings: list[FieldReading] = Field(description="One answer per field, in the list's order.")


def values_to_check(
    document: DocumentPages, observations: Sequence[Observation]
) -> tuple[Observation, ...]:
    """The type's key values that were read from a page without a text layer: the first
    printed (not derived) document-level reading of each key, in the data file's order."""
    keys = load_fields().types.get(document.doc_type, ())
    read_pages = {page.number for page in document.pages if page.text_source == "ocr"}
    found: dict[str, Observation] = {}
    for observation in observations:
        if (
            observation.field_key in keys
            and observation.row_id is None
            and observation.derivation is None
            and observation.source.document_id == document.document_id
            and observation.source.page_number in read_pages
        ):
            found.setdefault(observation.field_key, observation)
    return tuple(found[key] for key in keys if key in found)


def pages_of(values: Sequence[Observation]) -> tuple[int, ...]:
    """The page numbers (in the file) the values were read from: the images to send."""
    return tuple(sorted({value.source.page_number for value in values}))


def extractor_version(model: str) -> tuple[str, str]:
    prompt = load_prompt(PROMPT)
    config = stable_sha256(
        {
            "prompt": prompt.sha256,
            "schema": schema_hash(strict_schema(SecondLook)),
            "fields": load_fields().model_dump(mode="json"),
            "model": model,
        }
    )
    return f"{PROMPT}:{config[:12]}", config


async def second_look(
    document: DocumentPages,
    values: Sequence[Observation],
    images: Sequence[ImagePart],
    zooms: Sequence[ImagePart | None],
    client: LlmClient,
    model: str,
) -> ExtractionResult:
    """One call with the page images (in ``pages_of(values)`` order), a zoomed view around
    each value's line where it has a box (``zooms``, one per value), and the fields to read.
    The first readings themselves are not sent."""
    names = load_fields().fields
    listing = [
        f"v{n}. {names.get(value.field_key, value.field_key)}"
        + (" (zoomed view above)" if zoom is not None else "")
        for n, (value, zoom) in enumerate(zip(values, zooms, strict=True), start=1)
    ]
    pages = ", ".join(str(number) for number in pages_of(values))
    text = f"Page images, in order: page {pages}.\nBEGIN_FIELDS\n" + "\n".join(listing)
    zoomed: list[TextPart | ImagePart] = []
    for n, zoom in enumerate(zooms, start=1):
        if zoom is not None:
            zoomed += [TextPart(text=f"Zoomed view for v{n}:"), zoom]
    prompt = load_prompt(PROMPT)
    answer, trace = await client.structured(
        model=model,
        system=prompt.text,
        user=(*images, *zoomed, TextPart(text=f"{text}\nEND_FIELDS")),
        response_model=SecondLook,
        params=PARAMS,
    )
    version, config = extractor_version(model)
    by_id = {f"v{n}": value for n, value in enumerate(values, start=1)}
    observations: list[Observation] = []
    problems: list[str] = []
    for reading in answer.readings:
        first = by_id.get(reading.id.strip())
        shows = (reading.page_shows or "").strip()
        if first is None:
            problems.append(f"second look: unknown field id {reading.id!r}")
        elif shows:
            observations.append(
                Observation.create(
                    source=first.source,  # where the first reading was printed
                    field_key=second_reading_key(first.field_key),
                    raw_value=shows,
                    normalized_value=None,
                    confidence=first.confidence,
                    extractor=EXTRACTOR,
                    extractor_version=version,
                    config_sha256=config,
                )
            )
    return ExtractionResult(
        observations=tuple(observations),
        decimal_separator=None,
        extractor_version=version,
        trace=trace,
        problems=tuple(problems),
    )

"""The second-look stage (ARCHITECTURE.md §8.1): wires page images to extract/second_look.py.

Runs after a document's extraction, only for key values read from a page without a usable
text layer. Its failure never fails the document: the first reading stays and the problem
is reported (a missing recording counts as missing, like every other call).
"""

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from docuai.core.recording import RecordingMissingError
from docuai.core.retry import ProviderError
from docuai.extract.evidence import DocumentPages
from docuai.extract.second_look import pages_of, second_look, values_to_check
from docuai.facts.layout import MediaType
from docuai.facts.observations import Observation
from docuai.ingest.vision_ocr import page_image, region_image
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import StructuredOutputError

logger = logging.getLogger(__name__)


class SecondLookRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    observations: tuple[Observation, ...] = ()
    trace: CallTrace | None = None
    problems: tuple[str, ...] = ()
    missing_recordings: int = 0


async def look_again(
    document: DocumentPages,
    observations: Sequence[Observation],
    file: tuple[str, bytes, MediaType],
    client: LlmClient,
    model: str,
) -> SecondLookRun:
    """``file`` is (name, bytes, media type) of the file the document is in."""
    name, data, media_type = file
    values = values_to_check(document, observations)
    if not values:
        return SecondLookRun()
    problem: str | None = None
    try:
        images = [await page_image(data, media_type, number) for number in pages_of(values)]
        zooms = [
            await region_image(data, media_type, v.source.page_number, v.source.polygon or ())
            for v in values
        ]
        result = await second_look(document, values, images, zooms, client, model)
    except RecordingMissingError:
        return SecondLookRun(
            problems=(f"{name} {document.document_id}: no second-look recording",),
            missing_recordings=1,
        )
    except (ProviderError, StructuredOutputError) as exc:
        problem = str(exc)
    except Exception as exc:  # the first reading stays; the second look is a helper
        logger.exception("second look at %s %s failed", name, document.document_id)
        problem = f"{type(exc).__name__}: {exc}"
    if problem is not None:
        return SecondLookRun(problems=(f"{name} {document.document_id}: {problem}",))
    return SecondLookRun(
        observations=result.observations,
        trace=result.trace,
        problems=tuple(f"{name}: {p}" for p in result.problems),
    )

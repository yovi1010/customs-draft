"""BG415A XSD validation against the bundled MISV 5.07 schemas (export/bg415a/xsd)."""

from functools import lru_cache
from importlib.resources import as_file, files

from lxml import etree


@lru_cache(maxsize=1)
def _schema() -> etree.XMLSchema:
    with as_file(files(__package__).joinpath("xsd", "BG415A.xsd")) as path:
        return etree.XMLSchema(etree.parse(str(path)))


def validation_errors(xml: bytes) -> tuple[str, ...]:
    """Every XSD error, one per entry (line, element and message); empty when valid."""
    schema = _schema()
    document = etree.fromstring(xml).getroottree()
    if schema.validate(document):
        return ()
    return tuple(line for line in str(schema.error_log).splitlines() if line.strip())

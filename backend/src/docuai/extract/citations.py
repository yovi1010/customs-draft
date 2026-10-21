"""Citation verification (ARCHITECTURE.md §10): is the value really printed on the cited line?

The check compares with whitespace collapsed and case folded, nothing looser. A number
is only found whole (never inside a longer number: "2244" is not on a line that prints
"22440"), and a short code (three characters or fewer) only as a whole word. A value
that passes gets the exact character span and the polygon of the words it covers (or
of the whole line when the provider gave no word geometry). A value that fails is
kept, on the whole cited line, with lowered confidence, so the field shows "check".
"""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.extract.evidence import Evidence
from docuai.facts.layout import LayoutLine, Point

VERIFIED_CONFIDENCE = Decimal("0.95")
UNVERIFIED_CONFIDENCE = Decimal("0.50")


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True)

    line: LayoutLine
    page_number: int
    span: tuple[int, int]
    polygon: tuple[Point, ...]
    verified: bool

    @property
    def confidence(self) -> Decimal:
        base = VERIFIED_CONFIDENCE if self.verified else UNVERIFIED_CONFIDENCE
        ocr = self.line.confidence
        return min(base, ocr) if ocr is not None else base


def cite(evidence: Evidence, short_id: str, value: str) -> Citation | None:
    """None when the cited line id doesn't exist at all (the model made it up)."""
    line = evidence.lines.get(short_id)
    if line is None:
        return None
    span = find_span(line.text, value)
    if span is None:
        return Citation(
            line=line,
            page_number=evidence.page_numbers[short_id],
            span=(0, max(len(line.text), 1)),
            polygon=line.polygon,
            verified=False,
        )
    return Citation(
        line=line,
        page_number=evidence.page_numbers[short_id],
        span=span,
        polygon=_span_polygon(line, span),
        verified=True,
    )


def find_span(text: str, value: str) -> tuple[int, int] | None:
    """Character span of ``value`` in ``text``, ignoring case and runs of whitespace."""
    needle = " ".join(value.split()).casefold()
    if not needle:
        return None
    # One entry per folded character, pointing back at the original character it came
    # from: case folding can turn one character into two ("ß" -> "ss", "İ" -> "i̇").
    folded: list[str] = []
    positions: list[int] = []
    previous_space = True
    for index, char in enumerate(text):
        if char.isspace():
            if previous_space:
                continue
            folded.append(" ")
            positions.append(index)
            previous_space = True
            continue
        for part in char.casefold():
            folded.append(part)
            positions.append(index)
        previous_space = False
    haystack = "".join(folded)
    start = haystack.find(needle)
    while start >= 0 and not _whole(haystack, start, start + len(needle), needle):
        start = haystack.find(needle, start + 1)
    if start < 0:
        return None
    end = start + len(needle) - 1
    return positions[start], positions[end] + 1


SHORT_CODE = 3  # a value this short ("TR", "EUR") is only found as a whole word
_NUMBER_CHARS = frozenset(".,")  # characters that continue a number


def _whole(haystack: str, start: int, end: int, needle: str) -> bool:
    """A number may not continue on either side; a short code may not sit inside a word."""
    before = haystack[start - 1] if start > 0 else " "
    after = haystack[end] if end < len(haystack) else " "
    if any(ch.isdigit() for ch in needle) and not any(ch.isalpha() for ch in needle):
        return not any(ch.isdigit() or ch in _NUMBER_CHARS for ch in (before, after))
    if len(needle) <= SHORT_CODE:
        return not (before.isalnum() or after.isalnum())
    return True


def _span_polygon(line: LayoutLine, span: tuple[int, int]) -> tuple[Point, ...]:
    """Union of the word boxes the span touches; the line box when words have no geometry."""
    if not line.tokens:
        return line.polygon
    covered = []
    offset = 0
    for token in line.tokens:
        start = line.text.find(token.text, offset)
        if start < 0:
            return line.polygon
        end = start + len(token.text)
        offset = end
        if start < span[1] and end > span[0]:
            covered.append(token)
    points = [point for token in covered for point in token.polygon]
    if not points:
        return line.polygon
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return ((min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys)))

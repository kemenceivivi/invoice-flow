"""Find the value that belongs to a label: after it, to its right, or below it."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from app.extraction.labels import LabelHit
from app.pdf.text import Line, PdfText, Segment

MAX_LINES_BELOW = 3
MAX_GAP_LINE_HEIGHTS = 2.0
_EDGE_CHARS = " \t:/|"

Position = Literal["same_line", "below"]


@dataclass(frozen=True)
class Candidate[T]:
    value: T
    raw: str
    line_id: str
    page: int
    label: str
    position: Position


def _label_starts(hits: Sequence[LabelHit]) -> dict[tuple[str, int], list[int]]:
    starts: dict[tuple[str, int], list[int]] = {}
    for h in hits:
        starts.setdefault((h.line_id, h.segment_index), []).append(h.start)
    return starts


def _starts_with_label(starts: list[int], segment: Segment) -> bool:
    lead = len(segment.text) - len(segment.text.lstrip())
    return any(s <= lead for s in starts)


def _try[T](parse: Callable[[str], T | None], raw: str) -> tuple[T, str] | None:
    text = raw.strip(_EDGE_CHARS)
    if not text:
        return None
    value = parse(text)
    if value is not None:
        return value, text
    if ":" in text:
        tail = text.rsplit(":", 1)[1].strip(_EDGE_CHARS)
        if tail and (value := parse(tail)) is not None:
            return value, tail
    return None


def values_for_label[T](
    pdf: PdfText,
    hit: LabelHit,
    parse: Callable[[str], T | None],
    all_hits: Sequence[LabelHit],
) -> list[Candidate[T]]:
    """The nearest parseable value for a label, searching until the next label."""
    line = pdf.line(hit.line_id)
    if line is None:
        return []
    starts = _label_starts(all_hits)

    def found(result: tuple[T, str], where: Line, position: Position) -> list[Candidate[T]]:
        value, raw = result
        return [Candidate(value, raw, where.id, where.page, hit.key, position)]

    # 1. The rest of the label's own segment, up to the next label in it. A bilingual
    #    label ("Kiállítás dátuma / Invoice date") counts as one label.
    segment = line.segments[hit.segment_index]
    end, x1 = hit.end, hit.x1
    later = sorted(
        (h for h in all_hits if (h.line_id, h.segment_index) == (line.id, hit.segment_index)),
        key=lambda h: h.start,
    )
    later = [h for h in later if h.start >= hit.end]
    while later and later[0].key == hit.key and not segment.text[end : later[0].start].strip(
        _EDGE_CHARS
    ):
        end, x1 = later[0].end, later[0].x1
        later.pop(0)
    rest = segment.text[end : later[0].start if later else len(segment.text)]
    if result := _try(parse, rest):
        return found(result, line, "same_line")
    if later:
        return []

    # 2. Segments to the right on the same line.
    for index in range(hit.segment_index + 1, len(line.segments)):
        right = line.segments[index]
        if _starts_with_label(starts.get((line.id, index), []), right):
            break
        if result := _try(parse, right.text):
            return found(result, line, "same_line")

    # 3. Up to a few lines below, in the label's column.
    page_lines = pdf.pages[line.page - 1].lines
    position = page_lines.index(line)
    previous = line
    for below in page_lines[position + 1 : position + 1 + MAX_LINES_BELOW]:
        height = max(previous.bottom - previous.top, 1.0)
        if below.top - previous.bottom > MAX_GAP_LINE_HEIGHTS * height:
            break
        previous = below
        for index, cell in enumerate(below.segments):
            if cell.x1 < hit.x0 or cell.x0 > x1:
                continue
            if _starts_with_label(starts.get((below.id, index), []), cell):
                return []
            if result := _try(parse, cell.text):
                return found(result, below, "below")
    return []

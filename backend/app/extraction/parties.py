"""Issuer and buyer: name and tax id from labelled blocks or the letterhead."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.extraction.labels import LabelHit, LabelKey
from app.extraction.normalize.tax_ids import find_tax_ids, tax_key
from app.extraction.schema import Field, FieldName, Issue, issue
from app.pdf.text import Line, PdfText, Segment

MAX_BLOCK_LINES = 8
MAX_GAP_LINE_HEIGHTS = 2.0
COLUMN_TOLERANCE = 10.0
_ROLE_KEYS: frozenset[LabelKey] = frozenset({"seller", "buyer"})
_PARTY_KEYS: frozenset[LabelKey] = frozenset({"tax_id"})
_EDGE_CHARS = " \t:/|-–"

_STREET_WORDS = re.compile(
    r"\b(?:utca|út|útja|tér|körút|sétány|krt|street|st|road|avenue|ave|lane|straße|strasse|"
    r"str|weg|platz|gasse|rue|boulevard|quai|place|calle|avenida|plaza|via|viale|"
    r"piazza|corso|ul|ulica|aleja)\b\.?",
    re.IGNORECASE,
)
_POSTCODE = re.compile(r"\b\d{4,5}\b|\b\d{2}-\d{3}\b|\b[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}\b")


@dataclass(frozen=True)
class _BlockLine:
    line: Line
    text: str
    is_label: bool = False


@dataclass(frozen=True)
class _Party:
    name: _BlockLine | None
    tax_id: tuple[str, _BlockLine] | None
    lines: tuple[_BlockLine, ...]
    label: str


def _looks_like_address(text: str) -> bool:
    return bool(_STREET_WORDS.search(text) or _POSTCODE.search(text))


def _hits_by_segment(hits: Sequence[LabelHit]) -> dict[tuple[str, int], list[LabelHit]]:
    table: dict[tuple[str, int], list[LabelHit]] = {}
    for h in hits:
        table.setdefault((h.line_id, h.segment_index), []).append(h)
    return table


def _leading_label(
    table: dict[tuple[str, int], list[LabelHit]], line: Line, index: int
) -> LabelHit | None:
    segment = line.segments[index]
    lead = len(segment.text) - len(segment.text.lstrip())
    return next((h for h in table.get((line.id, index), []) if h.start <= lead), None)


def _column_segment(line: Line, x_start: float, x_end: float) -> int | None:
    for index, segment in enumerate(line.segments):
        if x_start - COLUMN_TOLERANCE <= segment.x0 < x_end:
            return index
    return None


def _role_block(
    pdf: PdfText, hit: LabelHit, table: dict[tuple[str, int], list[LabelHit]]
) -> list[_BlockLine]:
    """The label's own remainder, then the lines below it in its column."""
    line = pdf.line(hit.line_id)
    if line is None:
        return []
    segment = line.segments[hit.segment_index]
    block: list[_BlockLine] = []
    later = [h.start for h in table.get((line.id, hit.segment_index), []) if h.start >= hit.end]
    rest = segment.text[hit.end : min(later, default=len(segment.text))].strip(_EDGE_CHARS)
    if rest:
        block.append(_BlockLine(line, rest))
    x_start = segment.x0
    right = line.segments[hit.segment_index + 1 :]
    x_end = right[0].x0 if right else float("inf")

    lines = pdf.pages[line.page - 1].lines
    previous = line
    for below in lines[lines.index(line) + 1 :]:
        height = max(previous.bottom - previous.top, 1.0)
        if below.top - previous.bottom > MAX_GAP_LINE_HEIGHTS * height:
            break
        index = _column_segment(below, x_start, x_end)
        if index is None:
            continue
        label = _leading_label(table, below, index)
        if label is not None and label.key not in _PARTY_KEYS:
            break
        block.append(_BlockLine(below, below.segments[index].text, label is not None))
        previous = below
        if len(block) >= MAX_BLOCK_LINES:
            break
    return block


def _pick_tax_id(block: Sequence[_BlockLine]) -> tuple[str, _BlockLine] | None:
    found = [(raw, bl) for bl in block for raw in find_tax_ids(bl.text)]
    for raw, bl in found:
        key = tax_key(raw)
        if key is not None and key.kind in ("hu", "eu_vat"):
            return raw, bl
    return found[0] if found else None


def _pick_name(block: Sequence[_BlockLine]) -> _BlockLine | None:
    """The first line that is not a label, an address or a tax id."""
    for bl in block:
        text = bl.text.strip(_EDGE_CHARS)
        if text and not bl.is_label and not find_tax_ids(text) and not _looks_like_address(text):
            return _BlockLine(bl.line, text)
    return None


def _party(block: list[_BlockLine], label: str) -> _Party:
    return _Party(_pick_name(block), _pick_tax_id(block), tuple(block), label)


def _letterhead_block(pdf: PdfText, taken: set[str]) -> list[_BlockLine]:
    """The block of the first page-1 tax id outside the given lines, read upwards."""
    if not pdf.pages:
        return []
    lines = pdf.pages[0].lines
    for position, line in enumerate(lines):
        if line.id in taken:
            continue
        for segment in line.segments:
            if not find_tax_ids(segment.text):
                continue
            block = [_BlockLine(line, segment.text)]
            below = line
            for above in reversed(lines[:position]):
                height = max(below.bottom - below.top, 1.0)
                if below.top - above.bottom > MAX_GAP_LINE_HEIGHTS * height or above.id in taken:
                    break
                cell = _overlapping(above, segment)
                if cell is None:
                    continue
                block.insert(0, _BlockLine(above, cell.text))
                below = above
            return block
    return []


def _overlapping(line: Line, segment: Segment) -> Segment | None:
    return next((s for s in line.segments if s.x0 < segment.x1 and s.x1 > segment.x0), None)


def _first_block(
    pdf: PdfText,
    hits: Sequence[LabelHit],
    key: LabelKey,
    table: dict[tuple[str, int], list[LabelHit]],
) -> _Party | None:
    for hit in hits:
        if hit.key == key:
            block = _role_block(pdf, hit, table)
            if block:
                return _party(block, key)
    return None


def _fields(prefix: str, party: _Party) -> dict[FieldName, Field]:
    fields: dict[FieldName, Field] = {}
    name_field: FieldName = "issuer_name" if prefix == "issuer" else "buyer_name"
    tax_field: FieldName = "issuer_tax_id" if prefix == "issuer" else "buyer_tax_id"
    if party.name is not None:
        line = party.name.line
        name = party.name.text
        fields[name_field] = Field(name, name, line.page, line.id, party.label)
    if party.tax_id is not None:
        raw, bl = party.tax_id
        fields[tax_field] = Field(raw, raw, bl.line.page, bl.line.id, "tax_id")
    return fields


def extract_parties(
    pdf: PdfText, hits: Sequence[LabelHit]
) -> tuple[dict[FieldName, Field], list[Issue]]:
    """Fill issuer_name, issuer_tax_id, buyer_name and buyer_tax_id."""
    table = _hits_by_segment(hits)
    seller = _first_block(pdf, hits, "seller", table)
    buyer = _first_block(pdf, hits, "buyer", table)
    if seller is None and buyer is None:
        return {}, [issue("party_roles_unclear")]
    if seller is None and buyer is not None:
        taken = {bl.line.id for bl in buyer.lines} | {
            h.line_id for h in hits if h.key in _ROLE_KEYS
        }
        letterhead = _letterhead_block(pdf, taken)
        if letterhead:
            seller = _party(letterhead, "letterhead")
    fields: dict[FieldName, Field] = {}
    if seller is not None:
        fields |= _fields("issuer", seller)
    if buyer is not None:
        fields |= _fields("buyer", buyer)
    return fields, []

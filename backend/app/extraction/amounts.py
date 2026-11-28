"""Currency, gross/net/VAT totals and document kind."""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from app.extraction.labels import LabelHit, LabelKey, hits_for
from app.extraction.locate import Candidate, values_for_label
from app.extraction.normalize.currency import find_currencies, parse_currency
from app.extraction.normalize.numbers import (
    NumberStyle,
    detect_number_style,
    find_amounts,
    parse_amount,
)
from app.extraction.schema import Field, Issue, issue
from app.pdf.text import PdfText

Kind = Literal["invoice", "credit_note", "proforma"]

_TOTAL_LEVELS: tuple[LabelKey, ...] = ("payable", "gross_total")
_EXCLUDED_LINE_KEYS: frozenset[LabelKey] = frozenset(
    {"net_total", "vat_total", "carried_forward", "fx_conversion"}
)
_TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class AmountsResult:
    gross: Field | None
    net: Field | None
    vat: Field | None
    issues: list[Issue]


def detect_kind(hits: Sequence[LabelHit]) -> Kind:
    if hits_for(hits, "proforma"):
        return "proforma"
    if hits_for(hits, "credit_note"):
        return "credit_note"
    return "invoice"


def _currency_of(text: str) -> str | None:
    for token in find_currencies(text):
        code = parse_currency(token)
        if code is not None:
            return code
    return None


def _raw_amount(raw: str) -> str | None:
    """The text itself when it holds an amount (used to find the value next to a label)."""
    return raw if find_amounts(raw) else None


def _lines_with(hits: Sequence[LabelHit], keys: frozenset[LabelKey]) -> set[str]:
    return {h.line_id for h in hits if h.key in keys}


def pick_currency(pdf: PdfText, hits: Sequence[LabelHit]) -> Field | None:
    """Currency next to the gross/payable values, else the most common one on amount lines."""
    votes: Counter[str] = Counter()
    first: dict[str, Field] = {}
    for key in _TOTAL_LEVELS:
        for hit in hits_for(hits, key):
            line = pdf.line(hit.line_id)
            label_text = line.segments[hit.segment_index].text if line else ""
            for c in values_for_label(pdf, hit, _raw_amount, hits):
                code = _currency_of(c.raw) or _currency_of(label_text)
                if code is not None:
                    votes[code] += 1
                    first.setdefault(code, Field(code, c.raw, c.page, c.line_id, hit.key))
    if votes:
        return first[votes.most_common(1)[0][0]]

    skipped = _lines_with(hits, frozenset({"fx_conversion"}))
    for line in pdf.lines():
        if line.id in skipped or not find_amounts(line.text):
            continue
        code = _currency_of(line.text)
        if code is not None:
            votes[code] += 1
            first.setdefault(code, Field(code, line.text, line.page, line.id, None))
    return first[votes.most_common(1)[0][0]] if votes else None


def _amount_parser(
    style: NumberStyle | None, currency: str | None, huf_seen: list[str]
) -> Callable[[str], Decimal | None]:
    def parse(raw: str) -> Decimal | None:
        if currency not in (None, "HUF") and _currency_of(raw) == "HUF":
            huf_seen.append(raw)
            return None
        value = parse_amount(raw, style)
        if value is None:
            tokens = find_amounts(raw)
            value = parse_amount(tokens[-1], style) if tokens else None
        return value

    return parse


def _field(c: Candidate[Decimal], value: Decimal | None = None) -> Field:
    return Field(c.value if value is None else value, c.raw, c.page, c.line_id, c.label)


def _distinct(candidates: list[Candidate[Decimal]]) -> list[Candidate[Decimal]]:
    seen: list[Candidate[Decimal]] = []
    for c in candidates:
        if all(c.value != s.value for s in seen):
            seen.append(c)
    return seen


def pick_totals(
    pdf: PdfText, hits: Sequence[LabelHit], currency: str | None, kind: str
) -> AmountsResult:
    style = detect_number_style(find_amounts(pdf.full_text()))
    huf_seen: list[str] = []
    parse = _amount_parser(style, currency, huf_seen)
    excluded = _lines_with(hits, _EXCLUDED_LINE_KEYS)

    def candidates(key: LabelKey, skip_excluded: bool) -> list[Candidate[Decimal]]:
        found: list[Candidate[Decimal]] = []
        for hit in hits_for(hits, key):
            for c in values_for_label(pdf, hit, parse, hits):
                if skip_excluded and c.line_id in excluded and c.line_id != hit.line_id:
                    continue
                found.append(c)
        return found

    net_candidates = _distinct(candidates("net_total", False))
    vat_candidates = _distinct(candidates("vat_total", False))
    issues: list[Issue] = []

    gross_values: list[Candidate[Decimal]] = []
    for key in _TOTAL_LEVELS:
        gross_values = _distinct(candidates(key, True))
        if gross_values:
            break

    net, vat = _net_and_vat(net_candidates, vat_candidates, gross_values)
    gross: Field | None = None
    if len(gross_values) == 1:
        gross = _field(gross_values[0])
    elif len(gross_values) > 1:
        matching = [
            c for c in gross_values if net and vat and _sums_to(net.value, vat.value, c.value)
        ]
        if len(matching) == 1:
            gross = _field(matching[0])
        else:
            issues.append(issue("ambiguous_field", "gross_amount"))

    if kind == "credit_note":
        issues.append(issue("credit_note", "gross_amount"))
        if gross is not None and isinstance(gross.value, Decimal) and gross.value > 0:
            gross = Field(-gross.value, gross.raw, gross.page, gross.line_id, gross.label)

    if currency not in (None, "HUF") and (huf_seen or _has_huf_line(pdf, hits)):
        issues.append(issue("huf_line_ignored"))
    return AmountsResult(gross, net, vat, issues)


def _sums_to(net: object, vat: object, gross: Decimal) -> bool:
    if not isinstance(net, Decimal) or not isinstance(vat, Decimal):
        return False
    return abs(abs(net) + abs(vat) - abs(gross)) <= _TOLERANCE


def _net_and_vat(
    nets: list[Candidate[Decimal]],
    vats: list[Candidate[Decimal]],
    grosses: list[Candidate[Decimal]],
) -> tuple[Field | None, Field | None]:
    """A net/VAT pair that adds up to a gross value; else the last total-like value of each."""
    for g in grosses:
        for n in nets:
            for v in vats:
                if _sums_to(n.value, v.value, g.value):
                    return _field(n), _field(v)

    def last(cands: list[Candidate[Decimal]]) -> Field | None:
        same_line = [c for c in cands if c.position == "same_line"]
        chosen = (same_line or cands)[-1:]
        return _field(chosen[0]) if chosen else None

    return last(nets), last(vats)


def _has_huf_line(pdf: PdfText, hits: Sequence[LabelHit]) -> bool:
    fx_lines = _lines_with(hits, frozenset({"fx_conversion"}))
    return any(
        line.id in fx_lines or (find_amounts(line.text) and _currency_of(line.text) == "HUF")
        for line in pdf.lines()
    )

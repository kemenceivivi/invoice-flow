"""Checks on an extraction, the same for both extractors (PLAN.md 1., "Mit ellenőrzünk")."""

from datetime import date
from decimal import Decimal

from app.extraction.labels import find_all_labels
from app.extraction.normalize.currency import find_currencies, parse_currency
from app.extraction.normalize.dates import find_dates, parse_date
from app.extraction.normalize.numbers import detect_number_style, find_amounts, parse_amount
from app.extraction.rules import document_date_order
from app.extraction.schema import FIELD_NAMES, Extraction, Field, FieldName, Issue, issue
from app.pdf.text import PdfText

_TOLERANCE = Decimal("0.01")
_COMPUTED_LABELS = frozenset({"payment_terms"})


def _squash(text: str) -> str:
    return " ".join(text.split())


class _Reparser:
    """Re-reads a raw value with the document's number style and date order."""

    def __init__(self, pdf: PdfText, credit_note: bool) -> None:
        text = pdf.full_text()
        self.style = detect_number_style(find_amounts(text))
        self.order, _ = document_date_order(pdf, find_all_labels(pdf))
        self.credit_note = credit_note

    def matches(self, name: FieldName, f: Field) -> bool:
        value = f.value
        if isinstance(value, Decimal):
            parsed = parse_amount(f.raw, self.style)
            if parsed is None:
                tokens = find_amounts(f.raw)
                parsed = parse_amount(tokens[-1], self.style) if tokens else None
            if parsed is not None and self.credit_note and name == "gross_amount":
                return abs(parsed) == abs(value)
            return parsed == value
        if isinstance(value, date):
            if f.label in _COMPUTED_LABELS:
                return True
            tokens = find_dates(f.raw)
            return bool(tokens) and parse_date(tokens[0], self.order) == value
        if name == "currency":
            return any(parse_currency(t) == value for t in find_currencies(f.raw)) or (
                parse_currency(f.raw) == value
            )
        return _squash(value).casefold() in _squash(f.raw).casefold()


def _traceable(pdf: PdfText, name: FieldName, f: Field, reparser: _Reparser) -> bool:
    line = pdf.line(f.line_id)
    if line is None or _squash(f.raw) not in _squash(line.text):
        return False
    return reparser.matches(name, f)


def validate(extraction: Extraction, pdf: PdfText) -> list[Issue]:
    """New issues only; issues the extractor already reported are not repeated."""
    reported = {(i.code, i.field) for i in extraction.issues}
    flagged_fields = {i.field for i in extraction.issues if i.field is not None}
    found: list[Issue] = []

    def add(code: str, field: FieldName | None = None) -> None:
        if (code, field) not in reported and all((i.code, i.field) != (code, field) for i in found):
            found.append(issue(code, field))

    for name in FIELD_NAMES:
        if name not in extraction.fields and name not in flagged_fields:
            add("missing_field", name)

    reparser = _Reparser(pdf, extraction.kind == "credit_note")
    for name, f in extraction.fields.items():
        if not _traceable(pdf, name, f, reparser):
            add("value_not_in_source", name)

    gross = extraction.fields.get("gross_amount")
    net, vat = extraction.totals.get("net"), extraction.totals.get("vat")
    if gross and net and vat:
        g, n, v = gross.value, net.value, vat.value
        if isinstance(g, Decimal) and isinstance(n, Decimal) and isinstance(v, Decimal):
            if abs(abs(n) + abs(v) - abs(g)) > _TOLERANCE:
                add("gross_mismatch", "gross_amount")

    issued, due = extraction.fields.get("issue_date"), extraction.fields.get("due_date")
    if issued and due and isinstance(issued.value, date) and isinstance(due.value, date):
        if due.value < issued.value:
            add("due_date_before_issue", "due_date")
    return found

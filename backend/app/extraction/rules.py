"""Rule-based extraction: pick each field from the labels found in the PDF."""

import re
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from decimal import Decimal

from app.extraction.amounts import detect_kind, pick_currency, pick_totals
from app.extraction.labels import LabelHit, LabelKey, find_all_labels, hits_for
from app.extraction.locate import Candidate, values_for_label
from app.extraction.normalize.dates import DateOrder, detect_date_order, find_dates, parse_date
from app.extraction.parties import extract_parties
from app.extraction.schema import (
    Extraction,
    Field,
    FieldName,
    FieldValue,
    Issue,
    TotalName,
    issue,
)
from app.pdf.text import PdfText

_NUMBER_PREFIX = re.compile(
    r"^(?:(?:no|nr|n|num|number|nummer|numero|número|numer)(?:\s*[.°º:]+|\s+)|#|[:.])\s*",
    re.IGNORECASE,
)
_INVOICE_NUMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9/\-_.]*")
_TERMS_DAYS = re.compile(
    r"(?:\bnet\s*(\d{1,3})\b|\b(\d{1,3})\s*(?:napon belül|nap|days?|tage?n?|jours?|d[ií]as|"
    r"giorni|dni)\b)",
    re.IGNORECASE,
)

_DATE_FIELDS: tuple[tuple[FieldName, LabelKey], ...] = (
    ("issue_date", "issue_date"),
    ("fulfillment_date", "fulfillment_date"),
    ("due_date", "due_date"),
)


def parse_invoice_number(raw: str) -> str | None:
    """The invoice number in a label's value, without 'No.', '#' or 'n°' prefixes."""
    text = raw.strip()
    while True:
        stripped = _NUMBER_PREFIX.sub("", text, count=1)
        if stripped == text:
            break
        text = stripped
    m = _INVOICE_NUMBER.match(text)
    if m is None:
        return None
    number = m.group(0).rstrip("./-_")
    if not any(c.isdigit() for c in number) or find_dates(number) == [number]:
        return None
    return number


def _to_field[T](c: Candidate[T], value: FieldValue | None = None) -> Field:
    v = c.value if value is None else value
    if not isinstance(v, str | date | Decimal):
        raise TypeError(f"not a field value: {v!r}")
    return Field(v, c.raw, c.page, c.line_id, c.label)


def _candidates[T](
    pdf: PdfText, hits: Sequence[LabelHit], key: LabelKey, parse: Callable[[str], T | None]
) -> list[Candidate[T]]:
    return [c for h in hits_for(hits, key) for c in values_for_label(pdf, h, parse, hits)]


def _distinct[T](candidates: list[Candidate[T]]) -> list[Candidate[T]]:
    seen: list[Candidate[T]] = []
    for c in candidates:
        if all(c.value != s.value for s in seen):
            seen.append(c)
    return seen


def pick_invoice_number(
    pdf: PdfText, hits: Sequence[LabelHit]
) -> tuple[Field | None, list[Issue]]:
    values = _distinct(_candidates(pdf, hits, "invoice_number", parse_invoice_number))
    if not values:
        return None, [issue("missing_field", "invoice_number")]
    if len(values) > 1:
        return None, [issue("ambiguous_field", "invoice_number")]
    return _to_field(values[0]), []


def _date_parser(order: DateOrder | None, ambiguous: list[str]) -> Callable[[str], date | None]:
    def parse(raw: str) -> date | None:
        tokens = find_dates(raw)
        if not tokens:
            return None
        value = parse_date(tokens[0], order)
        if value is None and parse_date(tokens[0], "DMY") and parse_date(tokens[0], "MDY"):
            ambiguous.append(tokens[0])
        return value

    return parse


def _terms_days(raw: str) -> int | None:
    m = _TERMS_DAYS.search(raw)
    return int(m.group(1) or m.group(2)) if m else None


def _first_date_token(raw: str) -> str | None:
    tokens = find_dates(raw)
    return tokens[0] if tokens else None


def _order_from_terms(pdf: PdfText, hits: Sequence[LabelHit]) -> DateOrder | None:
    """The only order in which the issue date plus the payment days gives the due date."""
    issued = _distinct(_candidates(pdf, hits, "issue_date", _first_date_token))
    due = _distinct(_candidates(pdf, hits, "due_date", _first_date_token))
    terms = _distinct(_candidates(pdf, hits, "payment_terms", _terms_days))
    if not len(issued) == len(due) == len(terms) == 1:
        return None
    orders: tuple[DateOrder, ...] = ("DMY", "MDY")
    matching: list[DateOrder] = []
    for order in orders:
        start, end = parse_date(issued[0].value, order), parse_date(due[0].value, order)
        if start and end and start + timedelta(days=terms[0].value) == end:
            matching.append(order)
    return matching[0] if len(matching) == 1 else None


def document_date_order(pdf: PdfText, hits: Sequence[LabelHit]) -> tuple[DateOrder | None, bool]:
    """Day/month order of the document, and whether the payment terms decided it.

    Decisive dates (a day above 12) come first, the terms only settle what they leave open.
    """
    order = detect_date_order(find_dates(pdf.full_text()))
    if order in ("DMY", "MDY"):
        return order, False
    from_terms = _order_from_terms(pdf, hits)
    return (from_terms, True) if from_terms else (order, False)


def pick_dates(
    pdf: PdfText, hits: Sequence[LabelHit]
) -> tuple[dict[FieldName, Field], list[Issue]]:
    """Fill issue_date, fulfillment_date and due_date."""
    order, from_terms = document_date_order(pdf, hits)
    fields: dict[FieldName, Field] = {}
    issues: list[Issue] = []
    if from_terms:
        issues.append(issue("date_order_from_terms"))
    for name, key in _DATE_FIELDS:
        ambiguous: list[str] = []
        values = _distinct(_candidates(pdf, hits, key, _date_parser(order, ambiguous)))
        if len(values) == 1:
            fields[name] = _to_field(values[0])
        elif len(values) > 1:
            issues.append(issue("ambiguous_field", name))
        elif ambiguous:
            issues.append(issue("date_format_ambiguous", name))
        elif name == "due_date" and not hits_for(hits, "due_date") and "issue_date" in fields:
            computed = _due_from_terms(pdf, hits, fields["issue_date"])
            if computed is not None:
                fields[name] = computed
                issues.append(issue("due_date_computed", name))
    for name, _ in _DATE_FIELDS:
        if name not in fields and not any(i.field == name for i in issues):
            issues.append(issue("missing_field", name))
    return fields, issues


def _due_from_terms(pdf: PdfText, hits: Sequence[LabelHit], issued: Field) -> Field | None:
    terms = _distinct(_candidates(pdf, hits, "payment_terms", _terms_days))
    if len(terms) != 1 or not isinstance(issued.value, date):
        return None
    days = terms[0].value
    return _to_field(terms[0], issued.value + timedelta(days=days))


def extract_rules(pdf: PdfText) -> Extraction:
    """All fields from the labels; labels are searched once."""
    hits = find_all_labels(pdf)
    kind = detect_kind(hits)
    fields: dict[FieldName, Field] = {}
    issues: list[Issue] = []
    if kind == "proforma":
        issues.append(issue("not_invoice"))

    party_fields, party_issues = extract_parties(pdf, hits)
    fields |= party_fields
    issues += party_issues

    number, number_issues = pick_invoice_number(pdf, hits)
    if number is not None:
        fields["invoice_number"] = number
    issues += number_issues

    date_fields, date_issues = pick_dates(pdf, hits)
    fields |= date_fields
    issues += date_issues

    currency = pick_currency(pdf, hits)
    if currency is not None:
        fields["currency"] = currency
    amounts = pick_totals(pdf, hits, str(currency.value) if currency else None, kind)
    if amounts.gross is not None:
        fields["gross_amount"] = amounts.gross
    issues += amounts.issues
    totals: dict[TotalName, Field] = {}
    if amounts.net is not None:
        totals["net"] = amounts.net
    if amounts.vat is not None:
        totals["vat"] = amounts.vat
    return Extraction("rules", fields, totals, issues, kind)

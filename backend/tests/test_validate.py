from datetime import date
from decimal import Decimal

import pytest

from app.extraction.schema import Extraction, Field
from app.extraction.validate import validate
from tests.pdf_builder import make_pdf


def ext(**fields: Field) -> Extraction:
    return Extraction("rules", dict(fields), {}, [])  # type: ignore[arg-type]


PDF = make_pdf([[(50, 100, "Számlaszám: A-1"), (50, 115, "Fizetendő: 1 270 Ft")]])


def test_required_fields_missing() -> None:
    codes = {(i.code, i.field) for i in validate(ext(), PDF)}
    assert ("missing_field", "gross_amount") in codes
    assert ("missing_field", "invoice_number") in codes


def test_value_must_be_traceable_to_its_line() -> None:
    bad = ext(gross_amount=Field(Decimal("9999"), "9 999 Ft", 1, "p1:l2", "Fizetendő"))
    codes = {(i.code, i.field) for i in validate(bad, PDF)}
    assert ("value_not_in_source", "gross_amount") in codes
    good = ext(gross_amount=Field(Decimal("1270"), "1 270 Ft", 1, "p1:l2", "Fizetendő"))
    assert "value_not_in_source" not in {i.code for i in validate(good, PDF)}


def test_net_plus_vat_must_equal_gross() -> None:
    e = ext(gross_amount=Field(Decimal("1270"), "1 270 Ft", 1, "p1:l2", "Fizetendő"))
    e.totals.update(
        net=Field(Decimal("1000"), "1000", 1, "p1:l2", None),
        vat=Field(Decimal("260"), "260", 1, "p1:l2", None),
    )
    assert "gross_mismatch" in {i.code for i in validate(e, PDF)}


def test_due_before_issue_is_uncertain() -> None:
    e = ext(
        issue_date=Field(date(2026, 3, 10), "x", 1, "p1:l1", None),
        due_date=Field(date(2026, 3, 1), "x", 1, "p1:l1", None),
    )
    issue = next(i for i in validate(e, PDF) if i.code == "due_date_before_issue")
    assert issue.severity == "uncertain"


@pytest.mark.parametrize(
    ("value", "accepted"), [(date(2026, 6, 3), True), (date(2026, 3, 6), False)]
)
def test_date_order_from_payment_terms_applies_to_the_source_check(
    value: date, accepted: bool
) -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Invoice date: 04/05/2026"),
                (50, 200, "Due date: 03/06/2026"),
                (50, 300, "Payment terms: 30 days"),
            ]
        ]
    )
    line = next(ln for ln in pdf.pages[0].lines if "Due date" in ln.text)
    due = Field(value, "03/06/2026", 1, line.id, "llm")
    issues = validate(Extraction("llm", {"due_date": due}, {}, []), pdf)
    rejected = ("value_not_in_source", "due_date") in {(i.code, i.field) for i in issues}
    assert rejected is not accepted

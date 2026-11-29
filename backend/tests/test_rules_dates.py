from datetime import date

import pytest

from app.extraction.labels import find_all_labels
from app.extraction.rules import parse_invoice_number, pick_dates
from app.pdf.text import PdfText
from tests.pdf_builder import make_pdf


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("NW-2026-0001", "NW-2026-0001"),
        ("No. DL/2026/00008", "DL/2026/00008"),
        ("# INV-77", "INV-77"),
        ("n° F2026-0158", "F2026-0158"),
        ("Original", None),
    ],
)
def test_parse_invoice_number(raw: str, expected: str | None) -> None:
    assert parse_invoice_number(raw) == expected


def test_three_dates_from_separate_labels() -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Kiállítás dátuma: 2026.03.01."),
                (50, 115, "Teljesítés dátuma: 2026.02.28."),
                (50, 130, "Fizetési határidő: 2026.03.16."),
            ]
        ]
    )
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert (
        fields["issue_date"].value,
        fields["fulfillment_date"].value,
        fields["due_date"].value,
    ) == (date(2026, 3, 1), date(2026, 2, 28), date(2026, 3, 16))
    assert issues == []


def test_document_wide_date_order_resolves_ambiguous_date() -> None:
    pdf = make_pdf([[(50, 100, "Invoice date: 04/03/2026"), (50, 115, "Due date: 04/25/2026")]])
    fields, _ = pick_dates(pdf, find_all_labels(pdf))
    assert fields["issue_date"].value == date(2026, 4, 3)


def test_unresolvable_date_order_is_uncertain() -> None:
    pdf = make_pdf([[(50, 100, "Invoice date: 04/03/2026"), (50, 115, "Due date: 05/03/2026")]])
    _, issues = pick_dates(pdf, find_all_labels(pdf))
    assert "date_format_ambiguous" in {i.code for i in issues}


def test_missing_fulfillment_is_not_copied_from_issue_date() -> None:
    pdf = make_pdf(
        [[(50, 100, "Számla kelte: 2026.03.01."), (50, 115, "Fizetési határidő: 2026.03.16.")]]
    )
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert "fulfillment_date" not in fields
    assert ("missing_field", "fulfillment_date") in {(i.code, i.field) for i in issues}


def test_due_date_from_payment_terms() -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Számla kelte: 2026.03.01."),
                (50, 115, "Teljesítés: 2026.03.01."),
                (50, 130, "Fizetési feltétel: 15 nap"),
            ]
        ]
    )
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert fields["due_date"].value == date(2026, 3, 16)
    assert fields["due_date"].label == "payment_terms"
    assert "due_date_computed" in {i.code for i in issues}


def test_conflicting_values_for_one_field() -> None:
    pdf = make_pdf([[(50, 100, "Due date: 2026-03-16"), (50, 300, "Payment due: 2026-03-20")]])
    _, issues = pick_dates(pdf, find_all_labels(pdf))
    assert ("ambiguous_field", "due_date") in {(i.code, i.field) for i in issues}


@pytest.mark.parametrize(
    ("issued", "due"),
    [("04/05/2026", "03/06/2026"), ("05/04/2026", "06/03/2026")],
    ids=["day first", "month first"],
)
def test_payment_terms_resolve_ambiguous_date_order(issued: str, due: str) -> None:
    pdf = _ambiguous_pdf(issued, due, "Payment terms: 30 days")
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert fields["issue_date"].value == date(2026, 5, 4)
    assert fields["due_date"].value == date(2026, 6, 3)
    assert fields["due_date"].raw == due
    codes = {i.code for i in issues}
    assert "date_format_ambiguous" not in codes
    assert "date_order_from_terms" in codes


@pytest.mark.parametrize(
    "terms",
    [
        (),  # nothing to decide with
        ("Payment terms: 45 days",),  # fits neither reading
        ("Payment terms: 30 days", "Payment terms: 14 days"),  # contradicting terms
    ],
)
def test_date_order_stays_ambiguous_without_one_matching_term(terms: tuple[str, ...]) -> None:
    pdf = _ambiguous_pdf("04/05/2026", "03/06/2026", *terms)
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert "due_date" not in fields
    assert ("date_format_ambiguous", "due_date") in {(i.code, i.field) for i in issues}
    assert "date_order_from_terms" not in {i.code for i in issues}


def test_decisive_date_wins_over_payment_terms() -> None:
    # 25/05 proves day first; the terms would only fit the month-first reading.
    pdf = make_pdf(
        [
            [
                (50, 100, "Invoice date: 05/04/2026"),
                (50, 200, "Delivery date: 25/05/2026"),
                (50, 300, "Due date: 06/03/2026"),
                (50, 400, "Payment terms: 30 days"),
            ]
        ]
    )
    fields, issues = pick_dates(pdf, find_all_labels(pdf))
    assert fields["issue_date"].value == date(2026, 4, 5)
    assert fields["due_date"].value == date(2026, 3, 6)
    assert "date_order_from_terms" not in {i.code for i in issues}


def test_italian_payment_label_gives_the_terms() -> None:
    pdf = _ambiguous_pdf("04/05/2026", "03/06/2026", "Pagamento: 30 giorni data fattura")
    fields, _ = pick_dates(pdf, find_all_labels(pdf))
    assert fields["due_date"].value == date(2026, 6, 3)


def _ambiguous_pdf(issued: str, due: str, *terms: str) -> PdfText:
    rows: list[tuple[float, float, str]] = [(50, 100, f"Invoice date: {issued}")]
    rows.append((50, 200, f"Due date: {due}"))
    rows += [(50, 300 + 100 * n, text) for n, text in enumerate(terms)]
    return make_pdf([rows])

from decimal import Decimal
from pathlib import Path

from app.extraction.amounts import AmountsResult, detect_kind, pick_currency, pick_totals
from app.extraction.labels import find_all_labels
from app.pdf.text import read_pdf
from tests.pdf_builder import make_pdf

FIX = Path(__file__).parent / "fixtures" / "pdf"


def totals(name: str) -> AmountsResult:
    pdf = read_pdf(FIX / f"{name}.pdf")
    hits = find_all_labels(pdf)
    cur = pick_currency(pdf, hits)
    return pick_totals(pdf, hits, str(cur.value) if cur else None, detect_kind(hits))


def test_payable_beats_net_and_vat() -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Nettó összesen:"),
                (300, 100, "1 000,00 EUR"),
                (50, 115, "ÁFA 27%:"),
                (300, 115, "270,00 EUR"),
                (50, 130, "Fizetendő:"),
                (300, 130, "1 270,00 EUR"),
            ]
        ]
    )
    r = pick_totals(pdf, find_all_labels(pdf), "EUR", "invoice")
    assert r.gross is not None and r.net is not None and r.vat is not None
    assert (r.gross.value, r.net.value, r.vat.value) == (
        Decimal("1270.00"),
        Decimal("1000.00"),
        Decimal("270.00"),
    )


def test_gross_on_second_page_ignores_carried_forward() -> None:
    r = totals("multipage_total_page2")
    assert r.gross is not None and r.gross.page == 2 and r.issues == []


def test_bilingual_equal_values_merge() -> None:
    r = totals("bilingual_hu_en")
    assert r.gross is not None and "ambiguous_field" not in {i.code for i in r.issues}


def test_huf_conversion_line_is_ignored_on_eur_invoice() -> None:
    r = totals("huf_vat_line")
    assert r.gross is not None and "huf_line_ignored" in {i.code for i in r.issues}


def test_conflicting_payable_values() -> None:
    issues = totals("conflicting_totals").issues
    assert ("ambiguous_field", "gross_amount") in {(i.code, i.field) for i in issues}


def test_credit_note_is_negative() -> None:
    gross = totals("credit_note").gross
    assert gross is not None and gross.value == Decimal("-50000")


def test_kind_and_currency() -> None:
    pdf = read_pdf(FIX / "proforma.pdf")
    assert detect_kind(find_all_labels(pdf)) == "proforma"
    pdf = read_pdf(FIX / "pl_faktura.pdf")
    currency = pick_currency(pdf, find_all_labels(pdf))
    assert currency is not None and currency.value == "PLN"

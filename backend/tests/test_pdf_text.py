from decimal import Decimal
from pathlib import Path

import pytest

from app.extraction.schema import Extraction, Field, extraction_from_json, extraction_to_json
from app.pdf.text import PdfReadError, lines_from_words, read_pdf

FIX = Path(__file__).parent / "fixtures" / "pdf"


def test_reads_all_pages_with_stable_line_ids() -> None:
    pdf = read_pdf(FIX / "multipage_total_page2.pdf")
    assert [p.number for p in pdf.pages] == [1, 2]
    first = next(pdf.lines())
    assert first.id == "p1:l1" and pdf.line("p1:l1") == first
    assert "Fizetendő" in pdf.full_text()


def test_columns_become_separate_segments() -> None:
    pdf = read_pdf(FIX / "gb_buyer_first.pdf")
    assert any(len(line.segments) >= 2 for line in pdf.lines())


@pytest.mark.parametrize(
    "name,code",
    [
        ("no_text", "no_text"),
        ("encrypted", "encrypted"),
        ("corrupt", "corrupt_pdf"),
        ("not_a_pdf", "corrupt_pdf"),
    ],
)
def test_unreadable_pdfs(name: str, code: str) -> None:
    with pytest.raises(PdfReadError) as exc:
        read_pdf(FIX / f"{name}.pdf")
    assert exc.value.code == code


def test_extraction_json_round_trip() -> None:
    e = Extraction(
        "rules", {"gross_amount": Field(Decimal("-12.50"), "-12,50", 1, "p1:l3", "Total")}, {}, []
    )
    assert extraction_from_json(extraction_to_json(e)) == e


def test_text_drawn_over_text_keeps_its_runs() -> None:
    def word(text: str, x0: float, x1: float) -> dict[str, object]:
        return {"text": text, "x0": x0, "x1": x1, "top": 340.0, "bottom": 350.0, "size": 10.0}

    # Content-stream order: the label is drawn first, the value across its end afterwards.
    words = [word("Total", 440, 460), word("due", 475, 490), word("8", 468, 473),
             word("545,00", 479, 510), word("EUR", 526, 545)]  # fmt: skip
    (line,) = lines_from_words(1, words)
    assert line.text == "Total due 8 545,00 EUR"

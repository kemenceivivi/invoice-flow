from app.extraction.labels import find_all_labels, hits_for
from app.extraction.locate import Candidate, values_for_label
from tests.pdf_builder import make_pdf


def ids(c: list[Candidate[str]]) -> list[str]:
    return [x.raw for x in c]


def test_value_right_of_label() -> None:
    pdf = make_pdf([[(50, 100, "Számlaszám:"), (200, 100, "NW-2026-0001")]])
    hit = hits_for(find_all_labels(pdf), "invoice_number")[0]
    assert ids(values_for_label(pdf, hit, str.strip, find_all_labels(pdf))) == ["NW-2026-0001"]


def test_value_in_same_segment_after_label() -> None:
    pdf = make_pdf([[(50, 100, "Invoice No.: INV-7")]])
    hits = find_all_labels(pdf)
    assert ids(values_for_label(pdf, hits_for(hits, "invoice_number")[0], str.strip, hits)) == [
        "INV-7"
    ]


def test_value_below_label_in_same_column_only() -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Rechnungsdatum"),
                (300, 100, "Fällig am"),
                (50, 115, "01.03.2026"),
                (300, 115, "31.03.2026"),
            ]
        ]
    )
    hits = find_all_labels(pdf)
    due = values_for_label(pdf, hits_for(hits, "due_date")[0], str.strip, hits)
    assert ids(due) == ["31.03.2026"] and due[0].position == "below"


def test_search_stops_at_next_label() -> None:
    pdf = make_pdf(
        [[(50, 100, "Fizetési határidő:"), (50, 115, "Fizetendő:"), (200, 115, "100 Ft")]]
    )
    hits = find_all_labels(pdf)
    assert values_for_label(pdf, hits_for(hits, "due_date")[0], str.strip, hits) == []


def test_longest_label_wins_across_keys() -> None:
    hits = find_all_labels(make_pdf([[(50, 100, "Net à payer"), (300, 100, "1 234,56 €")]]))
    assert [h.key for h in hits] == ["payable"]


def test_matching_ignores_case_accents_and_punctuation() -> None:
    for text in ["FIZETÉSI HATÁRIDŐ:", "Fizetesi hatarido", "fizetési határidő ."]:
        assert [h.key for h in find_all_labels(make_pdf([[(50, 100, text)]]))] == ["due_date"]


def test_label_must_match_whole_words() -> None:
    assert find_all_labels(make_pdf([[(50, 100, "Totalbetrag Service")]])) == []


def test_bilingual_label_pair_reads_value_below() -> None:
    pdf = make_pdf(
        [[(288, 100, "Kiállítás dátuma / Invoice date"), (288, 115, "11 September 2026")]]
    )
    hits = find_all_labels(pdf)
    assert [h.key for h in hits] == ["issue_date", "issue_date"]
    assert ids(values_for_label(pdf, hits[0], str.strip, hits)) == ["11 September 2026"]

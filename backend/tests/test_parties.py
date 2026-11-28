from app.extraction.labels import find_all_labels
from app.extraction.parties import extract_parties
from app.extraction.schema import Field, FieldName
from tests.pdf_builder import make_pdf


def names(f: dict[FieldName, Field]) -> tuple[object, ...]:
    return tuple(
        f[k].value if k in f else None
        for k in ("issuer_name", "issuer_tax_id", "buyer_name", "buyer_tax_id")
    )


def test_side_by_side_blocks() -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Eladó:"),
                (300, 100, "Vevő:"),
                (50, 115, "Alfa Szerviz Kft."),
                (300, 115, "Nordwind Solutions Kft."),
                (50, 130, "Adószám: 12345678-2-41"),
                (300, 130, "Adószám: 26481937-2-43"),
            ]
        ]
    )
    fields, issues = extract_parties(pdf, find_all_labels(pdf))
    assert names(fields) == (
        "Alfa Szerviz Kft.",
        "12345678-2-41",
        "Nordwind Solutions Kft.",
        "26481937-2-43",
    )
    assert issues == []


def test_buyer_block_above_seller_block() -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Bill to:"),
                (50, 115, "Beta Ltd."),
                (50, 130, "VAT: GB123456789"),
                (300, 300, "Supplier:"),
                (300, 315, "Nordwind Solutions Kft."),
                (300, 330, "VAT: HU26481937"),
            ]
        ]
    )
    fields, _ = extract_parties(pdf, find_all_labels(pdf))
    assert names(fields) == ("Nordwind Solutions Kft.", "HU26481937", "Beta Ltd.", "GB123456789")


def test_letterhead_issuer_when_only_buyer_label() -> None:
    pdf = make_pdf(
        [
            [
                (50, 40, "Gamma Cloud Inc."),
                (50, 55, "EIN 12-3456789"),
                (50, 150, "Bill to"),
                (50, 165, "Nordwind Solutions Kft."),
                (50, 180, "Tax ID: 26481937-2-43"),
            ]
        ]
    )
    fields, _ = extract_parties(pdf, find_all_labels(pdf))
    assert names(fields) == (
        "Gamma Cloud Inc.",
        "12-3456789",
        "Nordwind Solutions Kft.",
        "26481937-2-43",
    )


def test_prefers_prefixed_vat_id_in_block() -> None:
    pdf = make_pdf(
        [
            [
                (50, 100, "Verkäufer"),
                (50, 115, "Delta GmbH"),
                (50, 130, "Steuernummer 12/345/67890"),
                (50, 145, "USt-IdNr. DE123456789"),
                (300, 100, "Kunde"),
                (300, 115, "Nordwind Solutions Kft."),
                (300, 130, "HU26481937"),
            ]
        ]
    )
    fields, _ = extract_parties(pdf, find_all_labels(pdf))
    assert fields["issuer_tax_id"].value == "DE123456789"


def test_no_role_information() -> None:
    pdf = make_pdf([[(50, 100, "Epsilon Kft."), (50, 115, "Nordwind Solutions Kft.")]])
    _, issues = extract_parties(pdf, find_all_labels(pdf))
    assert [i.code for i in issues] == ["party_roles_unclear"]
